"""Frozen reporting uses real claim and exit-review boundaries without reopening research."""

from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from plumb.contracts.delivery import Delivery
from plumb.contracts.io_registry import PortType
from plumb.kernel.agents import finish_agent
from plumb.kernel.clock import ManualClock
from plumb.kernel.dispatcher import CodeFallbackDispatcher
from plumb.kernel.exit_review import commit_exit_gate
from plumb.kernel.gates import gate_delivery
from plumb.kernel.ids import IdSequencer
from plumb.kernel.lease import LeaseManager
from plumb.kernel.ledger import BudgetLedger
from plumb.kernel.lab_admission import needs_node
from plumb.kernel.limited_report import (
    current, ensure_request, limited_report_eligible, reviewed_delivery, settlement,
)
from plumb.kernel.loop import KernelLoop, RoundResult
from plumb.kernel.port_bus import publish_packet, resolve_inputs_for_expert
from plumb.kernel.port_publication import publish_delivery_ports_and_ledger
from plumb.kernel.port_mounter import mount_port_inputs
from plumb.kernel.records import Task, WorkOrder
from plumb.kernel.research_contract import bind
from plumb.kernel.session_requests import build_request
from plumb.kernel.store import KernelStore, Stored
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.workflow.conductor.impact import dispatch_guard
from plumb.workflow.conductor.goal import raw_inputs, request_verification
from plumb.workflow.conductor.convergence import is_converged
from plumb.workflow.conductor.limited_report import drive
from plumb.workflow.conductor.loop import ConductorLoop
from plumb.workflow.conductor.plan_correction import (
    correction_pending, current_correction, record_plan_problem,
)
from plumb.workflow.conductor.plan_results import work_results


class LimitedReportWorkflowTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.store = KernelStore(Repository(self.root / 'store.db'))
        self.addCleanup(self.store._repo.close)
        self.evidence = EvidenceStore(self.root / 'evidence')
        self.ids, self.clock = IdSequencer(), ManualClock(100)
        task = Task('task', 'product', 'Original research goal', 'fixture authorization',
                    'simulation_only', status='running', goal_criteria=('Original runtime acceptance',))
        self.store.create_task(task)
        self.store.save_budget('task', BudgetLedger().as_dict(), 0)
        bind(self.store, task, 100)
        self.store.append_decision('approved', {'task_id': 'task', 'by': 'operator',
                                               'disposition': 'approved'})
        self.store._repo.save('task_capabilities', 'task',
                              {'task_id': 'task', 'network_access': True, 'services': []}, 0)
        self.store.create_work_order(WorkOrder('source', 'task', 'Pending runtime research',
            task.goal_criteria, 'dynamic_prober', status='waiting', waiting_for='external_input',
            wait_reason='The original target instance is unavailable.'))
        self.report = self._profiles()
        lease = LeaseManager(self.store, self.clock)
        self.kernel = KernelLoop(store=self.store, executor=None, lease_manager=lease,
            evidence_store=self.evidence, clock=self.clock, ids=self.ids,
            mount=lambda **_: self.report, product_id='product')
        self.addCleanup(self.kernel._parallel.shutdown)
        submitted = patch.object(self.kernel._parallel, 'submit')
        submitted.start()
        self.addCleanup(submitted.stop)
        self.conductor = SimpleNamespace(_store=self.store, _kernel=self.kernel,
                                         _ids=self.ids, dispatch_batch=self._dispatch)

    def _profiles(self):
        entries = []
        for expert in ('report_writer', 'report_compliance', 'review_attack_validator', 'fixture_static'):
            directory = self.root / expert
            directory.mkdir()
            (directory / 'AGENTS.md').write_text('# Fixture expert\n')
            entries.append({'expert_id': expert, 'path': str(directory)})
        return {'experts': entries}

    def _request(self):
        with self.store.transaction() as store:
            return ensure_request(store, self.ids, self.evidence, 'task', 'Planning is exhausted.')

    def _dispatch(self, task_id):
        claimed = []
        for row in self.store.list_pending_work_orders(task_id):
            if self.kernel._dispatch(row, self.report, CodeFallbackDispatcher(self.report), task_id,
                                     admission_guard=dispatch_guard):
                claimed.append(row.record.work_order_id)
        return RoundResult(dispatched=tuple(claimed))

    def _finish_session(self, session_id):
        stored = self.store.load_session(session_id)
        self.store.save_session(Stored(stored.record.with_status('finished').released(), stored.revision))
        finish_agent(self.store, session_id)

    def _session(self, work_id):
        return next(row.record for row in self.store.list_inflight_sessions()
                    if row.record.work_order_id == work_id)

    def _coverage(self, work, reference):
        return [{'criterion_id': criterion, 'verdict': 'met', 'reason': 'Assigned evidence checked.',
                 'evidence_ref': [reference]} for criterion in work.acceptance]

    def test_registered_empty_ports_claim_and_request_remain_local(self):
        before = work_results(self.store, 'task')
        request = self._request()
        work_id = request['work_order_id']
        work = self.store.load_work_order(work_id).record
        slots, missing = resolve_inputs_for_expert(self.store, 'task', 'report_writer',
            work.port_bindings, work_order_id=work_id)
        self.assertEqual((slots, missing), ({}, []))
        self.assertTrue(resolve_inputs_for_expert(self.store, 'task', 'report_writer',
            work.port_bindings, work_order_id='ordinary-report')[1])
        self.assertTrue(drive(self.conductor, 'task'))
        session = self._session(work_id)
        self.assertTrue(limited_report_eligible(self.store, 'task', work_order_id=work_id))
        self.assertFalse(needs_node(self.store, self.store.load_work_order(work_id).record))
        directory = self.root / session.session_id
        directory.mkdir()
        mount_port_inputs(self.store, self.evidence, 'task', 'report_writer', directory,
                          port_bindings=work.port_bindings)
        executor_request = build_request(self.kernel, 'task', session.session_id, directory,
                                         directory / 'taskpack.json', prompt='Report frozen facts.', output_schema={})
        self.assertFalse(executor_request.network_access)
        self.assertFalse(executor_request.documentation_search)
        self.assertEqual(executor_request.allowed_read_roots, (str(directory),))
        self.assertEqual(work_results(self.store, 'task'), before)
        self.assertEqual(self._request()['request_id'], request['request_id'])

    def test_driver_requires_exact_report_review_and_preserves_original_goal(self):
        record_plan_problem(self.store, 'task', 'lead-failed', 'Bad proposal',
                            work_results(self.store, 'task'), 0)
        correction = current_correction(self.store, 'task')
        request = self._request()
        self.assertTrue(drive(self.conductor, 'task'))
        work = self.store.load_work_order(request['work_order_id']).record
        session = self._session(work.work_order_id)
        reference = session.session_id + '-artifact-1'
        self.evidence.put('task', reference, b'# Limited report\nThe original goal remains unresolved.',
                          kind='expert_artifact')
        artifacts = [{'artifact_ref': reference, 'relative_path': 'analysis_report.md',
                      'media_type': 'text/markdown', 'evidence_refs': [request['snapshot_ref']]}]
        self.evidence.put('task', session.session_id + '-artifact-manifest',
                          json.dumps({'artifacts': artifacts}).encode(), kind='artifact_manifest')
        output = {'work_order_id': work.work_order_id, 'status': 'complete', 'evidence_produced': [],
                  'goal_coverage': self._coverage(work, request['snapshot_ref'])}
        outcome = gate_delivery(Delivery.from_dict(output), work.acceptance, self.evidence, 'task',
            BudgetLedger(), expected_work_order_id=work.work_order_id, work_order=work,
            artifacts=artifacts, store=self.store)
        self.assertEqual(outcome.disposition, 'review_required', outcome.reason)
        delivery_id = self.ids.mint('del')
        self.store.append_delivery(delivery_id, {'delivery_id': delivery_id,
            'task_id': 'task', 'work_order_id': work.work_order_id, 'session_id': session.session_id,
            'attempt': work.attempts, 'disposition': outcome.disposition, 'output': output,
            'artifacts': artifacts, 'checks': list(outcome.checks), 'reason': outcome.reason})
        publish_delivery_ports_and_ledger(self.store, self.evidence, self.ids, work,
            session.session_id, delivery_id, artifacts, provisional=True)
        self.assertTrue(commit_exit_gate(self.store, self.ids, work, session.session_id,
                                        delivery_id, output, artifacts, outcome))
        self._finish_session(session.session_id)
        self.assertTrue(drive(self.conductor, 'task'))
        review = next(row.record for row in self.store.list_work_orders('task')
                      if row.record.exit_review_for == work.work_order_id)
        self._accept_review(review, reference)
        self.assertFalse(drive(self.conductor, 'task'))
        settled = settlement(self.store, request)
        self.assertEqual(settled['state'], 'accepted')
        self.assertFalse(settled['original_goal_achieved'])
        self.assertEqual(self.store.load_work_order('source').record.status, 'waiting')
        self.assertEqual(self.store.load_task('task').record.goal, 'Original research goal')
        self.assertEqual(current_correction(self.store, 'task'), correction)
        self.assertIsNone(self._request())
        self._assert_no_original_completion()

    def _assert_no_original_completion(self):
        task = self.store.load_task('task')
        self.store.save_task(Stored(replace(task.record, goal_criteria=()), task.revision))
        self.store.append_event('lead-stop', {'kind': 'plan', 'task_id': 'task',
            'stop_recommendation': True, 'operator_note_count': 0,
            'work_results': work_results(self.store, 'task')})
        with patch('plumb.kernel.external_input.work_external_input_scope',
                   return_value={'dependency_scope': 'controller_config_optional'}):
            self.assertFalse(is_converged(self.store, 'task'))
        task = self.store.load_task('task')
        self.store.save_task(Stored(replace(task.record, goal_criteria=('Original runtime acceptance',)), task.revision))
        source = self.store.load_work_order('source')
        self.store.save_work_order(Stored(replace(source.record, status='blocked'), source.revision))
        self.assertEqual(raw_inputs(self.store, 'task'), ())
        self.assertFalse(request_verification(self.store, self.ids, 'task', self.report,
                                             evidence=self.evidence))
        self.assertEqual(self.store.list_events('task', kinds=('goal_verification_requested',)), [])

    def _accept_review(self, review, reference):
        session = self._session(review.work_order_id)
        output = {'work_order_id': review.work_order_id, 'status': 'complete', 'evidence_produced': [],
                  'goal_coverage': self._coverage(review, reference)}
        verdict = gate_delivery(Delivery.from_dict(output), review.acceptance, self.evidence, 'task',
            BudgetLedger(), expected_work_order_id=review.work_order_id, work_order=review, store=self.store)
        self.assertEqual(verdict.disposition, 'accepted', verdict.reason)
        delivery_id = self.ids.mint('del')
        self.store.append_delivery(delivery_id, {'delivery_id': delivery_id,
            'task_id': 'task', 'work_order_id': review.work_order_id, 'session_id': session.session_id,
            'attempt': review.attempts, 'disposition': verdict.disposition, 'reason': verdict.reason,
            'audit_complete': verdict.audit_complete, 'output': output, 'artifacts': []})
        stored = self.store.load_work_order(review.work_order_id)
        self.store.save_work_order(Stored(replace(stored.record, status='completed'), stored.revision))
        self._finish_session(session.session_id)

    def test_changed_basis_cannot_claim_or_accept_new_observations(self):
        request = self._request()
        work = self.store.load_work_order(request['work_order_id']).record
        output = {'work_order_id': work.work_order_id, 'status': 'complete',
                  'evidence_produced': [{'evidence_id': 'invented', 'kind': 'observation', 'content': 'new'}],
                  'goal_coverage': self._coverage(work, request['snapshot_ref'])}
        outcome = gate_delivery(Delivery.from_dict(output), work.acceptance, self.evidence, 'task',
            BudgetLedger(), expected_work_order_id=work.work_order_id, work_order=work, store=self.store)
        self.assertEqual(outcome.disposition, 'blocked')
        self.assertFalse(self.evidence.exists('task', 'invented'))
        def pause_during_collection(_task_id):
            task = self.store.load_task('task')
            self.store.save_task(Stored(replace(task.record, status='paused'), task.revision))

        with patch.object(self.kernel, 'collect_completed', side_effect=pause_during_collection):
            self.assertFalse(drive(self.conductor, 'task'))
        self.assertIsNone(settlement(self.store, request))
        task = self.store.load_task('task')
        self.store.save_task(Stored(replace(task.record, status='running'), task.revision))
        source = self.store.load_work_order('source')
        self.store.save_work_order(Stored(replace(source.record, wait_reason='A new observed limitation'), source.revision))
        self.assertFalse(current(self.store, request))
        self.assertFalse(dispatch_guard(self.store, work))
        self.assertFalse(drive(self.conductor, 'task'))
        self.assertEqual(settlement(self.store, request)['state'], 'stale')
        self.assertEqual(self.store.load_work_order(work.work_order_id).record.attempts, 0)

    def test_independent_static_claim_survives_pending_correction_but_not_operator_input(self):
        self.store.create_work_order(WorkOrder('static', 'task', 'Read admitted material',
            ('Report static facts',), 'fixture_static', research_stage='lab:static'))
        record_plan_problem(self.store, 'task', 'lead-failed', 'Bad unrelated proposal',
                            work_results(self.store, 'task'), 0)
        self.assertTrue(correction_pending(self.store, 'task'))
        self.assertEqual(self._dispatch('task').dispatched, ('static',))
        self.store.create_work_order(WorkOrder('later', 'task', 'Read other admitted material',
            ('Report static facts',), 'fixture_static', research_stage='lab:static'))
        self.store.append_decision('new-input', {'task_id': 'task', 'by': 'operator', 'note': 'Change the scope.'})
        self.assertEqual(self._dispatch('task').dispatched, ())

    def test_review_links_do_not_endorse_a_different_report_attempt(self):
        author = WorkOrder('report', 'task', 'Report', ('Report facts',), 'report_writer',
                           status='completed', attempts=2)
        self.store.create_work_order(author)
        self.store.create_work_order(WorkOrder('audit', 'task', 'Review report', author.acceptance,
            'report_compliance', status='completed', attempts=1, exit_review_for='report',
            exit_review_delivery='old', exit_review_attempt=1))
        delivery_id = self.ids.mint('del')
        self.store.append_delivery(delivery_id, {'delivery_id': delivery_id,
            'work_order_id': 'audit', 'task_id': 'task', 'session_id': 'audit-session',
            'attempt': 1, 'disposition': 'accepted'})
        self.store.append_event('review-event', {'kind': 'expert_exit_review_settled',
            'task_id': 'task', 'work_order_id': 'report', 'attempt': 1, 'accepted': True,
            'source_delivery_id': 'old', 'review_work_order_id': 'audit',
            'review_delivery_id': delivery_id})
        self.assertTrue(reviewed_delivery(self.store, author,
            {'delivery_id': 'old', 'disposition': 'accepted', 'attempt': 1}))
        self.assertFalse(reviewed_delivery(self.store, author,
            {'delivery_id': 'new', 'disposition': 'accepted', 'attempt': 2}))

    def test_superseding_an_old_report_does_not_change_frozen_research_basis(self):
        self.store.create_work_order(WorkOrder('older-report', 'task', 'Earlier report', ('Report',),
                                               'report_writer', status='completed'))
        publish_packet(self.store, task_id='task', port_type=PortType.PRODUCT_REPORT_BUNDLE,
            producer_expert_id='report_writer', work_order_id='older-report', delivery_id='old')
        request = self._request()
        publish_packet(self.store, task_id='task', port_type=PortType.PRODUCT_REPORT_BUNDLE,
            producer_expert_id='report_writer', work_order_id=request['work_order_id'], delivery_id='new')
        self.assertTrue(current(self.store, request))

    def test_pending_admission_without_wake_source_enters_report_boundary(self):
        task = self.store.load_task('task')
        self.store.save_task(Stored(replace(task.record, goal_criteria=()), task.revision))
        source = self.store.load_work_order('source')
        self.store.save_work_order(Stored(replace(source.record, status='completed',
                                                waiting_for='', wait_reason=''), source.revision))
        delivery_id = self.ids.mint('del')
        self.store.append_delivery(delivery_id, {'delivery_id': delivery_id, 'task_id': 'task',
            'work_order_id': 'source', 'attempt': 0, 'disposition': 'accepted'})
        self.store.create_work_order(WorkOrder('dependent', 'task', 'Read dependent material',
            ('Preserve the facts',), 'fixture_static', depends_on=('source',)))
        publish_packet(self.store, task_id='task', port_type=PortType.RUNTIME_ENV_STATE,
                       producer_expert_id='deployment_engineer', work_order_id='source')
        conductor = ConductorLoop(store=self.store, executor=None, kernel_loop=self.kernel,
            ids=self.ids, mount=lambda **_: self.report, product_id='product')
        inputs = conductor._planning_input_snapshot(self.store, 'task')
        outcome = conductor.dispatch_batch('task')
        self.assertTrue(outcome.waiting)
        self.assertEqual(outcome.dispatched, ())
        self.assertEqual(self.store.load_work_order('dependent').record.status, 'pending')
        with patch.object(self.kernel, 'wait_for_activity', side_effect=AssertionError('No wake source')):
            self.assertEqual(conductor._dispatch_progress('task', inputs, outcome, False), (False, False))
        self.assertEqual(len(self.store.list_events('task', kinds=('limited_report_requested',))), 1)
        self.assertEqual(self.store.load_task('task').record.status, 'running')
