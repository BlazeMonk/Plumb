"""Sprint 1 Track 1B regression suite: host_control auto-wake, RPC deadlock fix & executor recovery."""

from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
import queue
import tempfile
import unittest
from unittest import mock

from plumb.contracts.app_server import AppServerPolicy
from plumb.contracts.delivery import Delivery
from plumb.contracts.executor import CapabilityRequest, FeatureSet, SessionRequest
from plumb.contracts.plan import ProposedWorkOrder
from plumb.executor.app_server import ProtocolTimeout, _Runtime
from plumb.executor.base import ExecutorError
from plumb.executor.codex import CodexError
from plumb.executor.native_goal_runtime import NativeGoalRuntime
from plumb.kernel import IdSequencer, KernelStore, LeaseManager, ManualClock, statuses
from plumb.kernel.agents import AGENTS, bind_runtime, prepare_agent
from plumb.kernel.delivery_waits import record_wait_request, settle_wait_request
from plumb.kernel.effective_tags import ENVIRONMENT_CHANGING, RUNTIME_DEPENDENT
from plumb.kernel.gates import GateOutcome, PARTIAL
from plumb.kernel.host_refusals import record_refusal
from plumb.kernel.host_waits import RESOLVED, pending_host_waits, reconcile_host_waits, wait_outcome
from plumb.kernel.loop import KernelLoop
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.replacement_failures import replacement_failure_problem
from plumb.kernel.research_contract import bind as bind_research_contract
from plumb.kernel.runtime_failures import (
    MAX_POST_TURN_PROTOCOL_RETRIES,
    execution_failures,
    record_failure,
    retry_state,
    settle_failed_session,
)
from plumb.kernel.store import Stored
from plumb.kernel.work_replacement import inherit_replacement, replacement_problem
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.service.environment_changes import HELD, RELEASED, active_holds
from plumb.workflow.conductor.external_input import input_brief
from plumb.workflow.conductor.impact import record_claim_basis
from plumb.workflow.conductor.lead_context import work_state_line


class _DeadlockCheckingTransport:
    """Fake stdio transport that withholds thread/goal/get ACK until item/tool/call is answered."""

    def __init__(self, *, interleaved_tool_during_goal_get=True):
        self.process = mock.Mock(returncode=0, pid=4242)
        self.process.poll.return_value = 0
        self.forced_shutdown = False
        self.raw = ''
        self.diagnostics = {
            'transport': 'app-server',
            'process_started': True,
            'exit_code': 0,
            'before_cleanup_exit_code': 0,
            'forced_shutdown': False,
            'cleanup_signals': [],
            'io': {'stdout': {'bytes': 0, 'eof': True, 'first_receive_s': 0.0},
                   'stderr': {'bytes': 0, 'eof': True, 'first_receive_s': None}},
            'reader_errors': {},
            'stderr': '',
        }
        self._next_id = 0
        self._watched_responses = {}
        self.incoming = queue.Queue()
        self.written = []
        self.sent_calls = []
        self.answered_tool_ids = set()
        self._deferred_goal_get_id = None
        self._interleaved_tool_during_goal_get = interleaved_tool_during_goal_get
        self.published = []
        self.closed = 0

    def start(self):
        return None

    def publish(self, frame):
        self.published.append(frame)

    def write(self, body):
        self.written.append(body)
        if 'id' in body and 'method' not in body:
            self.answered_tool_ids.add(body['id'])
            if (self._deferred_goal_get_id is not None
                    and {'tool-prequeued', 'tool-interleaved'} <= self.answered_tool_ids):
                req_id, self._deferred_goal_get_id = self._deferred_goal_get_id, None
                self._watched_responses[req_id] = 0.001
                self.incoming.put({
                    'id': req_id,
                    'result': {'goal': {
                        'status': 'paused',
                        'objective': 'Audit authorized target',
                        'createdAt': '2026-12-02T00:00:00Z',
                        'tokenBudget': None,
                    }},
                })

    def send(self, method, params, *, watch_response=False):
        self._next_id += 1
        req_id = self._next_id
        self.sent_calls.append((method, params, watch_response))
        if watch_response:
            self._watched_responses[req_id] = None
        if method == 'thread/goal/get' and self._interleaved_tool_during_goal_get:
            self._interleaved_tool_during_goal_get = False
            # Simulate codex app-server emitting item/tool/call right before servicing thread/goal/get
            # and blocking thread/goal/get's response until BOTH tool calls receive a response!
            self.incoming.put({
                'id': 'tool-interleaved',
                'method': 'item/tool/call',
                'params': {'threadId': 'thread-1', 'turnId': 'turn-1', 'callId': 'c-2',
                           'tool': 'plumb_lab_read', 'arguments': {}},
            })
            if {'tool-prequeued', 'tool-interleaved'} <= self.answered_tool_ids:
                self._watched_responses[req_id] = 0.001
                self.incoming.put({
                    'id': req_id,
                    'result': {'goal': {
                        'status': 'paused',
                        'objective': 'Audit authorized target',
                        'createdAt': '2026-12-02T00:00:00Z',
                        'tokenBudget': None,
                    }},
                })
            else:
                self._deferred_goal_get_id = req_id
        else:
            self._watched_responses[req_id] = 0.001
            self.incoming.put({'id': req_id, 'result': self._default_result(method)})
        return req_id

    @staticmethod
    def _default_result(method):
        if method == 'initialize':
            return {'userAgent': 'codex-test'}
        if method in ('thread/start', 'thread/resume'):
            return {'thread': {'id': 'thread-1', 'path': '/tmp/rollout'}}
        if method == 'thread/goal/set':
            return {'goal': {
                'status': 'paused',
                'objective': 'Audit authorized target',
                'createdAt': '2026-12-02T00:00:00Z',
                'tokenBudget': None,
            }}
        if method == 'thread/goal/get':
            return {'goal': None}
        if method == 'thread/goal/clear':
            return {}
        return {'turn': {'id': 'turn-1'}}

    def response_deadline(self, identifier, deadline):
        import time

        received_at = self._watched_responses.get(identifier)
        expired = time.monotonic() >= deadline and (received_at is None or received_at > deadline)
        return received_at, expired

    def forget_response(self, identifier):
        self._watched_responses.pop(identifier, None)

    def receive(self, timeout=0.01):
        try:
            return self.incoming.get_nowait()
        except queue.Empty:
            return None

    def close(self):
        self.closed += 1
        self.publish({'phase': 'finished', 'process_group': 4242, 'cleanup_confirmed': True,
                      **self.diagnostics})


class _LegacyTwoArgTransport:
    """Fake transport whose send(method, params) has no watch_response parameter."""

    def __init__(self):
        self.calls = []
        self._queue = queue.Queue()

    def send(self, method, params):
        req_id = len(self.calls) + 1
        self.calls.append((method, params))
        self._queue.put({'id': req_id, 'result': {'ok': True}})
        return req_id

    def receive(self):
        return self._queue.get_nowait()


class Sprint1HostWaitsAndBriefTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = KernelStore(Repository(self.root / 'store.db'))
        self.evidence = EvidenceStore(self.root / 'evidence')
        self.ids = IdSequencer()
        self.clock = ManualClock(start=1000.0)
        self.leases = LeaseManager(self.store, self.clock)
        self.task = Task(
            task_id='task-1',
            product_id='prod-1',
            goal='Verify host_control auto wake',
            scope='authorized',
            mode='simulation_only',
            status=statuses.RUNNING,
        )
        self.store.create_task(self.task)
        self.store.save_budget('task-1', {}, 0)
        bind_research_contract(self.store, self.task, self.clock.now())
        self.store.append_decision('op-approve', {
            'by': 'operator', 'task_id': 'task-1', 'disposition': 'approved',
        })
        self.store._repo.save('task_capabilities', 'task-1', {
            'node': {'node_id': 'node-1', 'host': '203.0.113.10', 'port': 22},
        }, 0)

    def tearDown(self):
        self.temp.cleanup()

    def _put_waiting_on_shared_hold(self):
        owner = WorkOrder(
            'wo-owner', 'task-1', 'deploy target', ('deploy target',),
            'deployment_engineer', status=statuses.RUNNING, attempts=1,
            research_stage='lab:environment:deployment',
            effective_tags=(ENVIRONMENT_CHANGING, RUNTIME_DEPENDENT),
        )
        consumer = WorkOrder(
            'wo-consumer', 'task-1', 'probe live surface', ('probe surface',),
            'surface_mapper', status=statuses.RUNNING, attempts=1,
            research_stage='lab:dynamic',
            effective_tags=(RUNTIME_DEPENDENT,),
        )
        self.store.create_work_order(owner)
        self.store.create_work_order(consumer)
        owner_sess = Session('sess-owner', 'wo-owner', 'task-1', 'expert',
                             status=statuses.SESSION_RUNNING, lease_owner='round:task-1',
                             lease_expires_at=2000.0, delivery_contract_version=3)
        consumer_sess = Session('sess-consumer', 'wo-consumer', 'task-1', 'expert',
                                status=statuses.SESSION_RUNNING, lease_owner='round:task-1',
                                lease_expires_at=2000.0, delivery_contract_version=3,
                                acceptance_items=({'id': 'c1', 'text': 'probe surface'},),
                                logical_delivery_id='sess-consumer', delivery_round=1)
        self.store.create_session(owner_sess)
        self.store.create_session(consumer_sess)
        record_claim_basis(self.store, self.ids, consumer, consumer, consumer_sess)

        self.store.append_event(self.ids.mint('evt'), {
            'kind': HELD,
            'task_id': 'task-1',
            'work_order_id': 'wo-owner',
            'session_id': 'sess-owner',
            'call_id': 'call-hold-1',
            'hold_id': 'hold-1',
            'node': {'node_id': 'node-1', 'host': '203.0.113.10', 'port': 22},
            'tool': 'plumb_lab_run',
            'arguments': {'command': 'systemctl restart app'},
            'affected_consumers': [],
            'route_ids': [],
            'simulation': True,
        })
        reply = record_refusal(
            self.store, self.evidence, self.ids, consumer, consumer_sess,
            'plumb_lab_observe', {'url': 'http://127.0.0.1:8080'}, 'call-refused-1',
            {
                'code': 'shared_environment_hold',
                'owner': 'host_coordinator',
                'reason': 'shared hold active',
                'retryable': True,
                'condition_refs': {'hold_id': 'hold-1'},
            },
        )
        refusal_id = reply['refusal_id']
        delivery = Delivery.from_dict({
            'work_order_id': 'wo-consumer',
            'status': 'partial',
            'findings': [],
            'goal_coverage': [{
                'criterion_id': 'probe surface',
                'verdict': 'unresolved',
                'evidence_ref': [refusal_id],
                'reason': 'blocked by active shared hold',
            }],
            'open_items': ['retry after hold releases'],
            'evidence_produced': [],
            'material_dependencies': [],
            'exit_gate_coverage': [],
            'artifacts': [],
            'artifact_refs': [],
            'external_input_requests': [],
            'runtime_prerequisite_gaps': [],
            'host_control_waits': [{
                'refusal_id': refusal_id,
                'criterion_ids': ['probe surface'],
                'exit_gate_item_ids': [],
            }],
        })
        outcome = wait_outcome(
            self.store, self.evidence, consumer, 'sess-consumer', delivery,
            GateOutcome(PARTIAL, 'incomplete original criterion'),
        )
        self.assertEqual(len(outcome.host_control_waits), 1)
        stored_sess = self.store.load_session('sess-consumer')
        self.store.save_session(Stored(
            stored_sess.record.with_status(statuses.SESSION_FINISHED).released(),
            stored_sess.revision,
        ))
        record_wait_request(self.store, self.ids, consumer, 'sess-consumer', 'del-wait-1', outcome)
        settle_wait_request(self.store, self.store.load_work_order('wo-consumer'), outcome)
        return refusal_id

    def test_host_wait_brief_exposed_when_only_host_control_waits_exist(self):
        # Initially no external_input_requests, runtime_prerequisite_gaps, or host_control_waits.
        initial_brief = input_brief(self.store, 'task-1')
        self.assertFalse(any(line.startswith('host_control_waits:') for line in initial_brief))

        self._put_waiting_on_shared_hold()

        brief = input_brief(self.store, 'task-1')
        self.assertTrue(any(line.startswith('host_control_waits:') for line in brief))
        self.assertTrue(any(line.startswith('host_control_policy:') for line in brief))
        waits_line = next(line for line in brief if line.startswith('host_control_waits: '))
        payload = json.loads(waits_line.removeprefix('host_control_waits: '))
        self.assertEqual(len(payload), 1)
        self.assertEqual(payload[0]['work_order_id'], 'wo-consumer')

    def test_reconcile_host_waits_advances_work_to_pending_via_advance_research_without_lead_turn(self):
        self._put_waiting_on_shared_hold()
        waiting = self.store.load_work_order('wo-consumer').record
        self.assertEqual((waiting.status, waiting.waiting_for), ('waiting', 'host_control'))

        # While hold-1 is still active, reconcile_host_waits must NOT release wo-consumer.
        self.assertEqual(reconcile_host_waits(self.store, self.ids, 'task-1'), ())
        self.assertEqual(self.store.load_work_order('wo-consumer').record.status, 'waiting')

        # Finish the hold owner session & work order, then call KernelLoop.advance_research.
        owner_sess = self.store.load_session('sess-owner')
        self.store.save_session(Stored(
            owner_sess.record.with_status(statuses.SESSION_FINISHED).released(),
            owner_sess.revision,
        ))
        owner_wo = self.store.load_work_order('wo-owner')
        self.store.save_work_order(Stored(
            owner_wo.record.with_status(statuses.COMPLETED), owner_wo.revision,
        ))

        loop = KernelLoop(
            store=self.store, executor=mock.Mock(), lease_manager=self.leases,
            evidence_store=self.evidence, clock=self.clock, ids=self.ids,
            mount=lambda **_kw: {'experts': []}, product_id='prod-1',
        )
        loop.advance_research('task-1')

        # Hold was released AND reconcile_host_waits automatically moved wo-consumer to pending!
        self.assertEqual(active_holds(self.store), [])
        self.assertEqual(pending_host_waits(self.store, 'task-1'), {})
        resumed = self.store.load_work_order('wo-consumer').record
        self.assertEqual(resumed.status, statuses.PENDING)
        self.assertEqual(resumed.waiting_for, '')
        self.assertEqual(resumed.wait_reason, '')
        resolved_events = self.store.list_events('task-1', kinds=(RESOLVED,))
        self.assertEqual(len(resolved_events), 1)
        self.assertEqual(resolved_events[0]['resolver'], 'host_coordinator_auto')

    def test_session_cancelled_throttle_and_interrupt_task_releases_unsubmitted_hold(self):
        owner = WorkOrder(
            'wo-hold-owner', 'task-1', 'deploy target', ('deploy',),
            'deployment_engineer', status=statuses.RUNNING, attempts=1,
            research_stage='lab:environment:deployment',
            effective_tags=(ENVIRONMENT_CHANGING, RUNTIME_DEPENDENT),
        )
        self.store.create_work_order(owner)
        sess = Session('sess-1', 'wo-hold-owner', 'task-1', 'expert',
                       status=statuses.SESSION_RUNNING, lease_owner='round:task-1',
                       lease_expires_at=2000.0, heartbeat_at=995.0, delivery_contract_version=3)
        self.store.create_session(sess)
        record_claim_basis(self.store, self.ids, owner, owner, sess)

        # Record a preexecution consumer_cleanup_pending hold + matching refusal (never invoked).
        self.store.append_event(self.ids.mint('evt'), {
            'kind': HELD,
            'task_id': 'task-1',
            'work_order_id': 'wo-hold-owner',
            'session_id': 'sess-1',
            'call_id': 'call-unsubmitted',
            'hold_id': 'hold-orphan',
            'node': {'node_id': 'node-1', 'host': '203.0.113.10', 'port': 22},
            'tool': 'plumb_lab_run',
            'arguments': {'command': 'systemctl restart app'},
            'affected_consumers': [],
            'route_ids': [],
            'simulation': True,
        })
        record_refusal(
            self.store, self.evidence, self.ids, owner, sess,
            'plumb_lab_run', {'command': 'systemctl restart app'}, 'call-unsubmitted',
            {
                'code': 'consumer_cleanup_pending',
                'owner': 'host_coordinator',
                'reason': 'waiting for consumer cleanup',
                'retryable': True,
                'condition_refs': {'hold_id': 'hold-orphan'},
            },
        )
        self.assertEqual(len(active_holds(self.store)), 1)

        loop = KernelLoop(
            store=self.store, executor=mock.Mock(), lease_manager=self.leases,
            evidence_store=self.evidence, clock=self.clock, ids=self.ids,
            mount=lambda **_kw: {'experts': []}, product_id='prod-1',
        )
        with mock.patch.object(self.store, 'load_session', wraps=self.store.load_session) as spy_load:
            self.assertFalse(loop._session_cancelled('task-1', 'sess-1'))
            first_count = spy_load.call_count
            self.assertGreater(first_count, 0)
            self.assertFalse(loop._session_cancelled('task-1', 'sess-1'))
            self.assertFalse(loop._session_cancelled('task-1', 'sess-1'))
            self.assertEqual(spy_load.call_count, first_count)
            # Advancing clock past 0.25s refreshes the check.
            self.clock.advance(1.0)
            self.assertFalse(loop._session_cancelled('task-1', 'sess-1'))
            self.assertEqual(spy_load.call_count, first_count * 2)

        # Finish session cleanly before coordinator interrupt settles task to PAUSED.
        stored_sess = self.store.load_session('sess-1')
        self.store.save_session(Stored(
            stored_sess.record.with_status(statuses.SESSION_FINISHED).released(),
            stored_sess.revision,
        ))
        loop.interrupt_task('task-1')
        self.assertEqual(self.store.load_task('task-1').record.status, statuses.PAUSED)
        # interrupt_task invalidated cancel cache immediately and released the unsubmitted hold!
        self.assertTrue(loop._session_cancelled('task-1', 'sess-1'))
        self.assertEqual(active_holds(self.store), [])
        released = self.store.list_events('task-1', kinds=(RELEASED,))
        self.assertEqual(len(released), 1)
        self.assertEqual(released[0]['hold_id'], 'hold-orphan')

    def test_planning_input_pending_host_wait_resolves_on_plan_without_explicit_reuse(self):
        from plumb.kernel.host_waits import resolve_plan_waits

        # Add an operator note so ('note', 0) is a pending planning input.
        self.store.append_decision('op-note-1', {
            'by': 'operator', 'task_id': 'task-1', 'disposition': 'note',
            'note': 'Check /api/v2 routes as well.',
        })
        work = WorkOrder(
            'wo-static', 'task-1', 'extract routes', ('extract routes',),
            'api_extractor', status=statuses.RUNNING, attempts=1,
            research_stage='lab:static',
        )
        self.store.create_work_order(work)
        work = self.store.load_work_order('wo-static').record
        sess = Session('sess-static', 'wo-static', 'task-1', 'expert',
                       status=statuses.SESSION_RUNNING, lease_owner='round:task-1',
                       lease_expires_at=2000.0, delivery_contract_version=3,
                       acceptance_items=({'id': 'c1', 'text': 'extract routes'},),
                       logical_delivery_id='sess-static', delivery_round=1)
        self.store.create_session(sess)
        record_claim_basis(self.store, self.ids, work, work, sess)

        reply = record_refusal(
            self.store, self.evidence, self.ids, work, sess,
            'plumb_lab_read', {'path': '/app/routes.py'}, 'call-plan-wait',
            {
                'code': 'planning_input_pending',
                'owner': 'host_coordinator',
                'reason': 'pending planning input',
                'retryable': True,
                'condition_refs': {'input_ids': [['note', 0]]},
            },
        )
        delivery = Delivery.from_dict({
            'work_order_id': 'wo-static',
            'status': 'partial',
            'findings': [],
            'goal_coverage': [{
                'criterion_id': 'extract routes',
                'verdict': 'unresolved',
                'evidence_ref': [reply['refusal_id']],
                'reason': 'waiting on planning input',
            }],
            'open_items': ['await planning input check'],
            'evidence_produced': [],
            'material_dependencies': [],
            'exit_gate_coverage': [],
            'artifacts': [],
            'artifact_refs': [],
            'external_input_requests': [],
            'runtime_prerequisite_gaps': [],
            'host_control_waits': [{
                'refusal_id': reply['refusal_id'],
                'criterion_ids': ['extract routes'],
                'exit_gate_item_ids': [],
            }],
        })
        outcome = wait_outcome(
            self.store, self.evidence, work, 'sess-static', delivery,
            GateOutcome(PARTIAL, 'incomplete original criterion'),
        )
        stored_sess = self.store.load_session('sess-static')
        self.store.save_session(Stored(
            stored_sess.record.with_status(statuses.SESSION_FINISHED).released(),
            stored_sess.revision,
        ))
        record_wait_request(self.store, self.ids, work, 'sess-static', 'del-plan-wait', outcome)
        settle_wait_request(self.store, self.store.load_work_order('wo-static'), outcome)
        self.assertEqual(self.store.load_work_order('wo-static').record.status, statuses.WAITING)

        # Before Lead observes ['note', 0], reconcile_host_waits keeps wo-static waiting.
        self.assertEqual(reconcile_host_waits(self.store, self.ids, 'task-1'), ())

        # Lead commits a plan that observed ['note', 0] with reused=() (omitting wo-static).
        self.store.append_event(self.ids.mint('evt'), {
            'kind': 'plan',
            'task_id': 'task-1',
            'lead_session_id': 'lead-1',
            'planning_inputs': [['note', 0]],
            'operator_note_count': 1,
            'reused_work_order_ids': [],
            'review_only': False,
            'simulation': True,
        })
        resolve_plan_waits(self.store, self.ids, 'task-1', 'lead-1', ())

        resumed = self.store.load_work_order('wo-static').record
        self.assertEqual(resumed.status, statuses.PENDING)
        self.assertEqual(resumed.waiting_for, '')
        self.assertEqual(pending_host_waits(self.store, 'task-1'), {})


class Sprint1ExecutorDeadlockAndRecoveryTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def _native_goal_request(self, tool_spy):
        capability = CapabilityRequest(
            transport='app-server',
            features=FeatureSet(
                required=('native_goal',),
                parameters=(('native_goal_objective', 'Audit authorized target'),),
            ),
        )
        return SessionRequest(
            task_id='task-goal',
            session_dir=str(self.root),
            taskpack_path=str(self.root / 'taskpack.json'),
            prompt='investigate',
            output_schema={'type': 'object', 'required': ['work_order_id', 'status']},
            scope='authorized',
            role='expert',
            tool_profile='structured',
            allowed_read_roots=(str(self.root),),
            capability_request=capability,
            call_tool=tool_spy,
        )

    def test_quiescing_pause_and_stop_rejects_tool_calls_without_deadlocking_goal_get(self):
        tool_spy = mock.Mock(return_value={'status': 'succeeded'})
        transport = _DeadlockCheckingTransport(interleaved_tool_during_goal_get=True)
        policy = AppServerPolicy(initialize_timeout_s=1.0, rpc_timeout_s=0.5, max_starting=2)
        runtime = NativeGoalRuntime(transport, self._native_goal_request(tool_spy), 'gpt-test', policy)
        runtime.state.thread_id = 'thread-1'
        runtime.goal_control.created = True
        # Seed a deferred item/tool/call in pending_tools before pause_and_stop begins.
        runtime.pending_tools.append({
            'id': 'tool-prequeued',
            'method': 'item/tool/call',
            'params': {'threadId': 'thread-1', 'turnId': 'turn-1', 'callId': 'c-1',
                       'tool': 'plumb_lab_read', 'arguments': {}},
        })

        runtime.goal_control.pause_and_stop()

        # Both the pre-queued and the interleaved item/tool/call received immediate rejection
        # responses, unblocking thread/goal/get without invoking the underlying host tool!
        self.assertEqual(transport.answered_tool_ids, {'tool-prequeued', 'tool-interleaved'})
        self.assertEqual(runtime.pending_tools, [])
        tool_spy.assert_not_called()
        self.assertEqual(runtime.state.goal['status'], 'paused')
        self.assertTrue(all(watched is True for _, _, watched in transport.sent_calls))

    def test_call_stays_compatible_with_legacy_two_arg_fake_transport(self):
        request = SessionRequest(
            task_id='task-legacy',
            session_dir=str(self.root),
            taskpack_path=str(self.root / 'taskpack.json'),
            prompt='run',
            scope='authorized',
            allowed_read_roots=(str(self.root),),
            tool_profile='structured',
        )
        legacy = _LegacyTwoArgTransport()
        runtime = _Runtime(legacy, request, 'gpt-test', enable_native_subagents=False)
        result = runtime._call('thread/start', {'cwd': str(self.root)})
        self.assertEqual(result, {'ok': True})
        self.assertEqual(legacy.calls, [('thread/start', {'cwd': str(self.root)})])

    def test_native_goal_close_skips_secondary_rpc_wait_when_prior_failure_is_protocol_timeout(self):
        tool_spy = mock.Mock()
        transport = _DeadlockCheckingTransport(interleaved_tool_during_goal_get=False)
        policy = AppServerPolicy(initialize_timeout_s=1.0, rpc_timeout_s=30.0, max_starting=2)
        runtime = NativeGoalRuntime(transport, self._native_goal_request(tool_spy), 'gpt-test', policy)
        runtime.state.thread_id = 'thread-1'
        runtime.goal_control.created = True
        runtime.phase = 'thread/goal/get'
        runtime.goal_control.pause_and_stop = mock.Mock(
            side_effect=AssertionError('_close must not call pause_and_stop after ProtocolTimeout'),
        )

        prior = ProtocolTimeout('thread/goal/get', 30.0)
        failure = runtime._shutdown(prior, stopped=None)

        runtime.goal_control.pause_and_stop.assert_not_called()
        self.assertEqual(transport.closed, 1)
        self.assertIs(failure, prior)
        goal_receipts = [item for item in transport.published if item.get('phase') == 'native-goal']
        self.assertEqual(len(goal_receipts), 1)
        self.assertEqual(goal_receipts[0]['action'], 'cleared')
        self.assertTrue(goal_receipts[0]['cleanup_confirmed'])

        with self.assertRaises(CodexError) as ctx:
            runtime._raise_failure(failure)
        self.assertTrue(ctx.exception.cleanup_confirmed)
        self.assertEqual(ctx.exception.diagnostics['error_kind'], 'protocol_timeout')
        self.assertEqual(ctx.exception.diagnostics['phase'], 'thread/goal/get')

    def test_post_turn_protocol_timeout_retries_bounded_retires_thread_and_projects_to_lead(self):
        store = KernelStore(Repository(self.root / 'store.db'))
        ids = IdSequencer()
        store.create_task(Task(
            'task-1', 'prod-1', 'audit routes', 'authorized', 'simulation_only',
            status=statuses.RUNNING, goal_criteria=('verify route bypass',),
        ))
        store.create_work_order(WorkOrder(
            'wo-1', 'task-1', 'audit route bypass', ('deliver bundle',),
            'vuln_route_bypass', status=statuses.RUNNING, attempts=1,
            operation='research',
        ))

        def fail_once(sess_id: str, thread_id: str, now: float, *, cleanup_confirmed=True):
            sess = Session(sess_id, 'wo-1', 'task-1', 'expert', status=statuses.SESSION_RUNNING)
            store.create_session(sess)
            agent = prepare_agent(store, ids, sess_id, 'vuln_route_bypass')
            bind_runtime(store, sess_id, {'thread_id': thread_id, 'turn_id': f'turn-{sess_id}'})
            # Also simulate a stale paused native_goal entry to ensure poisoned goal state is cleared.
            loaded_agent, rev = store._repo.load(AGENTS, agent['agent_id'])
            store._repo.save(AGENTS, agent['agent_id'], {
                **loaded_agent,
                'native_goals': {'wo-1': {'action': 'paused', 'thread_id': thread_id, 'cleanup_confirmed': True}},
            }, rev)
            error = ExecutorError(
                'Codex app-server failed during thread/goal/get: did not acknowledge within 30s',
                cleanup_confirmed=cleanup_confirmed,
                diagnostics={
                    'phase': 'thread/goal/get',
                    'error_kind': 'protocol_timeout',
                    'turn_start_attempted': True,
                },
            )
            loaded_sess = store.load_session(sess_id)
            failure = record_failure(store, loaded_sess.record, error, now)
            settle_failed_session(store, loaded_sess, error, failure)
            return failure, agent['agent_id']

        # Retry #1 (protocol_failures == 1 <= MAX_POST_TURN_PROTOCOL_RETRIES): auto-queued as PENDING!
        f1, agent_id = fail_once('sess-1', 'poisoned-thread-1', 100.0)
        self.assertEqual(MAX_POST_TURN_PROTOCOL_RETRIES, 2)
        self.assertTrue(f1['retryable_protocol_timeout'])
        self.assertEqual(f1['protocol_failures'], 1)
        self.assertEqual(f1['retry_at'], 102.0)
        wo = store.load_work_order('wo-1').record
        self.assertEqual((wo.status, wo.waiting_for), (statuses.PENDING, 'startup_retry'))
        agent_row = store._repo.load(AGENTS, agent_id)[0]
        self.assertIsNone(agent_row['thread_id'])
        self.assertEqual(agent_row['prior_threads'][-1]['thread_id'], 'poisoned-thread-1')
        self.assertEqual(agent_row['native_goals']['wo-1']['action'], 'cleared')

        # Lead view during scheduled retry tells Lead NOT to replace or duplicate.
        scheduled_view = json.loads(work_state_line(store, 'task-1').removeprefix('current_work: '))
        self.assertEqual(scheduled_view[0]['lead_action'],
                         'await_automatic_retry_do_not_replace_or_duplicate')

        # Retry #2 (protocol_failures == 2 <= MAX_POST_TURN_PROTOCOL_RETRIES): still auto-queued!
        stored_wo = store.load_work_order('wo-1')
        store.save_work_order(Stored(stored_wo.record.with_status(statuses.RUNNING).with_attempt(),
                                     stored_wo.revision))
        f2, _ = fail_once('sess-2', 'poisoned-thread-2', 110.0)
        self.assertEqual(f2['protocol_failures'], 2)
        self.assertEqual(f2['retry_at'], 114.0)
        self.assertEqual(store.load_work_order('wo-1').record.status, statuses.PENDING)

        # Attempt #3 (protocol_failures == 3 > MAX_POST_TURN_PROTOCOL_RETRIES): exhausted -> BLOCKED!
        stored_wo = store.load_work_order('wo-1')
        store.save_work_order(Stored(stored_wo.record.with_status(statuses.RUNNING).with_attempt(),
                                     stored_wo.revision))
        f3, _ = fail_once('sess-3', 'poisoned-thread-3', 120.0)
        self.assertEqual(f3['protocol_failures'], 3)
        self.assertIsNone(f3['retry_at'])
        blocked_wo = store.load_work_order('wo-1').record
        self.assertEqual(blocked_wo.status, statuses.BLOCKED)
        failures = execution_failures(store, 'task-1', now=125.0)
        self.assertEqual(failures[-1]['retry_state'], 'exhausted')

        # Lead context exposes structured fault + allows ONE frozen-contract replacement!
        blocked_view = json.loads(work_state_line(store, 'task-1').removeprefix('current_work: '))
        self.assertTrue(blocked_view[0]['unresolved_execution_fault'])
        self.assertEqual(blocked_view[0]['lead_action'], 'replace_with_frozen_contract_once')
        self.assertEqual(blocked_view[0]['execution_fault']['retry_state'], 'exhausted')

        proposal = inherit_replacement(store, 'task-1', ProposedWorkOrder(
            '', '', 1, replacement_of='wo-1',
            replacement_reason='Retry on clean session after exhausted app-server protocol timeouts.',
        ))
        self.assertEqual(replacement_problem(store, 'task-1', proposal), '')

        # Materialize the single successor; a second replacement for wo-1 is strictly rejected!
        store.create_work_order(WorkOrder(
            'wo-2', 'task-1', proposal.goal, proposal.acceptance, proposal.profile_id,
            status=statuses.PENDING, operation=proposal.operation, replacement_of='wo-1',
            replacement_reason=proposal.replacement_reason,
        ))
        self.assertIn('already has an explicit replacement',
                      replacement_problem(store, 'task-1', proposal))

    def test_unclean_or_non_protocol_fault_does_not_auto_retry_and_blocks_replacement_when_unclean(self):
        store = KernelStore(Repository(self.root / 'store-unclean.db'))
        store.create_task(Task(
            'task-2', 'prod-1', 'audit routes', 'authorized', 'simulation_only',
            status=statuses.RUNNING,
        ))
        store.create_work_order(WorkOrder(
            'wo-generic', 'task-2', 'audit sqli', ('deliver sqli bundle',),
            'vuln_sqli', status=statuses.RUNNING, attempts=1, operation='research',
        ))
        sess = Session('sess-generic', 'wo-generic', 'task-2', 'expert',
                       status=statuses.SESSION_RUNNING)
        store.create_session(sess)
        generic_err = ExecutorError(
            'Codex app-server exited 1',
            cleanup_confirmed=True,
            diagnostics={'phase': 'turn/stream', 'error_kind': 'executor_error',
                         'turn_start_attempted': True},
        )
        failure = record_failure(store, sess, generic_err, 50.0)
        settle_failed_session(store, store.load_session('sess-generic'), generic_err, failure)
        self.assertFalse(failure['retryable_protocol_timeout'])
        self.assertIsNone(failure['retry_at'])
        self.assertEqual(store.load_work_order('wo-generic').record.status, statuses.BLOCKED)

        # Now add an uncleaned lab operation on sess-generic: cleanup_problem must block replacement
        # and lead_context must instruct Lead to await operator continuation!
        store._repo.save('lab_operations', 'lab-unclean-1', {
            'task_id': 'task-2',
            'work_order_id': 'wo-generic',
            'session_id': 'sess-generic',
            'status': 'running',
            'cleanup_confirmed': False,
        }, 0)
        self.assertIn('not cleaned',
                      replacement_failure_problem(store, store.load_work_order('wo-generic').record))
        view = json.loads(work_state_line(store, 'task-2').removeprefix('current_work: '))
        self.assertTrue(view[0]['unresolved_execution_fault'])
        self.assertEqual(view[0]['lead_action'],
                         'await_operator_continue_do_not_replace_or_reuse')
        self.assertEqual(retry_state(store, 'task-2', store.load_work_order('wo-generic').record)['retry_at'],
                         None)


if __name__ == '__main__':
    unittest.main()
