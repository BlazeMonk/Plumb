"""Goal protocol assembly and settlement at the real host seams; no model or target."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from plumb.contracts.budget import Budget
from plumb.contracts.delivery import CoverageItem, Delivery
from plumb.kernel import IdSequencer, KernelStore, statuses
from plumb.kernel.capability_requests import candidate_requests
from plumb.kernel.delivery_identity import schema_for_session, session_contract
from plumb.kernel.dispatcher import CodeFallbackDispatcher
from plumb.kernel.expert_policy import bind_exit_gate, expert_policy
from plumb.kernel.gates import gate_delivery
from plumb.kernel.goal_review import is_goal_review
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.session_requests import build_request
from plumb.kernel.session_workspace import prepare_session_workspace
from plumb.kernel.store import Stored
from plumb.kernel.taskpack_builder import build_taskpack, work_profile_entry
from plumb.kernel.work_replacement import replacement_problem
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.persistence.session_runtime import SessionRuntime
from plumb.service.tool_runtime import HostTools
from plumb.workflow.conductor.goal import goal_summary, request_verification, settle_verification


class HostGoalAssessmentTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.store = KernelStore(Repository(root / 'test.sqlite3'))
        self.evidence = EvidenceStore(root / 'evidence')
        self.ids = IdSequencer()
        self.store.create_task(Task('task', 'product', 'Original goal', 'local fixture',
            'simulation_only', status='running', goal_criteria=('Original criterion',)))
        self.add_source('author', 'ev-original')
        self.store.append_event(self.ids.mint('evt'), {'kind': 'plan', 'task_id': 'task'})
        self.assertTrue(request_verification(self.store, self.ids, 'task', {'experts': []}))
        self.work = next(row.record for row in self.store.list_work_orders('task')
                         if is_goal_review(row.record))

    def add_source(self, work_id, ref):
        self.evidence.put('task', ref, b'Existing original observation', kind='observation')
        self.store.create_work_order(WorkOrder(work_id, 'task', 'Read original', ('Read',), 'reader',
            status='completed', attempts=1, inputs=(ref,)))
        delivery_id = self.ids.mint('del')
        self.store.append_delivery(delivery_id, {'delivery_id': delivery_id,
            'work_order_id': work_id, 'session_id': 'source-' + work_id, 'attempt': 1,
            'disposition': 'accepted', 'output': {'goal_coverage': [
                {'criterion_id': 'Read', 'verdict': 'met', 'evidence_ref': [ref]}]}, 'artifacts': []})

    def session(self):
        session = Session('review-session', self.work.work_order_id, 'task', 'expert',
                          status=statuses.SESSION_FINISHED, **session_contract(self.work))
        self.store.create_session(session)
        return session

    def settle_output(self, verdict, *, clean=True):
        session = self.session()
        runtime = SessionRuntime(self.evidence, 'task', session.session_id)
        runtime.append({'phase': 'registered', 'protocol': 'fixture/v1'})
        if clean:
            runtime.append({'phase': 'result', 'cleanup_confirmed': True})
        delivery = Delivery(self.work.work_order_id, 'complete', goal_coverage=(
            CoverageItem('Original criterion', verdict, ('ev-original',), 'Evidence or precise gap'),))
        outcome = gate_delivery(delivery, self.work.acceptance, self.evidence, 'task', None,
            expected_work_order_id=self.work.work_order_id, work_order=self.work, store=self.store)
        self.assertTrue(outcome.audit_complete)
        stored = self.store.load_work_order(self.work.work_order_id)
        self.store.save_work_order(Stored(replace(stored.record, status='completed', attempts=1), stored.revision))
        delivery_id = self.ids.mint('del')
        self.store.append_delivery(delivery_id, {'delivery_id': delivery_id,
            'work_order_id': self.work.work_order_id, 'session_id': session.session_id, 'attempt': 1,
            'disposition': outcome.disposition, 'audit_complete': outcome.audit_complete,
            'reason': outcome.reason, 'checks': [], 'output': {'goal_coverage': [
                {'criterion_id': 'Original criterion', 'verdict': verdict,
                 'evidence_ref': ['ev-original'], 'reason': 'Evidence or precise gap'}]}})

    def test_host_contract_reaches_actual_tools_without_expert_files(self):
        report = {'experts': []}
        selected = CodeFallbackDispatcher(report).select_expert(self.work)
        self.assertEqual(selected, 'conductor')
        entry = work_profile_entry(report, self.work)
        bound = bind_exit_gate(self.work, expert_policy(entry), store=self.store)
        self.assertFalse(bound.expert_exit_gate)
        session = self.session()
        directory = prepare_session_workspace(entry, root=self.store.sessions_root,
            product_id='product', task_id='task', session_id='workspace')
        pack = build_taskpack(report, work_order=bound, budget=Budget.unbounded(),
                             store=self.store, session=session, expert_entry=entry)
        schema = schema_for_session(bound, session, store=self.store)
        host = object.__new__(HostTools)
        host.store, host.config = self.store, None
        kernel = SimpleNamespace(_store=self.store, _evidence=self.evidence, _ids=self.ids,
            _clock=SimpleNamespace(now=lambda: 0), _host_tools=host, _attach_tools=host.attach,
            _product_id='product', _work_role=lambda work: 'expert',
            _executor=SimpleNamespace(preflight=lambda request: None, supports_host_tools=True))
        # HostTools resolves the actual persisted Session from this path.
        directory = directory.rename(directory.with_name(session.session_id))
        request = build_request(kernel, 'task', session.session_id, directory, pack.write(directory),
                                prompt='Read assigned originals', output_schema=schema)
        candidate = next(candidate_requests(kernel, self.store, bound))[1]
        self.assertEqual([tool['name'] for tool in request.dynamic_tools], ['plumb_session_read'])
        self.assertEqual(request.dynamic_tools, candidate.dynamic_tools)
        self.assertFalse(request.network_access)
        self.assertEqual(request.allowed_read_roots, (str(directory),))
        self.assertEqual(schema['properties']['artifacts']['maxItems'], 0)
        self.assertEqual(schema['properties']['exit_gate_coverage']['maxItems'], 0)
        self.assertNotIn('trigger_report.md', (directory / 'AGENTS.md').read_text())

    def test_negative_assessment_records_while_peer_runs_and_does_not_retry(self):
        self.settle_output('unresolved')
        self.store.create_work_order(WorkOrder('peer', 'task', 'Other work', ('Other',), 'reader', status='running'))
        self.assertFalse(settle_verification(self.store, self.ids, 'task', evidence=self.evidence))
        result = self.store.list_events('task', kinds=('goal_verification_result',))[0]
        self.assertEqual(result['assessment_status'], 'valid')
        self.assertFalse(result['accepted'])
        self.assertEqual(self.store.load_task('task').record.status, 'running')
        peer = self.store.load_work_order('peer')
        self.store.save_work_order(Stored(peer.record.with_status('completed'), peer.revision))
        self.assertFalse(request_verification(self.store, self.ids, 'task', {'experts': []}, evidence=self.evidence))
        self.assertEqual(len(self.store.list_events('task', kinds=('goal_verification_requested',))), 1)

    def test_late_evidence_and_unknown_cleanup_never_upgrade_old_met(self):
        self.settle_output('met', clean=False)
        self.assertFalse(settle_verification(self.store, self.ids, 'task', evidence=self.evidence))
        self.assertEqual(goal_summary(self.store, 'task')['assessment_status'], 'valid')
        self.add_source('late-source', 'ev-late')
        summary = goal_summary(self.store, 'task')
        self.assertFalse(summary['assessment_current'])
        self.assertEqual(summary['author_coverage'][0]['verdict'], 'met')
        self.assertEqual(summary['coverage'][0]['verdict'], 'unresolved')
        self.assertFalse(settle_verification(self.store, self.ids, 'task', evidence=self.evidence))
        self.assertEqual(len(self.store.list_events('task', kinds=('goal_verification_result',))), 1)

    def test_clean_met_assessment_completes_only_while_task_is_running(self):
        self.settle_output('met')
        for status, expected in (('paused', False), ('running', True)):
            with self.subTest(status=status):
                task = self.store.load_task('task')
                self.store.save_task(Stored(task.record.with_status(status), task.revision))
                self.assertEqual(settle_verification(
                    self.store, self.ids, 'task', evidence=self.evidence), expected)
                self.assertEqual(self.store.load_task('task').record.status,
                                 'completed' if expected else status)
                self.assertEqual(goal_summary(self.store, 'task')['verified'], expected)
        self.assertEqual(len(self.store.list_events('task', kinds=('goal_verification_result',))), 1)

    def test_only_registered_host_successor_preserves_goal_responsibility(self):
        session = self.session()
        runtime = SessionRuntime(self.evidence, 'task', session.session_id)
        runtime.append({'phase': 'registered', 'protocol': 'fixture/v1'})
        runtime.append({'phase': 'result', 'cleanup_confirmed': True})
        stored = self.store.load_work_order(self.work.work_order_id)
        self.store.save_work_order(Stored(replace(stored.record, status='blocked', attempts=3), stored.revision))
        delivery_id = self.ids.mint('del')
        self.store.append_delivery(delivery_id, {'delivery_id': delivery_id,
            'work_order_id': self.work.work_order_id, 'session_id': session.session_id,
            'attempt': 3, 'disposition': 'blocked', 'reason': 'Malformed assessment', 'output': None})
        proposal = SimpleNamespace(replacement_of=self.work.work_order_id, work_order_id='')
        self.assertIn('registered host responsibility', replacement_problem(self.store, 'task', proposal))
        self.assertTrue(request_verification(self.store, self.ids, 'task', {'experts': []}, evidence=self.evidence))
        requests = self.store.list_events('task', kinds=('goal_verification_requested',))
        self.assertEqual(requests[-1]['responsibility_id'], requests[0]['responsibility_id'])
        self.assertEqual(requests[-1]['inputs'], requests[0]['inputs'])
        self.assertEqual(requests[-1]['predecessor_work_order_id'], self.work.work_order_id)
        self.assertEqual(requests[-1]['recovery'], 1)
