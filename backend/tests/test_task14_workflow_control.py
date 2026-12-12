"""Control mistakes stay local; unchanged research and owned children survive them."""

from copy import deepcopy
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from plumb.contracts.delivery import Delivery
from plumb.contracts.executor import SessionResult, UsageRecord
from plumb.executor.base import ExecutorError
from plumb.executor.host_calls import _call_tool
from plumb.executor.subagent_bridge import SubagentBridge, subagent_tool_specs
from plumb.kernel.author_patch import compose_author_patch
from plumb.kernel.delivery_submission import prepare_submission, settle_format_work, submission_outcome
from plumb.kernel.format_recovery import archive_final, claim_format_session
from plumb.kernel.gates import GateOutcome, PARTIAL
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.runtime_prerequisites import gap_request_outcome
from plumb.kernel.store import KernelStore
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository


class ChildHandleCorrectionTest(unittest.TestCase):
    def test_unknown_handle_is_tool_error_and_corrected_owned_handle_works(self):
        runner = SimpleNamespace(spawn=Mock(return_value={'child_id': 'owned-child'}),
                                 wait=Mock(return_value={'status': 'completed'}), stop=Mock())
        bridge = SubagentBridge(parent_task_id='task', parent_session_id='parent',
            parent_agent_id='agent', scope='authorized', read_roots=('/fixture',),
            receipt={'features': ['subagents']}, runner=runner)
        bridge.spawn(expert_id='fixture', prompt='Read the assigned fixture')
        request = SimpleNamespace(
            call_tool=lambda name, args, call: bridge.call(name, args, call_id=call),
            dynamic_tools=subagent_tool_specs())
        bad = {'tool': 'plumb_subagent_wait', 'arguments': {'child_id': 'other-child'}, 'callId': 'bad'}
        output, success = _call_tool(request, bad)
        self.assertFalse(success)
        self.assertEqual(output['code'], 'invalid_tool_arguments')
        self.assertEqual(output['validation']['expected'], ['owned-child'])
        runner.wait.assert_not_called()
        self.assertEqual(_call_tool(request, bad)[0], output)
        good = {**bad, 'arguments': {'child_id': 'owned-child'}, 'callId': 'good'}
        output, success = _call_tool(request, good)
        self.assertTrue(success)
        self.assertEqual(output['status'], 'completed')
        runner.wait.assert_called_once_with('owned-child')

    def test_real_runner_failure_still_propagates(self):
        runner = SimpleNamespace(spawn=Mock(return_value={'child_id': 'owned-child'}),
                                 wait=Mock(side_effect=ExecutorError('transport lost')))
        bridge = SubagentBridge(parent_task_id='task', parent_session_id='parent',
            parent_agent_id='agent', scope='authorized', read_roots=('/fixture',),
            receipt={'features': ['subagents']}, runner=runner)
        bridge.spawn(expert_id='fixture', prompt='Read the assigned fixture')
        with self.assertRaisesRegex(ExecutorError, 'transport lost'):
            bridge.call('plumb_subagent_wait', {'child_id': 'owned-child'}, call_id='wait')


class WaitProtocolCorrectionTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        repo = Repository(root / 'store.db')
        self.addCleanup(repo.close)
        self.store = KernelStore(repo)
        self.evidence = EvidenceStore(root / 'evidence')
        self.store.create_task(Task('task', 'fixture', 'Observe the authorized fixture', '/fixture',
                                    'simulation_only', status='running'))
        self.work = WorkOrder('work', 'task', 'Observe', ('Observe the required condition',),
            'dynamic_prober', attempts=1, status='running', expert_exit_gate={
                'id': 'gate-fixture', 'items': [{'id': 'g1', 'assert': 'Return the observations'}]})
        self.store.create_work_order(self.work)
        self.session = Session('author', 'work', 'task', 'expert', delivery_contract_version=3,
            logical_delivery_id='author', delivery_round=1,
            acceptance_items=({'id': 'c1', 'text': self.work.acceptance[0]},))
        self.store.create_session(self.session)
        self.evidence.put('task', 'obs', b'The prerequisite is unavailable', kind='observation')

    def _output(self):
        return {
            'work_order_id': 'work', 'status': 'blocked', 'findings': [], 'evidence_produced': [],
            'artifacts': [], 'artifact_refs': [], 'open_items': ['The original condition is unresolved'],
            'goal_coverage': [{'criterion_id': 'c1', 'verdict': 'unresolved',
                               'evidence_ref': ['obs'], 'reason': 'The prerequisite is unavailable'}],
            'exit_gate_coverage': [{'gate_id': 'gate-fixture', 'item_id': 'g1', 'verdict': 'met',
                'reason': 'The observations were returned', 'evidence_refs': ['obs'], 'artifact_paths': []}],
            'material_dependencies': [], 'external_input_requests': [], 'host_control_waits': [],
            'runtime_prerequisite_gaps': [{'gap_id': 'runtime', 'condition_kind': 'missing_listener',
                'target_instance_ref': 'fixture', 'observed_state': 'Listener unavailable',
                'criterion_ids': ['c1'], 'exit_gate_item_ids': ['g1'], 'evidence_refs': ['obs'],
                'suggested_owner_expert_id': 'deployment_engineer',
                'minimum_unlock_condition': 'Restore the authorized fixture listener'}],
        }

    def _submit(self, output, session=None):
        session = session or self.session
        result = SessionResult('task', output, UsageRecord())
        archive_final(self.evidence, session, result)
        result, diagnostics, problem = prepare_submission(
            self.evidence, self.work, session, result, store=self.store)
        outcome = submission_outcome(self.store, self.evidence, self.work, session, result,
            diagnostics, problem, (), None, lambda: self.fail('Research judge must not run'), raw_output=output)
        return outcome

    def test_met_exit_reference_uses_same_logical_correction_and_preserves_unmet_goal(self):
        original = self._output()
        outcome = self._submit(original)
        self.assertEqual(outcome.format_state, 'pending')
        state = self.store._repo.load('delivery_formats', 'author')[0]
        path = '$.runtime_prerequisite_gaps[0].exit_gate_item_ids'
        self.assertEqual(state['request_choices'], {path: []})
        fields = claim_format_session(self.store, self.work, 'repair', evidence=self.evidence)
        repair = Session('repair', 'work', 'task', 'expert', **fields)
        self.store.create_session(repair)
        patched = compose_author_patch(self.store, self.evidence, repair,
            SessionResult('task', {'corrections': {path: []}}, UsageRecord()))
        prepared, diagnostics, problem = prepare_submission(
            self.evidence, self.work, repair, patched, store=self.store)
        self.assertEqual(diagnostics, ())
        self.assertIsNone(problem)
        self.assertEqual(patched.output['goal_coverage'], original['goal_coverage'])
        self.assertEqual(self.store.load_work_order('work').record.attempts, 1)
        self.assertEqual(repair.logical_delivery_id, self.session.logical_delivery_id)
        waiting = gap_request_outcome(Delivery.from_dict(prepared.output), self.work,
            self.evidence, 'task', GateOutcome(PARTIAL, 'Original goal unresolved'))
        self.assertEqual(waiting.disposition, PARTIAL)
        self.assertEqual(len(waiting.runtime_prerequisite_gaps), 1)

    def test_mixed_waits_block_before_research_retry_without_removing_either_obligation(self):
        original = self._output()
        original['material_dependencies'] = [{'work_order_id': 'upstream', 'artifact_paths': [],
            'criterion_ids': ['c1'], 'evidence_refs': ['obs'], 'reason': 'An upstream file is also needed'}]
        unchanged = deepcopy(original)
        outcome = self._submit(original)
        self.assertEqual(outcome.format_state, 'content_rejected')
        self.assertTrue(outcome.protocol_rejected)
        settle_format_work(self.store, self.store.load_work_order('work'), outcome)
        work = self.store.load_work_order('work').record
        self.assertEqual((work.status, work.attempts), ('blocked', 1))
        self.assertEqual(original, unchanged)
        self.assertEqual({row['path'] for row in outcome.checks},
                         {'$.material_dependencies', '$.runtime_prerequisite_gaps'})
        self.assertIn('Lead must resolve', outcome.reason)

    def test_runtime_feedback_never_offers_host_met_exit_as_an_eligible_wait(self):
        output = self._output()
        output['exit_gate_coverage'][0]['verdict'] = 'unmet'
        output['goal_coverage'][0]['criterion_id'] = self.work.acceptance[0]
        output['runtime_prerequisite_gaps'][0]['criterion_ids'] = list(self.work.acceptance)
        outcome = gap_request_outcome(Delivery.from_dict(output), self.work, self.evidence, 'task',
            GateOutcome(PARTIAL, 'Original goal unresolved', checks=({'item_id': 'g1', 'verdict': 'met'},)))
        self.assertEqual(outcome.disposition, 'blocked')
        self.assertIn("Invalid exit IDs: ['g1']; eligible exit IDs: []", outcome.reason)
