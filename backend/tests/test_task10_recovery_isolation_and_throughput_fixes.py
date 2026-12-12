"""Regression tests for task-10 systemic recovery, isolation, lifecycle, and throughput fixes.

Covers the three-team (Architecture + Development + Security Research) consensus fixes:
- Group 1 (R01 + Coverage Gaps 1 & 2): CapabilityRequest deserialization, SessionRequest type guard,
  end-to-end native_goal -> substantive_finalization agent/thread/runtime/call_tool/staging/preflight.
- Group 2 (R02 + R03 + R06): Pre-start local exception isolation, consecutive fingerprint circuit breaker,
  unified pause decision recording, explicit not_started lifecycle receipt, and pre-turn refund.
- Group 3 (R04 + R05 + R08): Value-preserving control-character format_repair, non-breaking staging
  evidence diagnostics, expanded work-order citation_inventory, and deterministic config-error zero retry.
- Group 4 (R07 + R10 + R11 + D8): Nested lab timeout clipping & soft-cutoff, NativeGoalRuntime
  finalization grace & delivery/v3 staging whitelist, lab_runner cleanup_elapsed_s & R10 $* hint,
  dag:* / lead_managed context with parallel agent_lane & blind-review isolation, gate error aggregation,
  and lab_process clean truncation / pagination / exclude_dirs / oversized-file skip.
"""

from dataclasses import replace
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from plumb.adapters import lab_process, lab_runner
from plumb.contracts.executor import CapabilityRequest, FeatureSet, SessionRequest, SessionResult, UsageRecord
from plumb.contracts.lab_processing import plan as plan_lab_process
from plumb.executor.app_server import (
    AppServerExecutor,
    _Runtime,
    _looks_like_strict_config_error,
    _native_goal_active,
    _runtime_type,
)
from plumb.executor.base import ExecutorError
from plumb.executor.host_calls import (
    _pop_active_runtime,
    _push_active_runtime,
    answer_tool,
)
from plumb.executor.native_goal_capability import native_goal_requested
from plumb.executor.native_goal_runtime import NativeGoalRuntime
from plumb.executor.tool_profiles import compatible_tool_contracts, tool_contract
from plumb.kernel import gates, statuses
from plumb.kernel.agents import agent_lane, prepare_agent
from plumb.kernel.artifact_staging import can_stage_artifacts, stage_artifact
from plumb.kernel.attempt_execution import (
    CoordinatorCircuitBreakerError,
    INTERNAL_PRESTART_CIRCUIT_BREAKER_THRESHOLD,
    execute_claimed,
)
from plumb.kernel.capability_requests import candidate_requests
from plumb.kernel.evidence_correction import citation_inventory
from plumb.kernel.format_recovery import (
    SUBSTANTIVE_FINALIZATION,
    claim_format_session,
    rearm_format_after_cleanup,
    record_format_failure,
    repair_content_problem,
    repair_request,
)
from plumb.kernel.ids import IdSequencer
from plumb.kernel.lab_context import prepare_lab_context
from plumb.kernel.loop import KernelLoop
from plumb.kernel.parallel import Completion
from plumb.kernel.pause import pause_details
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.runtime_recovery import _recoverable_lead_failure
from plumb.kernel.session_context import shares_history
from plumb.kernel.session_requests import (
    DEFAULT_SUBSTANTIVE_FINALIZATION_MAX_TOOL_CALLS,
    DEFAULT_SUBSTANTIVE_FINALIZATION_TIMEOUT_S,
    build_request,
)
from plumb.kernel.store import KernelStore, Stored
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.persistence.session_runtime import SessionRuntime
from plumb.service.lab import LabService
from plumb.service.tool_runtime import HostTools
from plumb.workflow.conductor.loop import ConductorLoop


class _FakeClock:
    def __init__(self, start=1000.0):
        self._now = float(start)

    def now(self):
        return self._now

    def advance(self, delta):
        self._now += float(delta)


class _DummyExecutor:
    supports_host_tools = True

    def preflight(self, request):
        return {'ok': True}


class TestGroup1SubstantiveFinalizationEndToEnd(unittest.TestCase):
    def _fixture(self):
        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        store = KernelStore(Repository(temp / 'plumb.db'))
        evidence = EvidenceStore(temp / 'evidence')
        ids = IdSequencer()
        task = Task('task-1', 'prod', 'find all RCEs', 'scope', 'simulation_only', status=statuses.RUNNING)
        store.create_task(task)
        work = WorkOrder(
            'wo-93', 'task-1', 'Audit auth RCE', ('c1',), 'vuln_code_exec',
            operation='research', status=statuses.PENDING,
            research_stage='lab:static_analysis',
            artifact_contract={'required_paths': ['analysis_report.md']},
        )
        store.create_work_order(work)
        agent_dir = (temp / 'agents' / 'agent-97').resolve()
        agent_dir.mkdir(parents=True, exist_ok=True)
        cap = CapabilityRequest(
            transport='app-server',
            profile='structured',
            features=FeatureSet(
                required=('native_goal',),
                optional=('images',),
                parameters=(('native_goal_objective', 'Audit all RCE sinks'),),
            ),
        )
        contract = {
            'version': 3,
            'semantics_version': 7,
            'profile': 'structured',
            'dynamic_tools': [
                {'type': 'function', 'name': 'plumb_session_read', 'inputSchema': {'type': 'object'}},
                {'type': 'function', 'name': 'plumb_lab_run', 'inputSchema': {'type': 'object'}},
                {'type': 'function', 'name': 'plumb_artifact_submit', 'inputSchema': {'type': 'object'}},
            ],
            'documentation_search': True,
            'capability_request': cap.as_dict(),
            'network_access': True,
            'tool_result_projection': 'structured_read_v1',
        }
        store._repo.save('agents', 'agent-97', {
            'agent_id': 'agent-97',
            'task_id': 'task-1',
            'expert_id': 'vuln_code_exec',
            'role': 'expert',
            'lane': 'vuln_code_exec',
            'agent_dir': str(agent_dir),
            'thread_id': 'thread-orig-97',
            'tool_contract': contract,
            'tool_contract_version': 3,
            'status': 'blocked',
            'active_session_id': None,
        }, 0)
        author = Session(
            'sess-167', 'wo-93', 'task-1', 'expert',
            delivery_contract_version=3,
            acceptance_items=({'id': 'c1', 'text': 'Audit RCE'},),
            logical_delivery_id='sess-167',
            delivery_round=1,
            agent_id='agent-97',
            thread_id='thread-orig-97',
            status=statuses.SESSION_BLOCKED,
        )
        store.create_session(author)
        return temp, store, evidence, ids, task, work, author, contract, agent_dir

    def test_capability_request_roundtrip_and_session_request_type_guard(self):
        cap = CapabilityRequest(
            transport='app-server',
            profile='structured',
            features=FeatureSet(
                required=('native_goal',),
                optional=('images',),
                parameters=(('native_goal_objective', 'Find RCE'),),
            ),
        )
        restored = CapabilityRequest.from_dict(cap.as_dict())
        self.assertEqual(restored, cap)
        self.assertIsNone(CapabilityRequest.from_dict(None))
        with self.assertRaises(TypeError):
            SessionRequest('task-1', '/tmp/s', '/tmp/t.json', 'prompt',
                           capability_request=cap.as_dict())

    def test_native_goal_substantive_finalization_end_to_end_wiring(self):
        temp, store, evidence, ids, task, work, author, contract, agent_dir = self._fixture()
        broken_final = '{"work_order_id": "wo-93", "status": incomplete truncated'
        evidence.put('task-1', 'sess-167-final', broken_final.encode('utf-8'), kind='session_final_raw')
        evidence.put('task-1', 'staged-1', b'# draft report', kind='staged_expert_artifact')
        store._repo.save('artifact_staging', 'sess-167/call:0', {
            'task_id': 'task-1',
            'work_order_id': 'wo-93',
            'session_id': 'sess-167',
            'logical_delivery_id': 'sess-167',
            'artifact_ref': 'staged-1',
            'status': 'staged',
            'submission': {
                'relative_path': 'analysis_report.md',
                'media_type': 'text/markdown',
                'evidence_refs': [],
                'bytes': 14,
            },
            'simulation': True,
        }, 0)
        diagnostics = [{'path': '$', 'code': 'json_syntax',
                        'message': 'Expecting value (line 1, column 39, char 38).'}]
        result = SimpleNamespace(
            stop_reason=None, output=None,
            output_error='Expecting value (line 1, column 39, char 38).',
            final_text=broken_final,
        )
        state = record_format_failure(store, evidence, author, result, diagnostics)
        self.assertEqual(state['mode'], SUBSTANTIVE_FINALIZATION)
        self.assertIn('Expecting value (line 1, column 39, char 38).', state['reason'])
        self.assertIn('substantive final Delivery', state['reason'])

        claimed = claim_format_session(store, work, 'sess-175')
        repair_sess = Session(
            'sess-175', 'wo-93', 'task-1', 'expert',
            status=statuses.SESSION_RUNNING,
            **claimed,
        )
        store.create_session(repair_sess)

        # Layer 3: prepare_agent must reuse agent-97 + original agent_dir + preserve thread-orig-97
        agent = prepare_agent(store, ids, 'sess-175', 'vuln_code_exec')
        self.assertEqual(agent['agent_id'], 'agent-97')
        self.assertEqual(agent['agent_dir'], str(agent_dir))
        self.assertEqual(agent['thread_id'], 'thread-orig-97')
        loaded_repair = store.load_session('sess-175').record
        self.assertEqual(loaded_repair.agent_id, 'agent-97')
        self.assertEqual(loaded_repair.thread_id, 'thread-orig-97')

        # Layer 1, 2, 4, 5, 7: build_request deserializes CapabilityRequest, keeps contract equal,
        # routes to single-turn _Runtime, bounds budget, wires call_tool with read-only + staging whitelist
        host_calls_seen = []

        class _StubHostTools:
            config = None

            def call(self, req, name, args, call_id):
                host_calls_seen.append((name, args, call_id))
                return {'status': 'succeeded', 'tool': name}

        fake_kernel = SimpleNamespace(
            _store=store,
            _evidence=evidence,
            _ids=ids,
            _clock=_FakeClock(),
            _host_tools=_StubHostTools(),
            _executor=_DummyExecutor(),
            _session_cancelled=lambda tid, sid: False,
            _product_id='prod',
            _work_role=lambda w: 'expert',
        )
        sess_dir = temp / 'sessions' / 'sess-175'
        sess_dir.mkdir(parents=True, exist_ok=True)
        req = build_request(
            fake_kernel, 'task-1', 'sess-175', sess_dir, sess_dir / 'taskpack.json',
            prompt='base prompt', output_schema={'type': 'object'},
        )
        self.assertIsInstance(req.capability_request, CapabilityRequest)
        self.assertTrue(native_goal_requested(req))
        self.assertTrue(req.finalization_only)
        self.assertFalse(_native_goal_active(req))
        self.assertIs(_runtime_type(req), _Runtime)
        self.assertEqual(tool_contract(req), contract)
        self.assertTrue(compatible_tool_contracts(contract, tool_contract(req)))
        self.assertEqual(req.agent_id, 'agent-97')
        self.assertEqual(req.agent_dir, str(agent_dir))
        self.assertEqual(req.thread_id, 'thread-orig-97')
        self.assertEqual(req.timeout_s, DEFAULT_SUBSTANTIVE_FINALIZATION_TIMEOUT_S)
        self.assertEqual(req.max_tool_calls, DEFAULT_SUBSTANTIVE_FINALIZATION_MAX_TOOL_CALLS)
        self.assertEqual(req.max_lab_ops, 0)
        self.assertIsNotNone(req.call_tool)

        # Mutating tool must be deterministically refused
        refused = req.call_tool('plumb_lab_run', {'command': 'id'}, 'call-mut')
        self.assertEqual(refused['status'], 'blocked')
        self.assertEqual(refused['error_kind'], 'finalization_tool_restricted')
        self.assertEqual(host_calls_seen, [])

        # Read-only tool and staging are permitted
        allowed = req.call_tool('plumb_session_read', {'path': 'taskpack.json'}, 'call-ro')
        self.assertEqual(allowed['status'], 'succeeded')
        self.assertEqual(len(host_calls_seen), 1)
        self.assertTrue(can_stage_artifacts(store, work, loaded_repair))

        # Layer 6: Preflight yields real deserialized substantive_finalization contract
        preflight_reqs = list(candidate_requests(fake_kernel, store, work))
        self.assertEqual(len(preflight_reqs), 1)
        _, preflight_req = preflight_reqs[0]
        self.assertIsInstance(preflight_req.capability_request, CapabilityRequest)
        self.assertEqual(preflight_req.capability_request.as_dict(), contract['capability_request'])
        self.assertTrue(preflight_req.finalization_only)

    def test_tool_free_format_repair_clears_leaked_images_capability_and_input_items(self):
        temp, store, evidence, ids, task, work, author, contract, _ = self._fixture()
        raw = '{"work_order_id": "wo-93", "status": "complete"}'
        evidence.put('task-1', 'sess-167-final', raw.encode('utf-8'), kind='session_final_raw')
        diagnostics = [{'path': '$.goal_coverage', 'code': 'required', 'message': 'missing'}]
        result = SimpleNamespace(stop_reason=None, output=json.loads(raw), output_error=None, final_text=raw)
        record_format_failure(store, evidence, author, result, diagnostics)
        claimed = claim_format_session(store, work, 'sess-176')
        repair = Session('sess-176', 'wo-93', 'task-1', 'expert', **claimed)
        store.create_session(repair)
        base = SessionRequest(
            'task-1', '/tmp/s', '/tmp/t.json', 'prompt',
            output_schema={'type': 'object'},
            input_items=({'type': 'localImage', 'path': '/tmp/a.png'},),
            capability_request=CapabilityRequest(transport='app-server', features=FeatureSet(required=('images',))),
            network_access=True,
        )
        repaired = repair_request(store, evidence, repair, base)
        self.assertEqual(repaired.tool_profile, 'format_repair')
        self.assertEqual(repaired.input_items, ())
        self.assertIsNone(repaired.capability_request)
        self.assertFalse(repaired.network_access)
        self.assertFalse(repaired.finalization_only)


class TestGroup2IsolationPauseAndNotStartedLifecycle(unittest.TestCase):
    def _kernel_fixture(self):
        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        store = KernelStore(Repository(temp / 'plumb.db'))
        evidence = EvidenceStore(temp / 'evidence')
        ids = IdSequencer()
        clock = _FakeClock(5000.0)
        from plumb.kernel.ledger import BudgetLedger

        task = Task('task-1', 'prod', 'goal', 'scope', 'simulation_only', status=statuses.RUNNING)
        store.create_task(task)
        store.save_budget('task-1', BudgetLedger(task.budget).as_dict(), 0)
        wo = WorkOrder('wo-1', 'task-1', 'work', ('c1',), 'vuln_code_exec',
                       operation='research', status=statuses.RUNNING)
        store.create_work_order(wo)
        wo_pending = WorkOrder('wo-2', 'task-1', 'pending work', ('c1',), 'dynamic_prober',
                               operation='research', status=statuses.PENDING)
        store.create_work_order(wo_pending)
        from plumb.kernel.lease import LeaseManager

        loop = KernelLoop(
            store=store, evidence_store=evidence, executor=_DummyExecutor(),
            lease_manager=LeaseManager(store, clock=clock, evidence=evidence),
            mount=lambda product_id=None: SimpleNamespace(experts={}),
            ids=ids, clock=clock, product_id='prod',
        )
        return temp, store, evidence, ids, clock, loop, wo, wo_pending

    def test_prestart_internal_error_isolated_writes_not_started_and_refunds_format(self):
        temp, store, evidence, ids, clock, loop, wo, _ = self._kernel_fixture()
        # Set up a format_revision=1 repair session that crashes pre-start with AttributeError
        store._repo.save('delivery_formats', 'orig-1', {
            'task_id': 'task-1', 'work_order_id': 'wo-1', 'role': 'expert',
            'logical_delivery_id': 'orig-1', 'source_session_id': 'orig-1',
            'delivery_round': 1, 'format_revision': 1, 'max_repairs': 2,
            'delivery_contract_version': 3, 'acceptance_items': [],
            'state': 'running', 'current_session_id': 'sess-pre-1',
            'mode': SUBSTANTIVE_FINALIZATION, 'diagnostics': [],
        }, 0)
        sess = Session(
            'sess-pre-1', 'wo-1', 'task-1', 'expert',
            status=statuses.SESSION_RUNNING,
            logical_delivery_id='orig-1',
            repair_of_session_id='orig-1',
            format_revision=1,
            delivery_round=1,
        )
        store.create_session(sess)
        stored_sess = store.load_session('sess-pre-1')
        stored_wo = store.load_work_order('wo-1')
        runtime = SessionRuntime(evidence, 'task-1', 'sess-pre-1')
        runtime.append({'phase': 'registered', 'protocol': 'codex-handshake/v1'})

        def boom(*_args, **_kwargs):
            raise AttributeError("'dict' object has no attribute 'features'")

        loop._execute_locked = boom
        disposition = execute_claimed(loop, stored_wo, None, 'task-1', stored_sess, None)
        self.assertEqual(disposition, gates.BLOCKED)
        # Task remains RUNNING (sibling experts unaffected!)
        self.assertEqual(store.load_task('task-1').record.status, statuses.RUNNING)
        # Explicit not_started receipt written; no fake finished receipt
        self.assertIsNotNone(runtime.read('not_started'))
        self.assertIsNone(runtime.read('finished'))
        lifecycle = runtime.lifecycle_receipt()
        self.assertEqual(lifecycle['terminal_state'], 'not_started')
        self.assertEqual(lifecycle['basis'], 'not_started_receipt')
        self.assertTrue(lifecycle['cleanup_confirmed'])
        self.assertFalse(lifecycle['process_started'])
        # Structured failure metadata + traceback blob recorded
        fail_row = store._repo.load('runtime_failures', 'sess-pre-1')[0]
        self.assertEqual(fail_row['phase'], 'pre_start')
        self.assertIs(fail_row['turn_start_attempted'], False)
        self.assertEqual(fail_row['exception_type'], 'AttributeError')
        self.assertTrue(evidence.exists('task-1', fail_row['traceback_ref']))
        # Pre-turn refund restored format_revision from 1 -> 0
        fmt_after = store._repo.load('delivery_formats', 'orig-1')[0]
        self.assertEqual(fmt_after['format_revision'], 0)
        self.assertEqual(fmt_after['state'], 'pending')

    def test_circuit_breaker_trips_after_three_identical_prestart_errors_and_records_pause_source(self):
        temp, store, evidence, ids, clock, loop, wo, _ = self._kernel_fixture()

        def boom(*_args, **_kwargs):
            raise AttributeError("broken contract attribute")

        loop._execute_locked = boom
        stored_wo = store.load_work_order('wo-1')
        for idx in range(1, INTERNAL_PRESTART_CIRCUIT_BREAKER_THRESHOLD):
            sid = f'sess-cb-{idx}'
            store.create_session(Session(sid, 'wo-1', 'task-1', 'expert', status=statuses.SESSION_RUNNING))
            disp = execute_claimed(loop, stored_wo, None, 'task-1', store.load_session(sid), None)
            self.assertEqual(disp, gates.BLOCKED)

        # 3rd consecutive identical error trips the circuit breaker
        sid3 = 'sess-cb-3'
        store.create_session(Session(sid3, 'wo-1', 'task-1', 'expert', status=statuses.SESSION_RUNNING))
        with self.assertRaises(CoordinatorCircuitBreakerError) as ctx:
            execute_claimed(loop, stored_wo, None, 'task-1', store.load_session(sid3), None)

        # Passing completion through _raise_completion_errors records explicit pause source (never unrecorded)
        with self.assertRaises(CoordinatorCircuitBreakerError):
            loop._raise_completion_errors('task-1', [Completion('wo-1', error=ctx.exception, session_id=sid3)])
        task_after = store.load_task('task-1').record
        self.assertIn(task_after.status, (statuses.PAUSING, statuses.PAUSED))
        details = pause_details(store, task_after)
        self.assertEqual(details['source'], 'coordinator_error')
        self.assertEqual(details['error_type'], 'AttributeError')
        self.assertEqual(details['session_id'], sid3)
        self.assertEqual(details['failure_id'], sid3)
        # Pending work order was frozen to PAUSED
        self.assertEqual(store.load_work_order('wo-2').record.status, statuses.PAUSED)

    def test_storage_error_and_post_spawn_exception_never_isolated(self):
        temp, store, evidence, ids, clock, loop, wo, _ = self._kernel_fixture()
        stored_wo = store.load_work_order('wo-1')

        # 1. sqlite3.OperationalError (shared state / storage) must NOT be isolated
        store.create_session(Session('sess-db', 'wo-1', 'task-1', 'expert', status=statuses.SESSION_RUNNING))
        loop._execute_locked = lambda *_a, **_k: (_ for _ in ()).throw(sqlite3.OperationalError('disk I/O error'))
        with self.assertRaises(sqlite3.OperationalError):
            execute_claimed(loop, stored_wo, None, 'task-1', store.load_session('sess-db'), None)

        # 2. Post-spawn RuntimeError must NOT be isolated
        store.create_session(Session('sess-post', 'wo-1', 'task-1', 'expert', status=statuses.SESSION_RUNNING))
        rt = SessionRuntime(evidence, 'task-1', 'sess-post')
        rt.append({'phase': 'spawned', 'process_group': 999999, 'pid': 999999})
        loop._execute_locked = lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError('mid-run bug'))
        with self.assertRaises(RuntimeError):
            execute_claimed(loop, stored_wo, None, 'task-1', store.load_session('sess-post'), None)
        self.assertIsNone(rt.read('not_started'))

    def test_not_started_refuses_after_spawn_and_native_goal_veto_stays_supreme(self):
        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        evidence = EvidenceStore(temp / 'evidence')
        rt = SessionRuntime(evidence, 'task-1', 'sess-v')
        rt.append({'phase': 'spawned', 'process_group': 123456, 'pid': 123456})
        self.assertFalse(rt.record_not_started(phase='pre_start', reason='too late'))
        self.assertIsNone(rt.read('not_started'))

        rt2 = SessionRuntime(evidence, 'task-1', 'sess-ng')
        rt2.append({'phase': 'native-goal', 'cleanup_confirmed': False})
        rt2.append({'phase': 'finished', 'cleanup_confirmed': True})
        receipt = rt2.lifecycle_receipt()
        self.assertFalse(receipt['cleanup_confirmed'])
        self.assertEqual(receipt['terminal_state'], 'cleanup_unknown')
        self.assertEqual(receipt['basis'], 'native_goal_cleanup_unconfirmed')

    def test_quota_pause_freezes_pending_and_waiting_work_orders_with_registered_pause_source(self):
        temp, store, evidence, ids, clock, loop, wo, wo_pending = self._kernel_fixture()
        wo_waiting = WorkOrder('wo-3', 'task-1', 'waiting work', ('c1',), 'chain_analyst',
                               operation='research', status=statuses.WAITING)
        store.create_work_order(wo_waiting)
        conductor = ConductorLoop.__new__(ConductorLoop)
        conductor._store = store
        conductor._ids = ids
        conductor._kernel = loop
        pause_reason = conductor._check_and_pause_on_quota_exhaustion(
            'task-1', session_id='sess-q1', reason='已超过模型使用上限，可等待2026-12-09重置',
        )
        self.assertIsNotNone(pause_reason)
        task_after = store.load_task('task-1').record
        self.assertEqual(task_after.status, statuses.PAUSED)
        self.assertEqual(store.load_work_order('wo-2').record.status, statuses.PAUSED)
        self.assertEqual(store.load_work_order('wo-3').record.status, statuses.PAUSED)
        details = pause_details(store, task_after)
        self.assertEqual(details['source'], 'provider_quota_exhausted')
        self.assertEqual(details['session_id'], 'sess-q1')


class TestGroup3ControlCharsEvidenceDiagnosticsAndConfigRetry(unittest.TestCase):
    def test_control_char_json_uses_value_preserving_format_repair_and_blocks_claim_edits(self):
        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        store = KernelStore(Repository(temp / 'plumb.db'))
        evidence = EvidenceStore(temp / 'evidence')
        store.create_task(Task('task-1', 'prod', 'goal', 'scope', 'simulation_only'))
        work = WorkOrder('wo-1', 'task-1', 'audit', ('c1',), 'vuln_code_exec', operation='research')
        store.create_work_order(work)
        author = Session('sess-1', 'wo-1', 'task-1', 'expert', delivery_contract_version=3,
                         logical_delivery_id='sess-1', delivery_round=1)
        store.create_session(author)
        # Raw JSON containing an unescaped literal newline inside a finding string (line 3, col 15)
        raw_with_ctrl = (
            '{"work_order_id":"wo-1","status":"complete",'
            '"findings":["HTTP/1.1 200 OK\nX-Test: 1"],'
            '"open_items":[],"artifacts":[],"evidence_produced":[]}'
        )
        evidence.put('task-1', 'sess-1-final', raw_with_ctrl.encode('utf-8'), kind='session_final_raw')
        diag = [{'path': '$', 'code': 'json_syntax',
                 'message': 'Invalid control character at (line 1, column 72, char 71).'}]
        result = SimpleNamespace(
            stop_reason=None, output=None,
            output_error='Invalid control character at (line 1, column 72, char 71).',
            final_text=raw_with_ctrl,
        )
        state = record_format_failure(store, evidence, author, result, diag)
        # Routes to lightweight tool-free format_repair (NOT substantive_finalization or content_rejected)
        self.assertEqual(state['state'], 'pending')
        self.assertIsNone(state.get('mode'))

        claimed = claim_format_session(store, work, 'sess-2')
        repair_sess = Session('sess-2', 'wo-1', 'task-1', 'expert', **claimed)
        store.create_session(repair_sess)

        # Exact control-char escaped JSON passes preservation proof
        exact_output = {
            'work_order_id': 'wo-1', 'status': 'complete',
            'findings': ['HTTP/1.1 200 OK\nX-Test: 1'],
            'open_items': [], 'artifacts': [], 'evidence_produced': [],
        }
        ok_res = SimpleNamespace(output=exact_output, output_error=None, submission_provenance=None)
        self.assertIsNone(repair_content_problem(evidence, repair_sess, ok_res, store=store, allow_empty_artifacts=True))

        # Any claim edit is strictly rejected
        altered_output = {**exact_output, 'findings': ['HTTP/1.1 200 OK\nX-Test: 2']}
        bad_res = SimpleNamespace(output=altered_output, output_error=None, submission_provenance=None)
        self.assertIsNotNone(repair_content_problem(evidence, repair_sess, bad_res, store=store, allow_empty_artifacts=True))

    def test_staging_receipt_warns_missing_refs_and_remaining_required_paths(self):
        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        store = KernelStore(Repository(temp / 'plumb.db'))
        evidence = EvidenceStore(temp / 'evidence')
        ids = IdSequencer()
        store.create_task(Task('task-1', 'prod', 'goal', 'scope', 'simulation_only', status=statuses.RUNNING))
        work = WorkOrder(
            'wo-dep', 'task-1', 'Deploy', ('c1',), 'deployment_engineer',
            operation='research', status=statuses.RUNNING,
            artifact_contract={'required_paths': ['deployment_result.json']},
        )
        store.create_work_order(work)
        sess = Session('sess-dep', 'wo-dep', 'task-1', 'expert', status=statuses.SESSION_RUNNING,
                       delivery_contract_version=3, logical_delivery_id='sess-dep')
        store.create_session(sess)
        evidence.put('task-1', 'lab-4485-receipt', b'{"ok":true}', kind='lab_operation')
        evidence.put('task-1', 'obs-99', b'{"ok":true}', kind='host-tool-observation')

        receipt = stage_artifact(
            store, evidence, ids, sess,
            {
                'relative_path': 'notes.txt',
                'media_type': 'text/plain',
                'content': 'progress note',
                'evidence_refs': ['lab-4485', 'ev:obs-99'],
            },
            'call-1',
        )
        self.assertEqual(receipt['status'], 'succeeded')
        self.assertEqual(receipt['missing_evidence_refs'], ['lab-4485', 'ev:obs-99'])
        self.assertEqual(receipt['suggested_evidence_refs'], {
            'lab-4485': ['lab-4485-receipt'],
            'ev:obs-99': ['obs-99'],
        })
        self.assertIn('evidence_warning', receipt)
        self.assertEqual(receipt['required_paths_remaining'], ['deployment_result.json'])

    def test_citation_inventory_pulls_work_order_host_observations_and_isolates_other_work_orders(self):
        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        store = KernelStore(Repository(temp / 'plumb.db'))
        evidence = EvidenceStore(temp / 'evidence')
        store.create_task(Task('task-1', 'prod', 'goal', 'scope', 'simulation_only', status=statuses.RUNNING))
        work = WorkOrder(
            'wo-1', 'task-1', 'Audit', ('c1',), 'vuln_code_exec',
            operation='research', status=statuses.RUNNING,
            inputs=('inp-1',), dependency_inputs=('dep-1',),
        )
        store.create_work_order(work)
        sess = Session('sess-1', 'wo-1', 'task-1', 'expert', delivery_contract_version=3,
                       logical_delivery_id='sess-1')
        store.create_session(sess)
        for ev_id in ('inp-1', 'dep-1', 'host-obs-wo1', 'lab-10-receipt', 'host-obs-other-wo'):
            evidence.put('task-1', ev_id, b'{}', kind='host-tool-observation')
        store.append_event('evt-1', {'kind': 'host_tool', 'task_id': 'task-1',
                                     'work_order_id': 'wo-1', 'evidence_id': 'host-obs-wo1'})
        store.append_event('evt-2', {'kind': 'lab_finished', 'task_id': 'task-1',
                                     'work_order_id': 'wo-1', 'evidence_id': 'lab-10-receipt'})
        store.append_event('evt-3', {'kind': 'host_tool', 'task_id': 'task-1',
                                     'work_order_id': 'wo-OTHER', 'evidence_id': 'host-obs-other-wo'})

        # Output contains ONLY invalid citations (zero valid citations inside output itself!)
        output = {
            'goal_coverage': [{'criterion_id': 'c1', 'verdict': 'met', 'evidence_ref': ['lab-10']}],
            'artifacts': [],
        }
        inventory = citation_inventory(evidence, sess, output, [], store=store, work=work)
        self.assertEqual(inventory, ['dep-1', 'host-obs-wo1', 'inp-1', 'lab-10-receipt'])
        self.assertNotIn('host-obs-other-wo', inventory)

    def test_strict_config_error_classified_and_never_auto_rearmed(self):
        self.assertTrue(_looks_like_strict_config_error(
            'closed', "Error: unknown field `analytics` in ~/.codex/config.toml"
        ))
        self.assertFalse(_looks_like_strict_config_error('timed out waiting for turn', ''))

        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        store = KernelStore(Repository(temp / 'plumb.db'))
        store.create_task(Task('task-1', 'prod', 'goal', 'scope', 'simulation_only', status=statuses.RUNNING))
        store._repo.save('runtime_failures', 'lead-sess-1', {
            'task_id': 'task-1', 'session_id': 'lead-sess-1', 'work_order_id': None,
            'expert_id': 'conductor', 'phase': 'initialize', 'turn_start_attempted': False,
            'retryable_startup': False, 'error_kind': 'executor_config_invalid',
            'cleanup_confirmed': True,
        }, 0)
        conductor = ConductorLoop.__new__(ConductorLoop)
        conductor._store = store
        self.assertTrue(conductor._lead_failure_is_deterministic_startup('task-1', 'lead-sess-1'))
        self.assertFalse(_recoverable_lead_failure(store._repo.load('runtime_failures', 'lead-sess-1')[0]))


class TestGroup4TimeoutStagingDagContextGateAndLabProcess(unittest.TestCase):
    def test_native_goal_finalization_allows_bounded_staging_and_grants_grace(self):
        cap = CapabilityRequest(
            transport='app-server', profile='structured',
            features=FeatureSet(
                required=('native_goal',),
                parameters=(('native_goal_objective', 'Verify RCE'),),
            ),
        )
        calls = []

        def fake_call(name, args, call_id):
            calls.append((name, call_id))
            return {'status': 'succeeded', 'artifact_ref': f'art-{call_id}'}

        req = SessionRequest(
            'task-1', '/tmp/sess', '/tmp/tp.json', 'prompt',
            output_schema={'type': 'object'},
            role='expert', tool_profile='structured',
            timeout_s=600.0, soft_timeout_s=450.0, max_tool_calls=1,
            capability_request=cap,
            call_tool=fake_call,
        )
        written = []
        transport = SimpleNamespace(
            write=lambda msg: written.append(msg),
            publish=lambda ev: None,
            raw=[],
        )
        from plumb.executor.app_server_state import TurnState

        rt = NativeGoalRuntime(transport, req, 'gpt-test')
        rt.state.thread_id = 'th-1'
        rt.state.turn_id = 'tu-1'
        rt.state.turns['tu-1'] = TurnState(req)
        rt.state.tools['tu-1'] = set()
        rt.tool_calls_count = 5  # Already exceeded max_tool_calls=1!

        # While quiescing=True, ALL tools including plumb_artifact_submit remain blocked
        rt.quiescing = True
        rt.finalizing = True
        rt._server_request({'id': 1, 'method': 'item/tool/call', 'params': {
            'tool': 'plumb_artifact_submit', 'arguments': {}, 'callId': 'c1',
            'threadId': 'th-1', 'turnId': 'tu-1',
        }})
        self.assertEqual(calls, [])
        self.assertFalse(written[-1]['result']['success'])

        # During finalizing=True (not quiescing), plumb_artifact_submit is allowed even over max_tool_calls
        rt.quiescing = False
        rt._server_request({'id': 2, 'method': 'item/tool/call', 'params': {
            'tool': 'plumb_artifact_submit', 'arguments': {}, 'callId': 'c2',
            'threadId': 'th-1', 'turnId': 'tu-1',
        }})
        self.assertEqual(calls, [('plumb_artifact_submit', 'c2')])
        self.assertTrue(written[-1]['result']['success'])

        # Research tools remain blocked during finalizing=True
        rt._server_request({'id': 3, 'method': 'item/tool/call', 'params': {
            'tool': 'plumb_lab_run', 'arguments': {'command': 'id'}, 'callId': 'c3',
            'threadId': 'th-1', 'turnId': 'tu-1',
        }})
        self.assertEqual(len(calls), 1)
        self.assertFalse(written[-1]['result']['success'])

        # Entering _finalize_delivery extends an already-expired deadline by finalization_grace_s
        rt.deadline = time.monotonic() - 10.0
        rt.goal_control.pause_and_stop = lambda: None
        rt._submit_turn = lambda *_a, **_k: None
        rt._drain_tools = lambda: None
        rt._finalize_delivery('host_slice_budget_finalization')
        self.assertGreater(rt.deadline, time.monotonic() + 100.0)

    def test_lab_run_clips_timeout_and_soft_rejects_doomed_launch(self):
        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        store = KernelStore(Repository(temp / 'plumb.db'))
        evidence = EvidenceStore(temp / 'evidence')
        store.create_task(Task('task-1', 'prod', 'goal', 'scope', 'simulation_only', status=statuses.RUNNING))
        wo = WorkOrder('wo-1', 'task-1', 'probe', ('c1',), 'dynamic_prober', operation='research')
        store.create_work_order(wo)
        sess = Session('sess-1', 'wo-1', 'task-1', 'expert', status=statuses.SESSION_RUNNING)
        store.create_session(sess)

        seen_timeouts = []
        fake_lab = SimpleNamespace(
            run=lambda tid, **kw: (seen_timeouts.append(kw.get('execution_timeout_s')),
                                   {'status': 'succeeded', 'cleanup_confirmed': True})[1],
        )
        host = HostTools(None, store, evidence, IdSequencer(), lab=fake_lab)
        req = SessionRequest('task-1', str(temp / 'sess-1'), str(temp / 'tp.json'), 'p')

        # 1. With 250s remaining soft budget (out of 900s), default 1800s is clipped to <= 250s
        rt_ok = SimpleNamespace(
            soft_deadline=time.monotonic() + 250.0,
            deadline=time.monotonic() + 500.0,
            soft_timeout_s=900.0,
            request=req,
            cleaning=False,
        )
        stack = _push_active_runtime(rt_ok)
        try:
            res = host._lab_call(req, 'run', {'command': 'echo ok'}, 'c1', None)
        finally:
            _pop_active_runtime(stack)
        self.assertEqual(res['status'], 'succeeded')
        self.assertEqual(len(seen_timeouts), 1)
        self.assertLessEqual(seen_timeouts[0], 250.5)

        # 2. With <= 60s remaining soft budget (out of 900s), do NOT launch new command
        rt_low = SimpleNamespace(
            soft_deadline=time.monotonic() + 25.0,
            deadline=time.monotonic() + 300.0,
            soft_timeout_s=900.0,
            request=req,
            cleaning=False,
        )
        stack = _push_active_runtime(rt_low)
        try:
            res_low = host._lab_call(req, 'run', {'command': 'sleep 300'}, 'c2', None)
        finally:
            _pop_active_runtime(stack)
        self.assertEqual(res_low['status'], 'failed')
        self.assertEqual(res_low['error_code'], 'slice_budget_exhausted')
        self.assertTrue(res_low['cleanup_confirmed'])
        self.assertEqual(len(seen_timeouts), 1)  # Lab.run was NOT invoked

    def test_lab_runner_cleanup_elapsed_s_and_r10_shell_hint(self):
        proc = subprocess.Popen(
            [sys.executable, '-c', 'import time; time.sleep(5)'],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True,
        )
        try:
            receipt = lab_runner.execute(proc, {'command': 'sleep 5', 'execution_timeout_s': 1.0},
                                         execution_timeout_s=0.15)
        finally:
            if proc.stdout:
                proc.stdout.close()
            if proc.stderr:
                proc.stderr.close()
        self.assertTrue(receipt['timed_out'])
        self.assertTrue(receipt['cleanup_confirmed'])
        self.assertEqual(receipt['timeout_source'], 'remote_command_timeout')
        self.assertIsInstance(receipt['cleanup_elapsed_s'], float)
        self.assertGreaterEqual(receipt['cleanup_elapsed_s'], 0.0)

        hint = LabService._shell_argument_diagnostic_hint({
            'status': 'failed', 'exit_code': 1,
            'stderr': "FileNotFoundError: [Errno 2] No such file or directory: '$*'",
        })
        self.assertIsNotNone(hint)
        self.assertIn('$*', hint)
        self.assertIsNone(LabService._shell_argument_diagnostic_hint({
            'status': 'succeeded', 'exit_code': 0, 'stderr': "No such file: '$*'",
        }))

    def test_dag_context_and_lab_observations_preserve_parallel_lanes_and_blind_review_isolation(self):
        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        store = KernelStore(Repository(temp / 'plumb.db'))
        evidence = EvidenceStore(temp / 'evidence')
        store.create_task(Task('task-1', 'prod', 'goal', 'scope', 'simulation_only', status=statuses.RUNNING))
        store._repo.save('task_capabilities', 'task-1', {'task_id': 'task-1', 'node': {'node_id': 'ecs-1'}}, 0)
        evidence.put('task-1', 'host-obs-1', json.dumps({'tool': 'plumb_lab_run', 'result': {'status': 'succeeded'}}).encode(),
                     kind='host-tool-observation')
        store.append_event('evt-lab-1', {
            'kind': 'host_tool', 'task_id': 'task-1', 'work_order_id': 'wo-dep',
            'tool': 'plumb_lab_run', 'status': 'succeeded', 'evidence_id': 'host-obs-1',
        })

        wo_verify_1 = WorkOrder('wo-v1', 'task-1', 'Verify 1', ('c1',), 'dynamic_prober',
                                operation='research', research_stage='dag:1:auto_verify')
        wo_verify_2 = WorkOrder('wo-v2', 'task-1', 'Verify 2', ('c1',), 'dynamic_prober',
                                operation='research', research_stage='dag:1:auto_verify')
        wo_lead_managed = WorkOrder('wo-lm', 'task-1', 'Static', ('c1',), 'vuln_code_exec',
                                    operation='research', research_stage='')
        wo_exit_review = WorkOrder('wo-rev', 'task-1', 'Review', ('c1',), 'vuln_code_exec',
                                   operation='read', research_stage='dag:1:auto_verify',
                                   exit_review_for='wo-v1')
        wo_challenge = WorkOrder('wo-ch', 'task-1', 'Challenge', ('c1',), 'dynamic_prober',
                                 operation='research', research_stage='dag:1:challenge')

        self.assertTrue(shares_history(wo_verify_1, store))
        self.assertTrue(shares_history(wo_verify_2, store))
        # Parallel DAG siblings MUST keep independent agent lanes!
        self.assertEqual(agent_lane(wo_verify_1, store), 'wo-v1')
        self.assertEqual(agent_lane(wo_verify_2, store), 'wo-v2')
        self.assertNotEqual(agent_lane(wo_verify_1, store), agent_lane(wo_verify_2, store))

        # Blind reviews / challenges stay 100% isolated
        self.assertFalse(shares_history(wo_exit_review, store))
        self.assertFalse(shares_history(wo_challenge, store))

        # Both dag:* and lead_managed ('') with lab node receive context/lab-observations.json
        for wo_ok in (wo_verify_1, wo_lead_managed):
            ctx_root = temp / f'ctx-{wo_ok.work_order_id}' / 'context'
            ctx_root.mkdir(parents=True)
            note = prepare_lab_context(wo_ok, store, evidence, ctx_root)
            self.assertIn('context/lab-observations.json', note)
            self.assertTrue((ctx_root / 'lab-observations.json').is_file())

        # Blind review and challenge NEVER receive lab-observations.json
        for wo_blocked in (wo_exit_review, wo_challenge):
            ctx_root = temp / f'ctx-{wo_blocked.work_order_id}' / 'context'
            ctx_root.mkdir(parents=True)
            self.assertEqual(prepare_lab_context(wo_blocked, store, evidence, ctx_root), '')
            self.assertFalse((ctx_root / 'lab-observations.json').exists())

    def test_lab_process_truncation_pagination_exclude_dirs_and_oversized_skip(self):
        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        src = temp / 'src'
        out = temp / 'out'
        (src / 'app').mkdir(parents=True)
        (src / 'node_modules').mkdir(parents=True)
        (src / 'app' / 'a.py').write_text('exec(x)\nexec(y)\n', encoding='utf-8')
        (src / 'app' / 'b.py').write_text('exec(z)\n', encoding='utf-8')
        (src / 'node_modules' / 'noise.py').write_text('exec(noise)\n', encoding='utf-8')
        big = src / 'app' / 'huge.py'
        big.write_text('exec(big)\n', encoding='utf-8')

        # 1. exclude_dirs skips node_modules; max_matches=2 truncates cleanly & persists 2 records
        planned = plan_lab_process(
            {
                'action': 'text_search',
                'source_path': str(src),
                'patterns': [r'exec\('],
                'include_suffixes': ['.py'],
                'exclude_dirs': ['node_modules'],
                'output_name': 'page1.jsonl',
                'max_matches': 2,
            },
            source_roots=(str(src),),
            output_root=str(out),
        )
        # Simulate MAX_FILE_BYTES small enough to trigger oversized skip on huge.py without writing 64 MiB
        orig_stat = Path.stat
        with patch.object(lab_process, 'MAX_FILE_BYTES', 9):
            # huge.py is 10 bytes > 9; a.py is 16 bytes -> set limit to 100 and patch only huge.py? Simpler:
            pass
        # Make huge.py larger than a patched 20-byte limit while a.py (16B) and b.py (8B) stay under 20B
        big.write_text('x = ' + 'A' * 40 + '\nexec(big)\n', encoding='utf-8')
        with patch.object(lab_process, 'MAX_FILE_BYTES', 25):
            summary1 = lab_process.execute(planned)
        self.assertTrue(summary1['truncated'])
        self.assertEqual(summary1['truncation_reason'], 'max_matches')
        self.assertEqual(summary1['matches'], 2)
        self.assertEqual(summary1['returned_matches'], 2)
        self.assertIn('resume_after_path', summary1)
        self.assertIn('top_matching_files', summary1)
        self.assertFalse((out / 'page1.jsonl.tmp').exists())
        lines1 = [json.loads(line) for line in (out / 'page1.jsonl').read_text().splitlines()]
        self.assertEqual(len(lines1), 2)
        self.assertTrue(all('node_modules' not in row['path'] for row in lines1))

        # 2. Page 2 resumes cleanly via start_after_path and skips huge.py with skipped_oversized_files=1
        planned2 = plan_lab_process(
            {
                'action': 'text_search',
                'source_path': str(src),
                'patterns': [r'exec\('],
                'include_suffixes': ['.py'],
                'exclude_dirs': ['node_modules'],
                'start_after_path': summary1['resume_after_path'],
                'output_name': 'page2.jsonl',
                'max_matches': 10,
            },
            source_roots=(str(src),),
            output_root=str(out),
        )
        with patch.object(lab_process, 'MAX_FILE_BYTES', 25):
            summary2 = lab_process.execute(planned2)
        self.assertFalse(summary2['truncated'])
        self.assertEqual(summary2['skipped_oversized_files'], 1)
        self.assertEqual(summary2['matches'], 1)
        lines2 = [json.loads(line) for line in (out / 'page2.jsonl').read_text().splitlines()]
        self.assertTrue(lines2[0]['path'].endswith('b.py'))

    def test_gate_dependencies_aggregates_multiple_independent_domain_rejections(self):
        from plumb.contracts.plan import ProposedWorkOrder
        from plumb.workflow.conductor import gate as conductor_gate

        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        store = KernelStore(Repository(temp / 'plumb.db'))
        store.create_task(Task('task-1', 'prod', 'goal', 'scope', 'simulation_only', status=statuses.RUNNING))
        proposal = ProposedWorkOrder(
            profile_id='vuln_code_exec', goal='audit', acceptance=('c1',),
            operation='research', targets=(), priority=1,
            depends_on=(),
        )
        verdict = conductor_gate.ProposalVerdict(proposal=proposal, disposition=conductor_gate.ACCEPTED, reason='')
        with patch.object(conductor_gate, '_stack_mismatch_problem', return_value='stack mismatch reason'), \
             patch.object(conductor_gate, '_port_binding_problem', return_value='zero candidates reason'):
            outcomes = conductor_gate.gate_dependencies(store, 'task-1', [verdict])
        self.assertEqual(len(outcomes), 1)
        self.assertEqual(outcomes[0].disposition, conductor_gate.REJECTED)
        self.assertIn('stack mismatch reason', outcomes[0].reason)
        self.assertIn('zero candidates reason', outcomes[0].reason)
        self.assertEqual(outcomes[0].field, 'profile_id')


class TestGroup5AdversarialCrossReviewRegressions(unittest.TestCase):
    def test_native_goal_finalize_resets_quiescing_grants_grace_before_pause_and_unifies_counter(self):
        from plumb.executor.app_server import _TimedOut
        from plumb.executor.app_server_state import TurnState

        cap = CapabilityRequest(
            transport='app-server', profile='structured',
            features=FeatureSet(
                required=('native_goal',),
                parameters=(('native_goal_objective', 'Verify all RCEs'),),
            ),
        )
        calls = []

        def fake_call(name, args, call_id):
            calls.append((name, call_id))
            return {'status': 'succeeded', 'artifact_ref': f'art-{call_id}'}

        req = SessionRequest(
            'task-1', '/tmp/sess', '/tmp/tp.json', 'prompt',
            output_schema={'type': 'object'},
            role='expert', tool_profile='structured',
            timeout_s=600.0, soft_timeout_s=450.0, max_tool_calls=2,
            capability_request=cap,
            call_tool=fake_call,
        )
        written = []
        transport = SimpleNamespace(
            write=lambda msg: written.append(msg),
            publish=lambda ev: None,
            raw=[],
        )
        rt = NativeGoalRuntime(transport, req, 'gpt-test')
        rt.state.thread_id = 'th-1'
        rt.state.turn_id = 'tu-1'
        rt.state.turns['tu-1'] = TurnState(req)
        rt.state.tools['tu-1'] = set()

        # Simulate real pause_and_stop() checking self._timed_out() and setting quiescing=True!
        pause_checked_not_timed_out = []

        def real_like_pause_and_stop():
            pause_checked_not_timed_out.append(not rt._timed_out())
            rt.quiescing = True

        rt.goal_control.pause_and_stop = real_like_pause_and_stop
        rt._submit_turn = lambda *_a, **_k: None
        rt._drain_tools = lambda: None

        # Pre-condition: wall deadline already expired AND 2 staging calls were used over budget in research
        rt.deadline = time.monotonic() - 10.0
        rt.tool_calls_count = 2
        rt.quiescing = False
        rt.finalizing = False
        for i in range(2):
            answer_tool(rt, {'id': 10 + i, 'method': 'item/tool/call', 'params': {
                'tool': 'plumb_artifact_submit', 'arguments': {}, 'callId': f'pre-{i}',
                'threadId': 'th-1', 'turnId': 'tu-1',
            }})
        # Exempt staging must NOT have incremented tool_calls_count
        self.assertEqual(rt.tool_calls_count, 2)
        self.assertEqual(rt.finalization_staging_calls, 2)

        # Now enter _finalize_delivery: deadline must be extended BEFORE pause_and_stop, and quiescing reset to False AFTER!
        rt._finalize_delivery('host_slice_budget_finalization')
        self.assertEqual(pause_checked_not_timed_out, [True])
        self.assertFalse(rt.quiescing)
        self.assertTrue(rt.finalizing)

        # Remaining staging calls up to MAX_FINALIZATION_STAGING_CALLS succeed via _server_request;
        # the next call returns soft refusal (NOT ExecutorError!)
        from plumb.executor.host_calls import MAX_FINALIZATION_STAGING_CALLS

        remaining_staging = MAX_FINALIZATION_STAGING_CALLS - 2
        for i in range(remaining_staging):
            rt._server_request({'id': 20 + i, 'method': 'item/tool/call', 'params': {
                'tool': 'plumb_artifact_submit', 'arguments': {}, 'callId': f'fin-{i}',
                'threadId': 'th-1', 'turnId': 'tu-1',
            }})
            self.assertTrue(written[-1]['result']['success'])
        self.assertEqual(rt.finalization_staging_calls, MAX_FINALIZATION_STAGING_CALLS)
        self.assertEqual(rt.tool_calls_count, 2)  # Never ate the +6 hard-kill buffer

        # Next staging call beyond MAX_FINALIZATION_STAGING_CALLS returns clean soft refusal, never raises ExecutorError
        rt._server_request({'id': 99, 'method': 'item/tool/call', 'params': {
            'tool': 'plumb_artifact_submit', 'arguments': {}, 'callId': 'fin-overflow',
            'threadId': 'th-1', 'turnId': 'tu-1',
        }})
        self.assertFalse(written[-1]['result']['success'])
        self.assertEqual(len(calls), MAX_FINALIZATION_STAGING_CALLS)

        # Verify idle_timeout does NOT masquerade as host_slice_budget_finalization in _await_research
        rt2 = NativeGoalRuntime(transport, req, 'gpt-test')
        rt2.soft_timeout_s = 450.0
        rt2.deadline = time.monotonic() + 600.0
        rt2.idle_timeout_s = 1.0
        rt2.state.turn_id = 'tu-idle'
        rt2.last_turn_activity = time.monotonic() - 10.0
        rt2._research_reason = lambda: None
        with self.assertRaises(_TimedOut):
            rt2._await_research()

    def test_substantive_finalization_blocks_lab_read_observe_subagent_bridge_and_enforces_max_lab_ops_zero(self):
        from plumb.executor.app_server_state import TurnState
        from plumb.kernel.admission import capacity_reason
        from plumb.kernel.agents import _route_thread

        # 1. _Runtime with finalization_only=True MUST NOT enable SubagentBridge even when subagents requested
        cap_sub = CapabilityRequest(
            transport='app-server', profile='structured',
            features=FeatureSet(required=('subagents',)),
        )
        req_fin = SessionRequest(
            'task-1', '/tmp/s', '/tmp/t.json', 'prompt',
            output_schema={'type': 'object'}, role='expert', tool_profile='structured',
            capability_request=cap_sub, finalization_only=True, max_lab_ops=0,
            call_tool=lambda n, a, c: {'status': 'succeeded'},
        )
        rt = _Runtime(SimpleNamespace(write=lambda m: None, raw=[]), req_fin, 'gpt-test',
                      enable_native_subagents=True)
        self.assertIsNone(rt.subagent_bridge)
        self.assertIsNone(rt.subagent_runner)

        # 2. max_lab_ops=0 actually blocks plumb_lab_observe / plumb_lab_read in answer_tool!
        written = []
        rt.transport = SimpleNamespace(write=lambda m: written.append(m), raw=[])
        rt.state.thread_id = 'th-1'
        rt.state.turn_id = 'tu-1'
        answer_tool(rt, {'id': 1, 'method': 'item/tool/call', 'params': {
            'tool': 'plumb_lab_observe', 'arguments': {}, 'callId': 'c-obs',
            'threadId': 'th-1', 'turnId': 'tu-1',
        }})
        self.assertFalse(written[-1]['result']['success'])
        self.assertIn('lab_op_budget_exhausted', written[-1]['result']['contentItems'][0]['text'])

        # 3. _route_thread with preserve_thread=True preserves thread_id even when contract version changes (v1->v3)
        agent = {'agent_id': 'a1', 'thread_id': 'th-v1', 'tool_contract_version': 1, 'role': 'expert'}
        migrated_sess = Session('s2', 'wo-1', 'task-1', 'expert', delivery_contract_version=3,
                                repair_of_session_id='s1')
        routed = _route_thread(agent, migrated_sess, preserve_thread=True)
        self.assertEqual(routed['thread_id'], 'th-v1')

        # 4. capacity_reason waits when substantive_finalization source_agent_id is busy
        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        store = KernelStore(Repository(temp / 'plumb.db'))
        store.create_task(Task('task-1', 'prod', 'goal', 'scope', 'simulation_only', status=statuses.RUNNING))
        work = WorkOrder('wo-1', 'task-1', 'audit', ('c1',), 'vuln_code_exec',
                         operation='research', research_stage='dag:1:audit')
        store.create_work_order(work)
        store._repo.save('agents', 'agent-orig', {
            'agent_id': 'agent-orig', 'task_id': 'task-1', 'lane': 'vuln_code_exec',
            'active_session_id': 'other-running-sess', 'thread_id': 'th-orig',
        }, 0)
        store._repo.save('delivery_formats', 'orig-1', {
            'task_id': 'task-1', 'work_order_id': 'wo-1', 'logical_delivery_id': 'orig-1',
            'state': 'pending', 'mode': SUBSTANTIVE_FINALIZATION, 'source_agent_id': 'agent-orig',
        }, 0)
        policy = SimpleNamespace(provider_id='default', max_inflight=4, max_inflight_per_task=4,
                                 provider_max_inflight=4)
        reason = capacity_reason(store, 'task-1', policy, work=work)
        self.assertIsNotNone(reason)
        self.assertIn('original author Agent', reason)

    def test_executor_config_invalid_blocks_auto_recovery_but_unbricks_on_explicit_continue(self):
        from plumb.kernel.replacement_failures import continue_failed_work
        from plumb.kernel.runtime_failures import retry_state
        from plumb.kernel.runtime_recovery import recover_startup_failures

        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        store = KernelStore(Repository(temp / 'plumb.db'))
        evidence = EvidenceStore(temp / 'evidence')
        ids = IdSequencer()
        store.create_task(Task('task-1', 'prod', 'goal', 'scope', 'simulation_only', status=statuses.PAUSED))
        lead_sess = Session('lead-1', 'lead-1', 'task-1', 'lead', status=statuses.SESSION_BLOCKED)
        store.create_session(lead_sess)
        fail_body = {
            'task_id': 'task-1', 'session_id': 'lead-1', 'work_order_id': None,
            'expert_id': 'conductor', 'phase': 'initialize', 'turn_start_attempted': False,
            'retryable_startup': False, 'error_kind': 'executor_config_invalid',
            'cleanup_confirmed': True, 'reason': 'unknown field analytics',
            'resolved': False, 'retry_at': None, 'active_session_id': None,
        }
        store._repo.save('runtime_failures', 'lead-1', fail_body, 0)
        store._repo.save('runtime_retry_state', 'lead:task-1', fail_body, 0)

        # 1. Background auto-recovery (explicit_resume=False) MUST NOT rearm executor_config_invalid
        recover_startup_failures(store, evidence, 'task-1', 2000.0, explicit_resume=False)
        self.assertIsNone(retry_state(store, 'task-1')['retry_at'])

        # 2. Explicit operator /continue (explicit_resume=True) MUST rearm 1 probe AND keep retryable_startup=False!
        recover_startup_failures(store, evidence, 'task-1', 2000.0, explicit_resume=True)
        rearmed = retry_state(store, 'task-1')
        self.assertEqual(rearmed['retry_at'], 2000.0)
        self.assertIs(rearmed['retryable_startup'], False)

        # 3. Also verify continue_failed_work unbricks when retry_at is None
        store._repo.save('runtime_retry_state', 'lead:task-1', {**rearmed, 'retry_at': None},
                         store._repo.load('runtime_retry_state', 'lead:task-1')[1])
        continue_failed_work(store, ids, 'task-1', 2100.0)
        rearmed2 = retry_state(store, 'task-1')
        self.assertEqual(rearmed2['retry_at'], 2100.0)
        self.assertIs(rearmed2['retryable_startup'], False)

    def test_dag_work_order_skips_legacy_material_index_and_handles_runtime_busy_and_finished_false(self):
        from plumb.kernel.ledger import BudgetLedger
        from plumb.kernel.lease import LeaseManager
        from plumb.kernel.product_material_index import prepare_product_material_index_context
        from plumb.persistence.session_runtime import RuntimeBusy

        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        store = KernelStore(Repository(temp / 'plumb.db'))
        evidence = EvidenceStore(temp / 'evidence')
        ids = IdSequencer()
        clock = _FakeClock(3000.0)
        task = Task('task-1', 'prod', 'goal', 'scope', 'simulation_only', status=statuses.RUNNING)
        store.create_task(task)
        store.save_budget('task-1', BudgetLedger(task.budget).as_dict(), 0)

        # Create a stale/broken legacy materials/index.json on disk for prod
        legacy_dir = Path(store.sessions_root) / 'prod' / 'materials'
        legacy_dir.mkdir(parents=True, exist_ok=True)
        (legacy_dir / 'index.json').write_text('{"broken": true}', encoding='utf-8')
        wo_dag = WorkOrder('wo-dag', 'task-1', 'verify', ('c1',), 'dynamic_prober',
                           operation='research', research_stage='dag:1:auto_verify')
        store.create_work_order(wo_dag)
        sess_dir = temp / 'sess-dag'
        sess_dir.mkdir()
        # Must NOT raise on stale legacy materials/index.json!
        ctx_out = prepare_product_material_index_context(wo_dag, store, sess_dir, evidence=evidence)
        self.assertEqual(ctx_out, '')

        # finished(cleanup_confirmed=False) without spawned MUST report cleanup_confirmed=False
        rt = SessionRuntime(evidence, 'task-1', 'sess-fin-false')
        rt.append({'phase': 'registered', 'protocol': 'codex-handshake/v1'})
        rt.append({'phase': 'finished', 'cleanup_confirmed': False})
        lc = rt.lifecycle_receipt()
        self.assertFalse(lc['cleanup_confirmed'])
        self.assertEqual(lc['terminal_state'], 'cleanup_unknown')

        # RuntimeBusy inside execute_claimed MUST propagate untouched without writing not_started or mutating session
        sess_busy = Session('sess-busy', 'wo-dag', 'task-1', 'expert', status=statuses.SESSION_RUNNING)
        store.create_session(sess_busy)
        loop = KernelLoop(
            store=store, evidence_store=evidence, executor=_DummyExecutor(),
            lease_manager=LeaseManager(store, clock=clock, evidence=evidence),
            mount=lambda product_id=None: SimpleNamespace(experts={}),
            ids=ids, clock=clock, product_id='prod',
        )
        loop._execute_locked = lambda *_a, **_k: (_ for _ in ()).throw(RuntimeBusy('locked by live pid'))
        with self.assertRaises(RuntimeBusy):
            execute_claimed(loop, store.load_work_order('wo-dag'), None, 'task-1',
                            store.load_session('sess-busy'), None)
        self.assertEqual(store.load_session('sess-busy').record.status, statuses.SESSION_RUNNING)
        self.assertIsNone(SessionRuntime(evidence, 'task-1', 'sess-busy').read('not_started'))

    def test_lab_process_exact_cursor_pagination_nested_dirs_sibling_dash_and_single_file_overflow(self):
        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        root_b = temp / 'root_z'
        root_a = temp / 'root_a'
        out = temp / 'out'
        # Construct all 3 pagination traps simultaneously:
        # 1) root_z passed before root_a (unsorted multi-root)
        # 2) /root_a/z.py at top level + /root_a/a/rce.py in subdir (os.walk order != lexicographic)
        # 3) /root_a/api/z.py + /root_a/api-gateway/rce.py ('-' < '/' trap)
        # 4) single file /root_a/api/z.py with 5 matches > max_matches=2 (single-file overflow!)
        (root_a / 'a').mkdir(parents=True)
        (root_a / 'api').mkdir(parents=True)
        (root_a / 'api-gateway').mkdir(parents=True)
        root_b.mkdir(parents=True)
        (root_a / 'z.py').write_text('exec("top-z")\n', encoding='utf-8')
        (root_a / 'a' / 'rce.py').write_text('exec("subdir-a")\n', encoding='utf-8')
        (root_a / 'api' / 'z.py').write_text(
            '\n'.join(f'exec("api-{i}")' for i in range(1, 6)) + '\n', encoding='utf-8',
        )
        (root_a / 'api-gateway' / 'rce.py').write_text('exec("api-gw")\n', encoding='utf-8')
        (root_b / 'tail.py').write_text('exec("root-z")\n', encoding='utf-8')

        collected = []
        cursor_path = None
        cursor_line = None
        for page in range(1, 15):
            args = {
                'action': 'text_search',
                'source_path': str(root_a),
                'patterns': [r'exec\('],
                'include_suffixes': ['.py'],
                'output_name': f'p{page}.jsonl',
                'max_matches': 2,
            }
            if cursor_path:
                args['start_after_path'] = cursor_path
            if cursor_line:
                args['start_after_line'] = cursor_line
            planned = plan_lab_process(
                args,
                source_roots=(str(root_a), str(root_b)),
                output_root=str(out),
                source_paths=(str(root_b), str(root_a)),  # intentionally unsorted!
            )
            summary = lab_process.execute(planned)
            rows = [json.loads(line) for line in (out / f'p{page}.jsonl').read_text().splitlines() if line]
            collected.extend((row['path'], row['line'], row['text']) for row in rows)
            if not summary['truncated']:
                break
            cursor_path = summary['resume_after_path']
            cursor_line = summary.get('resume_after_line')
        else:
            self.fail('Pagination hit infinite loop!')

        # All 9 matches across ALL directories, sibling dash dir, multi-root, and 5-match single file!
        self.assertEqual(len(collected), 9)
        self.assertEqual(len(set(collected)), 9)  # Zero duplicates!
        texts = {text for _, _, text in collected}
        self.assertEqual(texts, {
            'exec("top-z")', 'exec("subdir-a")', 'exec("api-gw")', 'exec("root-z")',
            'exec("api-1")', 'exec("api-2")', 'exec("api-3")', 'exec("api-4")', 'exec("api-5")',
        })

    def test_glob_required_paths_citation_filtering_and_succeeded_lab_run_not_overwritten(self):
        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        store = KernelStore(Repository(temp / 'plumb.db'))
        evidence = EvidenceStore(temp / 'evidence')
        ids = IdSequencer()
        store.create_task(Task('task-1', 'prod', 'goal', 'scope', 'simulation_only', status=statuses.RUNNING))
        work = WorkOrder(
            'wo-cr', 'task-1', 'Report', ('c1',), 'report_writer',
            operation='research', status=statuses.RUNNING,
            artifact_contract={'required_paths': ['reports/*/*/*/analysis_report.md']},
        )
        store.create_work_order(work)
        sess = Session('sess-cr', 'wo-cr', 'task-1', 'expert', status=statuses.SESSION_RUNNING,
                       delivery_contract_version=3, logical_delivery_id='sess-cr')
        store.create_session(sess)
        evidence.put('task-1', 'obs-ok', b'{}', kind='host-tool-observation')
        evidence.put('task-1', 'obs-read', b'{}', kind='host-tool-observation')
        evidence.put('task-1', 'obs-fail', b'{}', kind='host-tool-observation')

        # Glob required_paths matches reports/unauth/c1/p1/analysis_report.md -> NO false remaining warning!
        rec = stage_artifact(
            store, evidence, ids, sess,
            {
                'relative_path': 'reports/unauth/c1/p1/analysis_report.md',
                'media_type': 'text/markdown',
                'content': '# Full 12-section report',
                'evidence_refs': ['obs-ok'],
            },
            'call-glob',
        )
        self.assertNotIn('required_paths_remaining', rec)

        # citation_inventory excludes plumb_session_read and failed tool events
        store.append_event('e1', {'kind': 'host_tool', 'task_id': 'task-1', 'work_order_id': 'wo-cr',
                                  'tool': 'plumb_lab_run', 'status': 'succeeded', 'evidence_id': 'obs-ok'})
        store.append_event('e2', {'kind': 'host_tool', 'task_id': 'task-1', 'work_order_id': 'wo-cr',
                                  'tool': 'plumb_session_read', 'status': 'succeeded', 'evidence_id': 'obs-read'})
        store.append_event('e3', {'kind': 'host_tool', 'task_id': 'task-1', 'work_order_id': 'wo-cr',
                                  'tool': 'plumb_lab_run', 'status': 'failed', 'evidence_id': 'obs-fail'})
        inv = citation_inventory(evidence, sess, {'goal_coverage': [], 'artifacts': []}, [], store=store, work=work)
        self.assertEqual(inv, ['obs-ok'])

        # HostTools._lab_call NEVER overwrites a succeeded command even if cutoff fired during teardown
        def fake_lab_run(tid, **kw):
            kw['cancelled']()  # Trigger cutoff check right as command finishes with exit 0!
            return {'status': 'succeeded', 'exit_code': 0, 'cleanup_confirmed': True}

        host = HostTools(None, store, evidence, ids, lab=SimpleNamespace(run=fake_lab_run))
        req = SessionRequest('task-1', str(temp / 'sess-cr'), str(temp / 'tp.json'), 'p')
        rt_expiring = SimpleNamespace(
            soft_deadline=time.monotonic() + 100.0,
            deadline=time.monotonic() + 200.0,
            soft_timeout_s=300.0,
            request=req,
            cleaning=False,
        )
        # Force cutoff callback to return True inside fake_lab_run while keeping remaining > min_start_s initially
        with patch('plumb.executor.host_calls.active_tool_budget_hook',
                   return_value=(100.0, lambda: True, 300.0, True)):
            out_res = host._lab_call(req, 'run', {'command': 'echo ok'}, 'c-ok', None)
        self.assertEqual(out_res['status'], 'succeeded')


if __name__ == '__main__':
    unittest.main()
