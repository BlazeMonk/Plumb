"""Comprehensive regression tests for task-12 cascade blocking root causes.

Covers:
  A. Executor timely completion vs true late timeout (AppServerTransport, _Runtime,
     NativeGoalRuntime, NativeGoalState), bounded batch draining, _steer() throttling,
     subagent wait throughput and timeout-stop safety.
  B. Persistence hot path: composite (collection, task_id, by, id) index, SessionInput
     role filtering & task_version cache (including connection-rebuild invalidation),
     impact_tools completed work_basis compaction.
  C. Runtime prerequisite repair protocol unification across PortBus & legacy modes,
     ops_fleet_engineer isolation, deployment_engineer singleton reopen on active gaps,
     routeable_gaps loop termination, lead_format runtime_gap_resolutions.maxItems=0,
     and trigger_verdicts.csv L0 contradiction gate.
  D. Planning state machine closure (lead-253 -> lead-254 orphaned running correction,
     planning_status persistence, unaffected vs affected pending work admission,
     environment_responsibility minLength schema, and constrained_report resume_conditions).
"""

from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

from plumb.contracts import UsageRecord
from plumb.contracts.environment_responsibility import RESPONSIBILITY_SCHEMA
from plumb.contracts.executor import SessionRequest
from plumb.contracts.io_registry import EXPERT_IO_REGISTRY, PLANE_PLATFORM_OPS, experts_in_planes
from plumb.contracts.plan import Plan, ProposedWorkOrder
from plumb.executor.app_server import _Runtime, _TimedOut
from plumb.executor.app_server_transport import AppServerTransport, RpcError
from plumb.executor.native_goal_runtime import NativeGoalRuntime, replay_terminal_content
from plumb.executor.native_goal_state import NativeGoalState
from plumb.executor.native_subagent import NativeAppServerSubagentRunner
from plumb.kernel import statuses
from plumb.kernel.ids import IdSequencer
from plumb.kernel.port_bus import build_planner_view, publish_packet
from plumb.kernel.port_gate import validate_expert_outputs
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.repair_results import _reviewed as repair_results_reviewed
from plumb.kernel.research_contract import bind as bind_research_contract
from plumb.kernel.runtime_prerequisites import (
    RECORDED,
    RUNTIME_PREREQUISITE_WAIT,
    gap_assignment_problem,
    pending_gap_requests,
    routeable_gaps,
)
from plumb.kernel.session_input import SessionInput
from plumb.kernel.store import KernelStore
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.workflow.conductor.external_input import input_brief
from plumb.workflow.conductor.gate import ACCEPTED, ProposalVerdict
from plumb.workflow.conductor.goal import _planning_required
from plumb.workflow.conductor.impact import (
    DECISION as IMPACT_DECISION,
    dispatch_guard,
    freeze_turn,
    work_basis,
)
from plumb.workflow.conductor.impact_tools import _commit as commit_impact
from plumb.workflow.conductor.lead_execution import _late_result
from plumb.workflow.conductor.lead_format import lead_schema
from plumb.workflow.conductor.loop import ConductorLoop, PlanRoundResult
from plumb.workflow.conductor.plan_correction import (
    claim_correction,
    correction_pending,
    record_plan_problem,
    release_running_correction,
)
from plumb.workflow.conductor.planning_status import (
    blocked_problem,
    continue_planning,
    remember_outcome,
)
from plumb.workflow.conductor.repair_resolution import (
    apply_repair_resolutions,
    repair_candidates,
    repair_resolution_problem,
)
from plumb.workflow.dag_engine import (
    _build_dag_report,
    _maybe_materialize_constrained_report,
    ensure_task_port_bus,
)


def _rpc_line(obj: dict) -> bytes:
    return json.dumps(obj, ensure_ascii=False).encode('utf-8')


class _SubagentFakeTransport:
    def __init__(self, messages: list[dict]):
        self._messages = list(messages)
        self.sent: list[tuple[str, dict]] = []
        self._next_id = 0

    def send(self, method, params, **_kwargs):
        self._next_id += 1
        self.sent.append((method, params))
        return self._next_id

    def receive(self):
        return self._messages.pop(0) if self._messages else None

    def write(self, _body):
        pass

    def publish(self, _frame):
        return None


class Task12CascadeRootCauseFixesTest(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)
        self.repo = Repository(self.tmp / 'state.db')
        self.store = KernelStore(self.repo)
        self.evidence = EvidenceStore(self.tmp / 'evidence')
        self.ids = IdSequencer()

    def tearDown(self) -> None:
        self.repo.close()
        self._td.cleanup()

    def _create_running_task(self, task_id: str, *, goal: str = 'Find unauth RCE 0day') -> Task:
        task = Task(task_id, 'prod', goal, 'authorized', 'simulation_only', status=statuses.RUNNING)
        self.store.create_task(task)
        self.store.append_decision(self.ids.mint('op'), {
            'by': 'operator', 'task_id': task_id, 'disposition': 'approved',
        })
        bind_research_contract(self.store, task, 90.0)
        return task

    # ------------------------------------------------------------------
    # A1 & A2: Timely turn/completed vs truly late timeout & cancellation
    # ------------------------------------------------------------------
    def test_a1_timely_completion_behind_reasoning_burst_is_not_overwritten_as_timeout(self):
        req = SessionRequest(
            task_id='t-a1',
            session_dir=str(self.tmp),
            taskpack_path=str(self.tmp / 'tp.json'),
            prompt='Plan',
            role='lead',
            tool_profile='lead',
            output_format='json',
            timeout_s=10.0,
        )
        transport = AppServerTransport((), req)
        rt = _Runtime(transport, req, model='gpt-test', enable_native_subagents=False)
        rt.state.thread_id = 'th-1'
        rt.state.turn_id = 'tu-1'
        rt.state.starting = True

        # Enqueue 2,500 reasoning deltas followed by agentMessage and turn/completed BEFORE deadline.
        for idx in range(2500):
            transport._enqueue(_rpc_line({
                'method': 'item/reasoning/textDelta',
                'params': {'threadId': 'th-1', 'turnId': 'tu-1', 'delta': f'r{idx}'},
            }))
        final_payload = json.dumps({'next_work_orders': [], 'stop_recommendation': False, 'progress_narrative': 'ok'})
        transport._enqueue(_rpc_line({
            'method': 'item/completed',
            'params': {
                'threadId': 'th-1', 'turnId': 'tu-1',
                'item': {'id': 'msg-1', 'type': 'agentMessage', 'phase': 'final', 'text': final_payload},
            },
        }))
        transport._enqueue(_rpc_line({
            'method': 'turn/completed',
            'params': {
                'threadId': 'th-1', 'turnId': 'tu-1',
                'turn': {'id': 'tu-1', 'status': 'completed', 'error': None, 'items': []},
            },
        }))

        # Simulate consumer lag: deadline has just passed *after* turn/completed was enqueued.
        completed_at, _ = transport.turn_deadline_state('th-1', 'tu-1', None)
        self.assertIsNotNone(completed_at)
        rt.deadline = completed_at + 0.001
        time.sleep(0.01)

        sent_methods = []
        transport.send = lambda method, params, **kw: sent_methods.append(method) or 1

        stopped = rt._await_turn()
        self.assertIsNone(stopped)
        self.assertEqual(sent_methods, [])  # Never sent spurious turn/interrupt
        result = rt.state.result('', stopped=stopped)
        self.assertIsNone(result.stop_reason)
        self.assertEqual(result.output['progress_narrative'], 'ok')

    def test_a2_late_completion_after_deadline_remains_timeout_and_never_launders(self):
        req = SessionRequest(
            task_id='t-a2',
            session_dir=str(self.tmp),
            taskpack_path=str(self.tmp / 'tp.json'),
            prompt='Plan',
            role='lead',
            tool_profile='lead',
            output_format='json',
            timeout_s=10.0,
        )
        transport = AppServerTransport((), req)
        rt = _Runtime(transport, req, model='gpt-test', enable_native_subagents=False)
        rt.state.thread_id = 'th-2'
        rt.state.turn_id = 'tu-2'
        rt.state.starting = True

        # Deadline expires BEFORE turn/completed arrives at transport.
        rt.deadline = time.monotonic() - 0.05
        transport._enqueue(_rpc_line({
            'method': 'item/completed',
            'params': {
                'threadId': 'th-2', 'turnId': 'tu-2',
                'item': {'id': 'msg-late', 'type': 'agentMessage', 'text': '{"ok": true}'},
            },
        }))
        transport._enqueue(_rpc_line({
            'method': 'turn/completed',
            'params': {
                'threadId': 'th-2', 'turnId': 'tu-2',
                'turn': {'id': 'tu-2', 'status': 'completed', 'error': None, 'items': []},
            },
        }))

        sent_methods = []
        transport.send = lambda method, params, **kw: sent_methods.append(method) or 1

        stopped = rt._await_turn()
        self.assertEqual(stopped, 'timeout')
        self.assertEqual(sent_methods, ['turn/interrupt'])
        result = rt.state.result('', stopped=stopped)
        self.assertEqual(result.stop_reason, 'timeout')
        self.assertIsNone(result.output)

        # NativeGoalState must ALSO refuse to launder stopped='timeout' into stop_reason=None!
        ng_req = SessionRequest(
            task_id='t-a2-ng',
            session_dir=str(self.tmp),
            taskpack_path=str(self.tmp / 'tp.json'),
            prompt='',
            output_schema={'type': 'object', 'required': ('work_order_id', 'status')},
            thread_id='th-ng',
            role='expert',
            tool_profile='structured',
        )
        ng_state = NativeGoalState(ng_req)
        ng_state.thread_id = 'th-ng'
        replay_terminal_content(({
            'method': 'turn/completed',
            'params': {
                'threadId': 'th-ng', 'turnId': 'tu-ng',
                'turn': {
                    'id': 'tu-ng', 'status': 'completed', 'error': None,
                    'items': [{
                        'type': 'agentMessage', 'id': 'final', 'phase': None,
                        'text': json.dumps({'work_order_id': 'wo-1', 'status': 'complete'}),
                    }],
                },
            },
        },), ng_state)
        timeout_res = ng_state.result('', stopped='timeout')
        self.assertEqual(timeout_res.stop_reason, 'timeout')
        self.assertIsNone(timeout_res.output)

        # Cancel race still takes precedence over timely completion.
        cancel_req = replace(req, is_cancelled=lambda: True)
        t_cancel = AppServerTransport((), cancel_req)
        rt_cancel = _Runtime(t_cancel, cancel_req, model='gpt-test', enable_native_subagents=False)
        rt_cancel.state.thread_id = 'th-c'
        rt_cancel.state.turn_id = 'tu-c'
        rt_cancel.state.starting = True
        t_cancel._enqueue(_rpc_line({
            'method': 'turn/completed',
            'params': {'threadId': 'th-c', 'turnId': 'tu-c', 'turn': {'id': 'tu-c', 'status': 'completed', 'items': []}},
        }))
        t_cancel.send = lambda method, params, **kw: 1
        self.assertEqual(rt_cancel._await_turn(), 'cancelled')

    # ------------------------------------------------------------------
    # A3: Subagent runner throughput & timeout-stop safety
    # ------------------------------------------------------------------
    def test_a3_subagent_wait_has_no_10ms_throttle_and_stop_survives_parent_timeout(self):
        msgs = [
            {'method': 'item/reasoning/textDelta', 'params': {'threadId': 'child-1', 'turnId': 'ct-1', 'delta': f'd{i}'}}
            for i in range(400)
        ]
        msgs.append({
            'method': 'turn/completed',
            'params': {
                'threadId': 'child-1', 'turnId': 'ct-1',
                'turn': {'id': 'ct-1', 'status': 'completed', 'items': [{'id': 'm1', 'type': 'agentMessage', 'text': 'done'}]},
            },
        })
        fake_transport = _SubagentFakeTransport(msgs)
        req = SessionRequest(
            task_id='t-sub',
            session_dir=str(self.tmp),
            taskpack_path=str(self.tmp / 'tp.json'),
            prompt='run',
            role='expert',
            tool_profile='structured',
            timeout_s=60.0,
        )
        rt = _Runtime(fake_transport, req, model='gpt-test', enable_native_subagents=False)
        runner = NativeAppServerSubagentRunner(rt)
        rt.subagent_runner = runner
        from plumb.executor.native_subagent import _Child

        child = _Child('child-1', 'vuln_route_bypass', 'child-1', turn_id='ct-1', status='running')
        runner.children['child-1'] = child

        t0 = time.monotonic()
        res = runner.wait('child-1')
        elapsed = time.monotonic() - t0
        self.assertEqual(res['status'], 'completed')
        # Previously 400 messages * 10ms = >=4.0s; now must complete well under 0.5s.
        self.assertLess(elapsed, 0.5)

        # Parent already past wall deadline -> wait() calls stop() and must NOT raise _TimedOut!
        child2 = _Child('child-2', 'vuln_route_bypass', 'child-2', turn_id='ct-2', status='running')
        runner.children['child-2'] = child2
        rt.deadline = time.monotonic() - 1.0
        fake_transport._messages = [{'id': 1, 'result': {}}]
        res2 = runner.wait('child-2')
        self.assertEqual(res2['status'], 'cancelled')
        self.assertTrue(any(m == 'turn/interrupt' for m, _ in fake_transport.sent))

        # DEV P0-2: turn/interrupt returning RpcError must NOT raise NameError on CodexError!
        child3 = _Child('child-3', 'vuln_route_bypass', 'child-3', turn_id='ct-3', status='running')
        runner.children['child-3'] = child3
        fake_transport._messages = [{'id': 2, 'error': {'code': -32000, 'message': 'no active turn to interrupt'}}]
        res3 = runner.stop('child-3')
        self.assertEqual(res3['status'], 'cancelled')

    def test_a4_native_goal_batch_drain_never_swallows_candidate_delivery_and_null_turn_id_idle_timeout(self):
        # DEV P0-1: _drain_poll_batch stop_condition in NativeGoalRuntime._await_research MUST be
        # side-effect-free so candidate_delivery is never swallowed!
        from plumb.contracts.executor import CapabilityRequest, FeatureSet

        ng_req = SessionRequest(
            task_id='t-ng-batch',
            session_dir=str(self.tmp),
            taskpack_path=str(self.tmp / 'tp.json'),
            prompt='Research',
            output_schema={'type': 'object', 'required': ('work_order_id', 'status')},
            role='expert',
            tool_profile='structured',
            timeout_s=60.0,
            capability_request=CapabilityRequest(
                features=FeatureSet(
                    required=('goals',),
                    parameters=(('native_goal_objective', 'Find RCE'),),
                ),
            ),
        )
        transport = AppServerTransport((), ng_req)
        ng_rt = NativeGoalRuntime(transport, ng_req, model='gpt-test', enable_native_subagents=False)
        ng_rt.state.thread_id = 'th-ng-1'
        ng_rt.state.turn_id = 'tu-ng-1'
        ng_rt.state.ensure_turn('tu-ng-1')

        # Enqueue deltas + candidate Delivery + turn/completed
        for i in range(5):
            transport._enqueue(_rpc_line({
                'method': 'item/reasoning/textDelta',
                'params': {'threadId': 'th-ng-1', 'turnId': 'tu-ng-1', 'delta': f'd{i}'},
            }))
        transport._enqueue(_rpc_line({
            'method': 'turn/completed',
            'params': {
                'threadId': 'th-ng-1', 'turnId': 'tu-ng-1',
                'turn': {
                    'id': 'tu-ng-1', 'status': 'completed', 'error': None,
                    'items': [{
                        'type': 'agentMessage', 'id': 'ans-1', 'phase': 'final',
                        'text': json.dumps({'work_order_id': 'wo-1', 'status': 'complete'}),
                    }],
                },
            },
        }))
        reason = ng_rt._await_research()
        self.assertEqual(reason, 'candidate_delivery')

        # DEV P1-2: explicit turnId: null must NOT register in _completed_turns or mask idle_timeout!
        idle_req = SessionRequest(
            task_id='t-idle',
            session_dir=str(self.tmp),
            taskpack_path=str(self.tmp / 'tp.json'),
            prompt='Plan',
            role='lead',
            tool_profile='lead',
            timeout_s=None,
            idle_timeout_s=0.02,
        )
        t_idle = AppServerTransport((), idle_req)
        rt_idle = _Runtime(t_idle, idle_req, model='gpt-test', enable_native_subagents=False)
        rt_idle.state.thread_id = 'th-idle'
        rt_idle.state.turn_id = 'tu-idle'
        rt_idle.state.starting = True
        t_idle._enqueue(_rpc_line({
            'method': 'turn/completed',
            'params': {
                'threadId': 'th-idle', 'turnId': None,
                'turn': {'id': 'tu-idle', 'status': 'completed', 'items': []},
            },
        }))
        self.assertFalse(rt_idle._has_timely_turn_completion())
        rt_idle.last_turn_activity = time.monotonic() - 1.0
        t_idle.last_stdout_monotonic = rt_idle.last_turn_activity
        self.assertTrue(rt_idle._timed_out())

    # ------------------------------------------------------------------
    # B1: Hot path caching, composite index, connection rebuild, impact compaction
    # ------------------------------------------------------------------
    def test_b1_session_input_hot_path_cache_rebuild_invalidation_and_impact_compaction(self):
        task_id = 't-hot'
        self._create_running_task(task_id)
        # Seed 15 completed work orders with large contracts + 1 pending work order
        big_contract = {'required_paths': [f'file_{i}.json' for i in range(40)], 'blob': 'x' * 4000}
        for i in range(15):
            self.store.create_work_order(WorkOrder(
                f'wo-done-{i}', task_id, f'done {i}', ('done',), 'vuln_code_exec',
                status=statuses.COMPLETED, artifact_contract=big_contract,
            ))
        self.store.create_work_order(WorkOrder(
            'wo-pend', task_id, 'pending work', ('crit',), 'dynamic_prober',
            status=statuses.PENDING, artifact_contract=big_contract,
        ))
        lead_sess = Session('lead-1', 'lead-1', task_id, 'lead', status=statuses.SESSION_RUNNING,
                            lease_owner='owner-1', lease_expires_at=9999999999.0,
                            thread_id='th-1', turn_id='tu-1')
        self.store.create_session(lead_sess)

        # Commit impact decision: completed work orders MUST be omitted from persisted work_basis!
        turn = freeze_turn(self.store, self.ids, lead_sess, now=10.0, interval_s=30.0)
        with self.store.transaction() as tx:
            receipt = commit_impact(tx, self.ids, 'lead-1', {
                'planning_turn_id': turn['id'],
                'classifications': [{'work_order_id': 'wo-pend', 'disposition': 'unaffected', 'reason': 'ok'}],
            }, 'call-1', 11.0)
        self.assertEqual(receipt['status'], 'committed')
        imp_decs = self.store.list_decisions(task_id, author='lead')
        self.assertEqual(len(imp_decs), 1)
        self.assertIn('wo-pend', imp_decs[0]['work_basis'])
        self.assertNotIn('wo-done-0', imp_decs[0]['work_basis'])
        imp_evts = self.store.list_events(task_id, kinds=('plan_impact_committed',))
        self.assertNotIn('work_basis', imp_evts[-1])

        # Verify composite index exists
        with self.repo._connect(read_only=True) as db:
            idx_names = {row[0] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='index'"
            ).fetchall()}
        self.assertIn('records_coll_task_by', idx_names)

        # Verify SessionInput.pending() caches across 1,000 calls and invalidates immediately on writes
        # AND on read-connection rebuild!
        si = SessionInput(self.store, self.evidence, task_id, 'lead-1', ids=self.ids)
        t0 = time.monotonic()
        for _ in range(1000):
            self.assertEqual(si.pending(), [])
        self.assertLess(time.monotonic() - t0, 1.0)

        # Write a live user message for lead -> must become visible immediately (0 stale reads)
        with self.store.transaction() as tx:
            tx._repo.save('conversation_messages', 'msg-live-1', {
                'message_id': 'msg-live-1', 'task_id': task_id, 'role': 'user',
                'agent_id': None, 'status': 'queued', 'text': 'live steer',
            }, 0)
        pending_now = si.pending()
        self.assertEqual(len(pending_now), 1)
        self.assertEqual(pending_now[0]['id'], 'msg-live-1')

        # DEV P1-1: release(broken=True) drops pooled entry (entry_before=None); an external write
        # while disconnected MUST still advance task_version() and invalidate SessionInput cache!
        v_before = self.repo.task_version(task_id)
        pool = self.repo._pool
        mapping = pool._thread_map()
        key = (self.repo._resolved_key, True)
        if key in mapping:
            old_entry = mapping[key]
            pool.release(old_entry, broken=True)
            self.assertNotIn(key, mapping)
            import sqlite3
            ext_conn = sqlite3.connect(str(self.tmp / 'state.db'))
            try:
                ext_conn.execute(
                    "INSERT INTO records (collection, id, body, revision) VALUES (?, ?, ?, ?)",
                    ('conversation_messages', 'msg-ext-2', json.dumps({
                        'message_id': 'msg-ext-2', 'task_id': task_id, 'role': 'user',
                        'agent_id': None, 'status': 'queued', 'text': 'cross-proc msg',
                    }), 1),
                )
                ext_conn.commit()
            finally:
                ext_conn.close()
            v_after = self.repo.task_version(task_id)
            self.assertGreater(v_after, v_before)
            seen_ids = {m['id'] for m in si.pending()}
            self.assertIn('msg-ext-2', seen_ids)

    # ------------------------------------------------------------------
    # C1 & C2: 30-rejection loop cut, ops_fleet_engineer isolation,
    #          deployment_engineer reopen, and routeable_gaps termination
    # ------------------------------------------------------------------
    def test_c1_role_isolation_deployment_reopen_schema_lock_and_routeable_gaps_termination(self):
        task_id = 't-c1'
        self._create_running_task(task_id)
        ensure_task_port_bus(self.store, self.evidence, self.ids, task_id)

        # Platform ops registry invariant preserved (2 experts)
        self.assertEqual(len(experts_in_planes([PLANE_PLATFORM_OPS])), 2)

        # Complete deployment_engineer once so RuntimeEnvState singleton is retired
        wo_dep = WorkOrder('wo-dep', task_id, 'Deploy target', ('deployed',), 'deployment_engineer',
                           status=statuses.COMPLETED, attempts=1)
        self.store.create_work_order(wo_dep)
        publish_packet(self.store, task_id=task_id,
                       work_order_id='wo-dep', delivery_id='del-101',
                       producer_expert_id='deployment_engineer',
                       port_type='RuntimeEnvState', artifacts=[],
                       capabilities=('http_reachable',))

        # Before gap: ops_fleet_engineer is NOT in online ready_experts; deployment_engineer is retired
        view_before = build_planner_view(self.store, task_id)
        self.assertNotIn('ops_fleet_engineer', view_before['ready_experts'])
        self.assertNotIn('deployment_engineer', view_before['ready_experts'])

        # Record a runtime prerequisite gap on a waiting consumer
        wo_wait = WorkOrder('wo-114', task_id, 'Chain unauth RCE', ('unauth rce',), 'chain_analyst',
                            status=statuses.WAITING, waiting_for=RUNTIME_PREREQUISITE_WAIT,
                            attempts=1, research_stage='dag:1:chain')
        self.store.create_work_order(wo_wait)
        self.store.append_event(self.ids.mint('evt'), {
            'kind': RECORDED, 'task_id': task_id, 'work_order_id': 'wo-114',
            'session_id': 'sess-114', 'attempt': 1, 'request_id': 'del-133',
            'reason': 'OBR resolver gap', 'gaps': [{
                'gap_id': 'obr-resolver-closure', 'condition_kind': 'missing_listener',
                'target_instance_ref': 'akana-1', 'observed_state': '500 on resolve',
                'criterion_ids': ['unauth rce'], 'exit_gate_item_ids': [],
                'evidence_refs': ['obs-1'], 'suggested_owner_expert_id': 'deployment_engineer',
                'minimum_unlock_condition': 'restore listener',
            }], 'simulation': True,
        })

        # After gap: deployment_engineer reopens in ready_experts; ops_fleet_engineer stays excluded!
        view_after = build_planner_view(self.store, task_id)
        self.assertIn('deployment_engineer', view_after['ready_experts'])
        self.assertNotIn('ops_fleet_engineer', view_after['ready_experts'])

        # gap_assignment_problem MUST reject BOTH ops_fleet_engineer AND env_restorer even with independent_reason!
        for forbidden_role in ('ops_fleet_engineer', 'env_restorer'):
            bad_prop = ProposedWorkOrder(
                'Repair OBR', forbidden_role, 1, ('repaired',), (), 'research', 'environment',
                independent_reason=f'claiming {forbidden_role} can repair',
            )
            bad_plan = Plan(
                next_work_orders=(bad_prop,),
                gap_assignments=({'gap_id': 'obr-resolver-closure', 'consumer_work_order_id': 'wo-114',
                                  'work_order_index': 0, 'reason': 'misrouted'},),
            )
            prob = gap_assignment_problem(
                self.store, task_id, bad_plan, [ProposalVerdict(bad_prop, ACCEPTED, 'ok')],
                {'wo-114': {'status': 'waiting', 'delivery_id': 'del-133'}},
            )
            self.assertIn(forbidden_role, prob)

        # With repair_candidates=[] -> lead_schema MUST lock runtime_gap_resolutions.maxItems == 0
        lead_sess = Session('lead-1', 'lead-1', task_id, 'lead', delivery_contract_version=4)
        schema = lead_schema(lead_sess, repair_resolutions_allowed=False)
        self.assertEqual(schema['properties']['repair_resolutions']['maxItems'], 0)
        self.assertEqual(schema['properties']['runtime_gap_resolutions']['maxItems'], 0)
        brief_text = '\n'.join(input_brief(self.store, task_id))
        self.assertIn('return repair_resolutions=[] and runtime_gap_resolutions=[]', brief_text)
        self.assertNotIn('runtime_gap_resolution_policy:', brief_text)

        # ARCH/WF P0-4: routeable_gaps(exclude_observed_diagnosed=True) checks exact latest_del_id,
        # ignores review_only=True plans, matches real 'active' tag, and wakes on new repair_candidates!
        wo_res = WorkOrder('wo-res', task_id, 'diagnose', ('diagnosed',), 'deployment_engineer',
                           status=statuses.COMPLETED, attempts=1)
        self.store.create_work_order(wo_res)
        self.store.append_delivery('del-201', {
            'delivery_id': 'del-201', 'work_order_id': 'wo-res', 'attempt': 1,
            'disposition': 'accepted', 'output': {}, 'artifacts': [],
        })
        self.store.append_event(self.ids.mint('evt'), {
            'kind': 'runtime_prerequisite_gap_assigned', 'task_id': task_id,
            'gap_id': 'obr-resolver-closure', 'consumer_work_order_id': 'wo-114',
            'request_id': 'del-133', 'resolver_work_order_id': 'wo-res', 'reason': 'assigned',
        })
        # review_only=True plan MUST NOT silence routeable_gaps!
        self.store.append_event(self.ids.mint('evt'), {
            'kind': 'plan', 'task_id': task_id, 'review_only': True,
            'planning_inputs': [
                ['result', 'wo-114', 'active', 'del-133'],
                ['result', 'wo-res', 'completed', 'del-201'],
            ],
        })
        self.assertEqual(len(routeable_gaps(self.store, task_id, exclude_observed_diagnosed=True)), 1)

        # Real non-review-only plan observing real 'active' consumer + del-201 stops perpetual wake loop!
        self.store.append_event(self.ids.mint('evt'), {
            'kind': 'plan', 'task_id': task_id, 'review_only': False,
            'planning_inputs': [
                ['result', 'wo-114', 'active', 'del-133'],
                ['result', 'wo-res', 'completed', 'del-201'],
            ],
        })
        self.assertEqual(routeable_gaps(self.store, task_id, exclude_observed_diagnosed=True), [])
        # Unfiltered routeable_gaps (used by no_action) still sees it!
        self.assertEqual(len(routeable_gaps(self.store, task_id, exclude_observed_diagnosed=False)), 1)

        # A newer delivery del-202 on the same resolver MUST re-trigger routeable_gaps (no fuzzy swallow)!
        self.store.append_delivery('del-202', {
            'delivery_id': 'del-202', 'work_order_id': 'wo-res', 'attempt': 2,
            'disposition': 'accepted', 'output': {}, 'artifacts': [],
        })
        self.assertEqual(len(routeable_gaps(self.store, task_id, exclude_observed_diagnosed=True)), 1)

    # ------------------------------------------------------------------
    # C3: Unified repair verification matrix (4 PortBus outcomes + dag: stage)
    # ------------------------------------------------------------------
    def test_c2_portbus_unified_repair_verification_matrix(self):
        task_id = 't-c2'
        self._create_running_task(task_id, goal='Research unauth RCE 0day')
        ensure_task_port_bus(self.store, self.evidence, self.ids, task_id)
        self.repo.save('lab_environments', task_id, {
            'task_id': task_id, 'status': 'ready', 'generation': 5, 'material_generation': 2,
        }, 0)

        # Waiting consumer has dag: stage (previously rejected by requests_allowed asymmetry!)
        wo_wait = WorkOrder('wo-114', task_id, 'Chain unauth RCE', ('unauth rce',), 'chain_analyst',
                            status=statuses.WAITING, waiting_for=RUNTIME_PREREQUISITE_WAIT,
                            attempts=1, research_stage='dag:1:chain')
        self.store.create_work_order(wo_wait)
        self.store.append_event(self.ids.mint('evt'), {
            'kind': RECORDED, 'task_id': task_id, 'work_order_id': 'wo-114',
            'session_id': 'sess-114', 'attempt': 1, 'request_id': 'del-133',
            'reason': 'OBR resolver gap', 'gaps': [{
                'gap_id': 'gap-1', 'condition_kind': 'other_runtime_condition',
                'target_instance_ref': 'inst-1', 'observed_state': '500',
                'criterion_ids': ['unauth rce'], 'exit_gate_item_ids': [],
                'evidence_refs': ['obs-1'], 'suggested_owner_expert_id': 'chain_analyst',
                'minimum_unlock_condition': 'unauth resolve works',
            }], 'simulation': True,
        })

        # Case 1: ops_fleet_engineer hollow delivery is ALWAYS rejected
        wo_fleet = WorkOrder('wo-116', task_id, 'fleet', ('fleet',), 'ops_fleet_engineer',
                             status=statuses.COMPLETED, attempts=1)
        self.store.create_work_order(wo_fleet)
        self.store.append_delivery('del-137', {
            'delivery_id': 'del-137', 'work_order_id': 'wo-116', 'session_id': 's-116',
            'attempt': 1, 'disposition': 'accepted', 'output': {}, 'artifacts': [],
        })
        self.assertEqual(repair_candidates(self.store, task_id, evidence=self.evidence), [])

        # Case 2: Legal research repair + review_attack_validator with del-141 pattern
        # (authorized=yes_on_target, unauth control=no_on_target) -> MUST BE REJECTED!
        wo_fix = WorkOrder('wo-fix', task_id, 'fix obr', ('fixed',), 'dynamic_prober',
                           status=statuses.COMPLETED, attempts=1)
        self.store.create_work_order(wo_fix)
        self.store.append_delivery('del-301', {
            'delivery_id': 'del-301', 'work_order_id': 'wo-fix', 'session_id': 's-fix',
            'attempt': 1, 'disposition': 'accepted', 'output': {}, 'artifacts': [],
        })
        mixed_csv = (
            'result_id,point_id,trigger_result,status,notes\n'
            'r1,direct-auth,yes_on_target,settled,authorized direct path\n'
            'r2,unauth-control,no_on_target,settled,blocked by admin session 302\n'
        ).encode('utf-8')
        self.evidence.put(task_id, 'art-mixed', mixed_csv, kind='artifact')
        wo_rev_neg = WorkOrder('wo-rev-neg', task_id, 'replay', ('replay',), 'review_attack_validator',
                               status=statuses.COMPLETED, attempts=1, depends_on=('wo-fix',))
        self.store.create_work_order(wo_rev_neg)
        self.store.append_delivery('del-302', {
            'delivery_id': 'del-302', 'work_order_id': 'wo-rev-neg', 'session_id': 's-rev-neg',
            'attempt': 1, 'disposition': 'accepted', 'material_generation': 2, 'output': {},
            'artifacts': [{'relative_path': 'trigger_verdicts.csv', 'artifact_ref': 'art-mixed'}],
        })
        self.assertEqual(repair_candidates(self.store, task_id, evidence=self.evidence), [])

        # Case 2b: Single-row authorized direct path (without unauth proof) -> MUST BE REJECTED!
        auth_only_csv = (
            'result_id,point_id,trigger_result,status,notes\n'
            'r1,direct-auth,yes_on_target,settled,authorized direct path succeeded\n'
        ).encode('utf-8')
        self.evidence.put(task_id, 'art-auth-only', auth_only_csv, kind='artifact')
        wo_rev_auth = WorkOrder('wo-rev-auth', task_id, 'replay', ('replay',), 'review_attack_validator',
                                status=statuses.COMPLETED, attempts=1, depends_on=('wo-fix',))
        self.store.create_work_order(wo_rev_auth)
        self.store.append_delivery('del-3021', {
            'delivery_id': 'del-3021', 'work_order_id': 'wo-rev-auth', 'session_id': 's-rev-auth',
            'attempt': 1, 'disposition': 'accepted', 'material_generation': 2, 'output': {},
            'artifacts': [{'relative_path': 'trigger_verdicts.csv', 'artifact_ref': 'art-auth-only'}],
        })
        self.assertEqual(repair_candidates(self.store, task_id, evidence=self.evidence), [])

        # Case 2c (ARCH P0-1): review_falsifier REFUTED claim even with goal_coverage=met -> REJECTED!
        refuted_csv = (
            'claim_id,claim_holds,verdict,notes\n'
            'c1,no,refuted,unauth path refuted\n'
        ).encode('utf-8')
        self.evidence.put(task_id, 'art-refuted', refuted_csv, kind='artifact')
        wo_fals = WorkOrder('wo-fals', task_id, 'falsify', ('falsify',), 'review_falsifier',
                            status=statuses.COMPLETED, attempts=1, depends_on=('wo-fix',))
        self.store.create_work_order(wo_fals)
        self.store.append_delivery('del-3022', {
            'delivery_id': 'del-3022', 'work_order_id': 'wo-fals', 'session_id': 's-fals',
            'attempt': 1, 'disposition': 'accepted',
            'output': {'goal_coverage': [{'criterion_id': 'falsify', 'verdict': 'met'}]},
            'artifacts': [{'relative_path': 'verdicts.csv', 'artifact_ref': 'art-refuted'}],
        })
        # Also review_reanalyst with goal_coverage=met and no bound repair-verification-verdict -> REJECTED!
        wo_rean = WorkOrder('wo-rean', task_id, 'reanalyze', ('reanalyze',), 'review_reanalyst',
                            status=statuses.COMPLETED, attempts=1, depends_on=('wo-fix',))
        self.store.create_work_order(wo_rean)
        self.store.append_delivery('del-3023', {
            'delivery_id': 'del-3023', 'work_order_id': 'wo-rean', 'session_id': 's-rean',
            'attempt': 1, 'disposition': 'accepted',
            'output': {'goal_coverage': [{'criterion_id': 'reanalyze', 'verdict': 'met'}]},
            'artifacts': [],
        })
        self.assertEqual(repair_candidates(self.store, task_id, evidence=self.evidence), [])

        # Case 3: Unlinked / stale / missing material_generation / pre-request old repair -> ALL REJECTED!
        pos_csv = (
            'result_id,point_id,trigger_result,status,notes\n'
            'r1,unauth-obr,yes_on_target,settled,unauth target verified\n'
            'r2,benign-ctrl,no_on_target,settled,benign baseline negative_control stayed clean\n'
        ).encode('utf-8')
        self.evidence.put(task_id, 'art-pos', pos_csv, kind='artifact')
        wo_rev_stale = WorkOrder('wo-rev-stale', task_id, 'replay', ('replay',), 'review_attack_validator',
                                 status=statuses.COMPLETED, attempts=1, depends_on=('wo-fix',))
        self.store.create_work_order(wo_rev_stale)
        self.store.append_delivery('del-303', {
            'delivery_id': 'del-303', 'work_order_id': 'wo-rev-stale', 'session_id': 's-rev-stale',
            'attempt': 1, 'disposition': 'accepted', 'material_generation': 1, 'output': {},
            'artifacts': [{'relative_path': 'trigger_verdicts.csv', 'artifact_ref': 'art-pos'}],
        })
        # ARCH P0-2: review_attack_validator with NO material_generation evidence at all -> fail-closed REJECTED!
        wo_rev_nogen = WorkOrder('wo-rev-nogen', task_id, 'replay', ('replay',), 'review_attack_validator',
                                 status=statuses.COMPLETED, attempts=1, depends_on=('wo-fix',))
        self.store.create_work_order(wo_rev_nogen)
        self.store.append_delivery('del-3035', {
            'delivery_id': 'del-3035', 'work_order_id': 'wo-rev-nogen', 'session_id': 's-rev-nogen',
            'attempt': 1, 'disposition': 'accepted', 'output': {},
            'artifacts': [{'relative_path': 'trigger_verdicts.csv', 'artifact_ref': 'art-pos'}],
        })
        wo_rev_unlinked = WorkOrder('wo-rev-unlinked', task_id, 'replay', ('replay',), 'review_attack_validator',
                                    status=statuses.COMPLETED, attempts=1, depends_on=())
        self.store.create_work_order(wo_rev_unlinked)
        self.store.append_delivery('del-304', {
            'delivery_id': 'del-304', 'work_order_id': 'wo-rev-unlinked', 'session_id': 's-rev-u',
            'attempt': 1, 'disposition': 'accepted', 'material_generation': 2, 'output': {},
            'artifacts': [{'relative_path': 'trigger_verdicts.csv', 'artifact_ref': 'art-pos'}],
        })
        # ARCH P0-3: pre-request old repair (del-100 < del-133) cited by post-request review -> REJECTED!
        wo_old_rep = WorkOrder('wo-old-rep', task_id, 'old work', ('old',), 'dynamic_prober',
                               status=statuses.COMPLETED, attempts=1)
        self.store.create_work_order(wo_old_rep)
        self.store.append_delivery('del-100', {
            'delivery_id': 'del-100', 'work_order_id': 'wo-old-rep', 'session_id': 's-old',
            'attempt': 1, 'disposition': 'accepted', 'output': {}, 'artifacts': [],
        })
        wo_rev_old = WorkOrder('wo-rev-old', task_id, 'replay old', ('replay',), 'review_attack_validator',
                               status=statuses.COMPLETED, attempts=1, depends_on=('wo-old-rep',))
        self.store.create_work_order(wo_rev_old)
        self.store.append_delivery('del-3045', {
            'delivery_id': 'del-3045', 'work_order_id': 'wo-rev-old', 'session_id': 's-rev-old',
            'attempt': 1, 'disposition': 'accepted', 'material_generation': 2, 'output': {},
            'artifacts': [{'relative_path': 'trigger_verdicts.csv', 'artifact_ref': 'art-pos'}],
        })
        self.assertEqual(repair_candidates(self.store, task_id, evidence=self.evidence), [])

        # Case 4 (WF P0-1.1 + ARCH P0-4): Linked via PortBus port_bindings (NO depends_on!), current
        # material_generation, unauth positive + benign negative control -> ALLOWED, AND wakes
        # _planning_required() even if a prior plan had already observed wo-fix!
        self.store.append_event(self.ids.mint('evt'), {
            'kind': 'runtime_prerequisite_gap_assigned', 'task_id': task_id,
            'gap_id': 'gap-1', 'consumer_work_order_id': 'wo-114',
            'request_id': 'del-133', 'resolver_work_order_id': 'wo-fix', 'reason': 'assigned',
        })
        self.store.append_event(self.ids.mint('evt'), {
            'kind': 'plan', 'task_id': task_id, 'review_only': False,
            'environment_generation': 5,
            'planning_inputs': [
                ['result', 'wo-114', 'active', 'del-133'],
                ['result', 'wo-fix', 'completed', 'del-301'],
            ],
        })
        self.assertFalse(_planning_required(self.store, task_id, evidence=self.evidence))

        wo_rev_ok = WorkOrder('wo-rev-ok', task_id, 'replay', ('replay',), 'review_attack_validator',
                              status=statuses.COMPLETED, attempts=1, depends_on=(),
                              port_bindings={'dynamic_verifications': 'from_work:wo-fix'})
        self.store.create_work_order(wo_rev_ok)
        self.store.append_delivery('del-3050', {
            'delivery_id': 'del-3050', 'work_order_id': 'wo-rev-ok', 'session_id': 's-rev-ok',
            'attempt': 1, 'disposition': 'accepted', 'material_generation': 2, 'output': {},
            'artifacts': [{'relative_path': 'trigger_verdicts.csv', 'artifact_ref': 'art-pos'}],
        })
        # Newly completed positive review MUST immediately wake _planning_required()!
        self.assertTrue(_planning_required(self.store, task_id, evidence=self.evidence))
        cands = repair_candidates(self.store, task_id, evidence=self.evidence)
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0]['accepted_candidates'][0]['repair_work_order_id'], 'wo-fix')
        self.assertEqual(cands[0]['accepted_candidates'][0]['verification_kind'], 'port_bus_dag_review')

        plan = Plan(runtime_gap_resolutions=({
            'work_order_id': 'wo-114', 'request_id': 'del-133', 'gap_id': 'gap-1',
            'repair_work_order_id': 'wo-fix', 'repair_delivery_id': 'del-301',
            'reason': 'Independent DAG validator confirmed unauth target condition on gen 2.',
        },))
        results = {
            'wo-114': {'status': 'waiting', 'delivery_id': 'del-133'},
            'wo-fix': {'status': 'completed', 'delivery_id': 'del-301'},
            'wo-rev-ok': {'status': 'completed', 'delivery_id': 'del-3050'},
        }
        self.assertEqual(
            repair_resolution_problem(self.store, task_id, plan, results, evidence=self.evidence), ''
        )
        apply_repair_resolutions(self.store, self.ids, task_id, 'lead-ok', plan, evidence=self.evidence)
        requeued = self.store.load_work_order('wo-114').record
        self.assertEqual(requeued.status, statuses.PENDING)
        self.assertEqual(requeued.waiting_for, '')
        self.assertEqual(pending_gap_requests(self.store, task_id), {})

        # Case 5: PortBus deployment_engineer with host plumb_lab_verify is accepted by both
        # repair_results._reviewed() and repair_candidates() (and rejected when generation is stale)!
        wo_wait2 = WorkOrder('wo-wait-env', task_id, 'Probe target', ('probe',), 'dynamic_prober',
                             status=statuses.WAITING, waiting_for=RUNTIME_PREREQUISITE_WAIT,
                             attempts=1, research_stage='dag:1:probe')
        self.store.create_work_order(wo_wait2)
        self.store.append_event(self.ids.mint('evt'), {
            'kind': RECORDED, 'task_id': task_id, 'work_order_id': 'wo-wait-env',
            'session_id': 's-wait2', 'attempt': 1, 'request_id': 'del-3055',
            'reason': 'port 9900 down', 'gaps': [{
                'gap_id': 'port-9900', 'condition_kind': 'missing_listener',
                'target_instance_ref': 'inst-1', 'observed_state': 'refused',
                'criterion_ids': ['probe'], 'exit_gate_item_ids': [],
                'evidence_refs': ['obs-1'], 'suggested_owner_expert_id': 'deployment_engineer',
                'minimum_unlock_condition': 'restore 9900',
            }], 'simulation': True,
        })
        wo_dep = WorkOrder('wo-dep-fix', task_id, 'restore env', ('restored',), 'deployment_engineer',
                           status=statuses.COMPLETED, attempts=1)
        self.store.create_work_order(wo_dep)
        self.store.create_session(Session('s-dep', 'wo-dep-fix', task_id, 'expert', status=statuses.SESSION_FINISHED))
        dep_del = {
            'delivery_id': 'del-3060', 'work_order_id': 'wo-dep-fix', 'session_id': 's-dep',
            'attempt': 1, 'disposition': 'accepted', 'output': {}, 'artifacts': [],
        }
        self.store.append_delivery('del-3060', dep_del)
        self.assertTrue(repair_results_reviewed(self.store, wo_dep, dep_del))
        # Without host plumb_lab_verify observation -> repair_candidates stays empty (fail-closed)
        self.assertEqual(repair_candidates(self.store, task_id, evidence=self.evidence), [])
        # With host plumb_lab_verify(cleanup_confirmed=True) on current material_generation=2 -> accepted!
        self.repo.save('host_tool_calls', 'htc-verify-1', {
            'task_id': task_id, 'work_order_id': 'wo-dep-fix', 'session_id': 's-dep',
            'call_id': 'call-v1', 'name': 'plumb_lab_verify', 'status': 'finished',
            'arguments': {'spec': {'ports': [9900]}},
            'result': {
                'status': 'succeeded', 'cleanup_confirmed': True, 'material_generation': 2,
                'evidence_ids': ['host-observation-v1'],
            },
        }, 0)
        self.store.append_event(self.ids.mint('evt'), {
            'kind': 'host_tool', 'task_id': task_id, 'work_order_id': 'wo-dep-fix',
            'session_id': 's-dep', 'call_id': 'call-v1', 'tool': 'plumb_lab_verify',
            'evidence_id': 'host-observation-v1', 'simulation': True,
        })
        dep_cands = repair_candidates(self.store, task_id, evidence=self.evidence)
        self.assertEqual(len(dep_cands), 1)
        self.assertEqual(dep_cands[0]['accepted_candidates'][0]['verification_kind'], 'port_bus_host_verify')
        # Advance material_generation to 3 -> stale verify is automatically rejected!
        env_body, env_rev = self.repo.load('lab_environments', task_id)
        self.repo.save('lab_environments', task_id, {**env_body, 'material_generation': 3}, env_rev)
        self.assertEqual(repair_candidates(self.store, task_id, evidence=self.evidence), [])

    # ------------------------------------------------------------------
    # C4: trigger_verdicts.csv L0 contradiction gate
    # ------------------------------------------------------------------
    def test_c3_trigger_verdicts_csv_l0_forbids_no_on_target_with_status_achieved(self):
        bad_csv = (
            'result_id,target_ref,lab_instance_ref,point_id,trigger_result,replay_count,'
            'evidence_ref,control_ref,runlog_ref,status,followup,notes\n'
            'r1,http://127.0.0.1:9900,inst1,p1,no_on_target,3,obs1,ctrl1,run1.json,achieved,,contradiction\n'
        ).encode('utf-8')
        errs = validate_expert_outputs('review_attack_validator', [
            {'relative_path': 'trigger_report.md', 'content': '# Report\n'},
            {'relative_path': 'trigger_verdicts.csv', 'bytes_data': bad_csv},
        ], self.evidence, 't-csv')
        self.assertTrue(any('contradicts' in e and 'achieved' in e for e in errs), errs)

        # ARCH P1-3: yes_on_target with empty evidence_ref must be rejected at L0!
        empty_ev_csv = (
            'result_id,target_ref,lab_instance_ref,point_id,trigger_result,replay_count,'
            'evidence_ref,control_ref,runlog_ref,status,followup,notes\n'
            'r1,http://127.0.0.1:9900,inst1,p1,yes_on_target,3,,ctrl1,run1.json,settled,,missing ev\n'
        ).encode('utf-8')
        ev_errs = validate_expert_outputs('review_attack_validator', [
            {'relative_path': 'trigger_report.md', 'content': '# Report\n'},
            {'relative_path': 'trigger_verdicts.csv', 'bytes_data': empty_ev_csv},
        ], self.evidence, 't-csv')
        self.assertTrue(any('evidence_ref' in e for e in ev_errs), ev_errs)

        good_csv = (
            'result_id,target_ref,lab_instance_ref,point_id,trigger_result,replay_count,'
            'evidence_ref,control_ref,runlog_ref,status,followup,notes\n'
            'r1,http://127.0.0.1:9900,inst1,p1,no_on_target,3,obs1,ctrl1,run1.json,settled,,clean negative\n'
            'r2,http://127.0.0.1:9900,inst1,p2,yes_on_target,3,obs2,ctrl2,run2.json,settled,,clean positive\n'
        ).encode('utf-8')
        ok_errs = validate_expert_outputs('review_attack_validator', [
            {'relative_path': 'trigger_report.md', 'content': '# Report\n'},
            {'relative_path': 'trigger_verdicts.csv', 'bytes_data': good_csv},
        ], self.evidence, 't-csv')
        self.assertEqual(ok_errs, [])

    # ------------------------------------------------------------------
    # D1 & D2: lead-253 -> lead-254 planning state machine, schema minLength,
    #          unaffected vs affected admission, and constrained_report truth
    # ------------------------------------------------------------------
    def test_d1_planning_correction_release_planning_status_schema_and_constrained_report(self):
        # 1. environment_responsibility schema enforces minLength=1 on mandatory text fields
        for field in ('instance_evidence_ref', 'goal', 'escalation'):
            self.assertEqual(RESPONSIBILITY_SCHEMA['properties'][field].get('minLength'), 1, field)

        # 2. Replicate lead-253 semantic rejection -> lead-254 final execution timeout
        task_id = 't-d1'
        self._create_running_task(task_id)
        ensure_task_port_bus(self.store, self.evidence, self.ids, task_id)
        wo_aff = WorkOrder('wo-119', task_id, 'affected work', ('c1',), 'dynamic_prober',
                           status=statuses.PENDING)
        wo_unaff = WorkOrder('wo-ok', task_id, 'unaffected work', ('c2',), 'dynamic_prober',
                             status=statuses.PENDING)
        self.store.create_work_order(wo_aff)
        self.store.create_work_order(wo_unaff)

        self.store.create_session(Session('lead-253', 'lead-253', task_id, 'lead',
                                          status=statuses.SESSION_BLOCKED))
        record_plan_problem(self.store, task_id, 'lead-253',
                            'Environment responsibility needs an instance receipt, goal and escalation boundary.',
                            {}, 0)
        self.store.create_session(Session('lead-254', 'lead-254', task_id, 'lead',
                                          status=statuses.SESSION_RUNNING, lease_owner='own-1'))
        claim_correction(self.store, task_id, 'lead-254')
        corr_before, _ = self.repo.load('planning_corrections', task_id)
        self.assertEqual(corr_before['state'], 'running')
        self.assertEqual(corr_before['attempts'], 1)

        conductor = ConductorLoop(
            store=self.store, executor=object(),
            kernel_loop=SimpleNamespace(_clock=SimpleNamespace(now=lambda: 100.0), _evidence=self.evidence),
            ids=self.ids, mount=object(), product_id='prod',
        )
        timeout_res = SimpleNamespace(output=None, raw_events=(), stop_reason='timeout', final_text=None)
        with self.store.transaction() as tx:
            outcome = conductor._reject_plan(
                tx, task_id, 'lead-254',
                'Lead turn timed out before producing final plan/v1 JSON.',
                timeout_res, interrupted=False, execution_failed=True, record_status=True,
            )
        self.assertTrue(outcome.execution_failed)

        # Orphan running MUST be reverted to pending with attempts restored (0)
        corr_after, _ = self.repo.load('planning_corrections', task_id)
        self.assertEqual(corr_after['state'], 'pending')
        self.assertEqual(corr_after['attempts'], 0)
        # Idempotent double-release must NOT decrement below 0
        self.assertFalse(release_running_correction(self.store, task_id, 'lead-254'))

        # planning_status MUST NOT be swallowed by correction_pending()!
        prob = blocked_problem(self.store, task_id)
        self.assertIsNotNone(prob)
        self.assertEqual(prob['failure_kind'], 'execution_failed')
        self.assertEqual(prob['session_id'], 'lead-254')

        # 3. Impact admission boundary: affected work stays blocked; unaffected work is allowed
        lead_imp = Session('lead-imp', 'lead-imp', task_id, 'lead', status=statuses.SESSION_RUNNING,
                           lease_owner='own-2', lease_expires_at=9999999999.0, thread_id='t', turn_id='u')
        self.store.create_session(lead_imp)
        turn = freeze_turn(self.store, self.ids, lead_imp, now=101.0, interval_s=30.0)
        with self.store.transaction() as tx:
            commit_impact(tx, self.ids, 'lead-imp', {
                'planning_turn_id': turn['id'],
                'classifications': [
                    {'work_order_id': 'wo-119', 'disposition': 'affected', 'reason': 'del-143 refuted unauth session'},
                    {'work_order_id': 'wo-ok', 'disposition': 'unaffected', 'reason': 'independent branch'},
                ],
            }, 'call-imp', 102.0)
        self.assertFalse(dispatch_guard(self.store, wo_aff, now=103.0))
        self.assertTrue(dispatch_guard(self.store, wo_unaff, now=103.0))

        # 4. Constrained report resume_conditions MUST surface Lead planning failure + runtime gap,
        # NOT blame optional CFR controller_config as the sole resume condition!
        wo_wait = WorkOrder('wo-114', task_id, 'Chain RCE', ('rce',), 'chain_analyst',
                            status=statuses.WAITING, waiting_for=RUNTIME_PREREQUISITE_WAIT, attempts=1)
        self.store.create_work_order(wo_wait)
        self.store.append_event(self.ids.mint('evt'), {
            'kind': RECORDED, 'task_id': task_id, 'work_order_id': 'wo-114',
            'session_id': 's-114', 'attempt': 1, 'request_id': 'del-133',
            'reason': 'OBR resolver gap at akana-1', 'gaps': [{
                'gap_id': 'g1', 'condition_kind': 'other_runtime_condition',
                'target_instance_ref': 'akana-1', 'observed_state': '500',
                'criterion_ids': ['rce'], 'exit_gate_item_ids': [],
                'evidence_refs': ['obs-1'], 'suggested_owner_expert_id': 'chain_analyst',
                'minimum_unlock_condition': 'fix obr',
            }], 'simulation': True,
        })
        # WF P1-2: Use exact real prerequisite_requests schema (status='blocked', consumer_work_order_id)
        # so dag_engine actually loads prereq-65 into optional_controller_config_gaps, then verify
        # primary Lead/runtime blockers take precedence over optional CFR!
        self.repo.save('prerequisite_requests', 'prereq-65', {
            'request_id': 'prereq-65', 'task_id': task_id, 'consumer_work_order_id': 'wo-114',
            'status': 'blocked', 'action_kind': 'decompile_jar',
            'blocker_scope': 'controller_config', 'optional_for_degraded_progress': True,
            'resume_condition': '管理员在本地 plumb.json 配置 preparation_tools.cfr 后执行 /continue',
        }, 0)
        task_stored = self.store.load_task(task_id)
        self.store.save_task(replace(task_stored, record=replace(task_stored.record, status=statuses.BLOCKED)))
        dag_report = _build_dag_report(self.store, task_id)
        with self.store.transaction() as tx:
            c_info = _maybe_materialize_constrained_report(tx, self.ids, task_id, dag_report)
        self.assertIsNotNone(c_info)
        self.assertTrue(any(g['request_id'] == 'prereq-65' for g in c_info['optional_controller_config_gaps']))
        conds = c_info['resume_conditions']
        self.assertTrue(any('Lead 规划阻塞' in c for c in conds), conds)
        self.assertTrue(any('OBR resolver gap' in c for c in conds), conds)
        self.assertFalse(any('preparation_tools.cfr' in c for c in conds), conds)

        # DEV P1-3: _late_result must also release running correction owned by that session!
        self.repo.save('budgets', task_id, {
            'task_id': task_id, 'rounds': 0, 'tokens': 0, 'cost_usd': 0.0, 'wall_clock_s': 0.0,
            'rounds_complete': True, 'tokens_complete': True, 'cost_complete': True,
            'wall_clock_complete': True, 'policy': {},
        }, 0)
        corr_late, rev_late = self.repo.load('planning_corrections', task_id)
        self.repo.save('planning_corrections', task_id, {
            **corr_late, 'state': 'running', 'attempts': 1, 'session_id': 'lead-254',
        }, rev_late)
        with self.store.transaction() as tx:
            _late_result(conductor, tx, tx.load_session('lead-254').record,
                         SimpleNamespace(stop_reason=None, usage=UsageRecord()),
                         1.0)
        corr_after_late, _ = self.repo.load('planning_corrections', task_id)
        self.assertEqual(corr_after_late['state'], 'pending')
        self.assertEqual(corr_after_late['attempts'], 0)

        # 5. continue_planning cleanly resolves planning_status & cleans dead running correction
        lead_imp_stored = self.store.load_session('lead-imp')
        self.store.save_session(replace(lead_imp_stored, record=replace(
            lead_imp_stored.record, status=statuses.SESSION_FINISHED,
        )))
        self.store.save_task(replace(self.store.load_task(task_id),
                                     record=replace(self.store.load_task(task_id).record, status=statuses.RUNNING)))
        corr_now, rev = self.repo.load('planning_corrections', task_id)
        self.repo.save('planning_corrections', task_id, {**corr_now, 'state': 'running', 'session_id': 'lead-254'}, rev)
        with self.store.transaction() as tx:
            continue_planning(tx, self.ids, task_id, now=200.0)
        self.assertIsNone(blocked_problem(self.store, task_id))
        corr_cleaned, _ = self.repo.load('planning_corrections', task_id)
        self.assertEqual(corr_cleaned['state'], 'pending')


if __name__ == '__main__':
    unittest.main()
