"""Current responsibility, operator control, report files and cleanup share explicit facts."""

import csv
import json
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from plumb.cli.constrained_display import constrained_lines
from plumb.kernel.ids import IdSequencer
from plumb.kernel.ledger import BudgetLedger
from plumb.kernel.material_input_state import MaterialInputProblem, block_material_input
from plumb.kernel.port_bus import publish_packet
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.store import KernelStore, Stored
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.persistence.session_runtime import SessionRuntime
from plumb.service.public_summary import research_summary
from plumb.workflow.constrained_report import materialize
from plumb.workflow.constrained_state import blocking_state, continuation_state
from plumb.workflow.dag_engine import _build_dag_report
from plumb.workflow.report_cleanup import recorded_cleanup


class ConstrainedStateTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.store = KernelStore(Repository(self.root / 'store.db'))
        self.addCleanup(self.store._repo.close)
        self.ids = IdSequencer()
        self.evidence = EvidenceStore(self.root / 'evidence')
        self.store.create_task(Task('task', 'product', 'Original research goal', 'fixture scope',
            'simulation_only', status='paused', goal_criteria=('Original acceptance',)))
        self.store.save_budget('task', BudgetLedger().as_dict(), 0)

    def _work(self, identifier, **kwargs):
        work = WorkOrder(identifier, 'task', 'Original work', ('Original acceptance',),
                         'free_auditor', **kwargs)
        self.store.create_work_order(work)
        return work

    def _mixed_blockers(self):
        for index in range(4):
            old_id, work_id = f'old-{index}', f'current-{index}'
            self._work(old_id, status='blocked', waiting_for='static_materials_unavailable',
                       wait_reason=f'Historical cause {index}')
            self._work(work_id, replacement_of=old_id)
            block_material_input(self.store, self.ids, self.store.load_work_order(work_id),
                kind='static_audit_inputs_blocked', waiting_for='static_materials_unavailable',
                reason=f'Current material cause {index}', problem=MaterialInputProblem(
                    f'Current material cause {index}', condition_refs=[f'packet-{index}'],
                    resume_condition=f'Host binds accepted material {index}'))
        self._work('external', status='waiting', waiting_for='external_input', wait_reason='License unavailable')
        self.store.append_event(self.ids.mint('evt'), {'kind': 'external_input_requested',
            'task_id': 'task', 'work_order_id': 'external', 'request_id': 'external-request',
            'requests': [{'kind': 'license', 'reason': 'License unavailable', 'required_input': 'Provide license',
                          'criterion_ids': ['Original acceptance'], 'exit_gate_item_ids': [], 'evidence_refs': []}]})
        self._work('optional', status='waiting', waiting_for='prerequisite')
        self.store._repo.save('prerequisite_requests', 'optional-request', {
            'task_id': 'task', 'request_id': 'optional-request', 'consumer_work_order_id': 'optional',
            'producer_work_order_id': '', 'action_kind': 'decompile_jar', 'status': 'blocked',
            'optional_for_degraded_progress': True, 'blocker_scope': 'controller_config',
            'shared_operation_id': '', 'request_session_id': '', 'request_call_id': '',
            'source_refs': [], 'source_scope': [], 'result_refs': [], 'capabilities': [],
            'consumer_criterion_ids': [], 'reason': 'Optional tool unavailable',
            'resume_condition': 'Configure preparation_tools.cfr'}, 0)

    def _publish(self, **overrides):
        report = {**_build_dag_report(self.store, 'task'), **overrides}
        with self.store.transaction() as store:
            return materialize(store, self.ids, 'task', report)

    def test_all_current_conditions_reach_json_csv_markdown_api_and_cli(self):
        self._mixed_blockers()
        info = self._publish()
        payload = json.loads(Path(info['continuation_contract_path']).read_text())
        text = Path(info['report_path']).read_text()
        with Path(info['coverage_limits_path']).open(newline='') as handle:
            rows = list(csv.DictReader(handle))
        summary = research_summary(self.store, 'task')
        cli = '\n'.join(constrained_lines(summary))
        expected = {'current-0', 'current-1', 'current-2', 'current-3', 'external', 'optional', ''}
        self.assertEqual({row['work_order_id'] for row in payload['current_blockers']}, expected)
        self.assertEqual(payload['current_blockers'], summary['current_blockers'])
        main_report = _build_dag_report(self.store, 'task')
        self.assertEqual(main_report['current_blockers'], payload['current_blockers'])
        self.assertEqual(len(main_report['historical_work']), 4)
        self.assertEqual(len(rows), len(payload['current_blockers']))
        for blocker, row in zip(payload['current_blockers'], rows):
            self.assertEqual(row['resume_condition'], blocker['resume_condition'])
            self.assertEqual(row['owner'], blocker['owner'])
            self.assertIn(blocker['reason'], text)
            self.assertIn(blocker['resume_condition'], text)
            self.assertIn(blocker['reason'], cli)
        for index in range(4):
            self.assertIn(f'Host binds accepted material {index}', payload['resume_conditions'])
            self.assertNotIn(f'Historical cause {index}', '\n'.join(payload['open_blockers']))
            self.assertNotIn(f'Historical cause {index}', '\n'.join(main_report['open_items']))
        self.assertNotIn('Configure preparation_tools.cfr', payload['resume_conditions'])
        self.assertEqual(summary['constrained_report']['acceptance_effect'], 'none')
        self.assertEqual(summary['constrained_report']['report_kind'], 'host_constrained_snapshot')
        self.assertTrue(summary['constrained_report']['artifact_snapshot_current'])
        self.assertFalse(payload['original_goal_achieved'])
        self.assertEqual(self.store.load_task('task').record.status, 'paused')
        self.assertEqual(self.store._repo.list_collection('deliveries', task_id='task'), [])

    def test_publication_retains_older_bytes_and_marks_changed_state(self):
        self._mixed_blockers()
        first = self._publish()
        original = Path(first['report_path']).read_bytes()
        repeated = self._publish()
        self.assertEqual(first['report_path'], repeated['report_path'])
        work = self.store.load_work_order('current-3')
        self.store.save_work_order(Stored(replace(work.record, wait_reason='Changed material basis'), work.revision))
        self.assertFalse(research_summary(self.store, 'task')['constrained_report']['artifact_snapshot_current'])
        second = self._publish()
        self.assertNotEqual(first['report_path'], second['report_path'])
        self.assertEqual(Path(first['report_path']).read_bytes(), original)
        self.assertIn('Changed material basis', Path(second['report_path']).read_text())

    def test_result_packet_and_epoch_changes_stale_files_without_changing_blockers(self):
        self._work('done', status='completed')
        self._publish()
        original = blocking_state(self.store, 'task')['current_blockers']
        self.store.append_delivery('del-101', {'delivery_id': 'del-101', 'work_order_id': 'done',
            'attempt': 0, 'session_id': 'historical-session', 'disposition': 'accepted',
            'reason': 'Accepted new evidence', 'output': {}, 'artifacts': []})
        self.assertEqual(original, blocking_state(self.store, 'task')['current_blockers'])
        self.assertFalse(research_summary(self.store, 'task')['constrained_report']['artifact_snapshot_current'])
        self._publish()
        self.assertTrue(research_summary(self.store, 'task')['constrained_report']['artifact_snapshot_current'])
        publish_packet(self.store, task_id='task', port_type='ProductPackageSet',
                       producer_expert_id='host_import', work_order_id='done')
        self.assertEqual(original, blocking_state(self.store, 'task')['current_blockers'])
        self.assertFalse(research_summary(self.store, 'task')['constrained_report']['artifact_snapshot_current'])
        self._publish()
        self.store._repo.save('dag_epochs', 'task', {'task_id': 'task', 'epoch': 2}, 0)
        self.assertFalse(research_summary(self.store, 'task')['constrained_report']['artifact_snapshot_current'])

    def test_final_output_publication_is_distinct_from_finding_publication(self):
        info = self._publish(final_output={'status': 'failed', 'reason': 'Destination unavailable'},
                             published_findings={'status': 'published', 'finding_count': 0})
        payload = json.loads(Path(info['continuation_contract_path']).read_text())
        self.assertEqual(payload['publication_status']['status'], 'failed')
        self.assertIn('Destination unavailable', Path(info['report_path']).read_text())

    def test_optional_prerequisite_does_not_hide_material_failure_on_same_work(self):
        self._mixed_blockers()
        row, revision = self.store._repo.load('prerequisite_requests', 'optional-request')
        self.store._repo.save('prerequisite_requests', 'optional-request',
                             {**row, 'consumer_work_order_id': 'current-3'}, revision)
        rows = [row for row in blocking_state(self.store, 'task')['current_blockers']
                if row['work_order_id'] == 'current-3']
        self.assertEqual({row['category'] for row in rows}, {'controller_config_optional', 'material_contract'})
        material = next(row for row in rows if row['category'] == 'material_contract')
        self.assertEqual(material['owner'], 'host_material_binding')
        self.assertEqual(material['resume_condition'], 'Host binds accepted material 3')

    def test_linked_optional_condition_does_not_replace_direct_external_input(self):
        self._mixed_blockers()
        row, revision = self.store._repo.load('prerequisite_requests', 'optional-request')
        self.store._repo.save('prerequisite_requests', 'optional-request',
                             {**row, 'blocker_code': 'capability_missing',
                              'consumer_work_order_id': 'external'}, revision)
        self.store.append_event(self.ids.mint('evt'), {'kind': 'external_input_requested',
            'task_id': 'task', 'work_order_id': 'external', 'request_id': 'mixed-request',
            'requests': [{'reason': 'Optional decompiler', 'required_input': 'Supply configured tool',
                          'evidence_refs': ['optional-request']},
                         {'reason': 'License unavailable', 'required_input': 'Provide license',
                          'evidence_refs': ['license-receipt']}]})
        wait = next(row for row in blocking_state(self.store, 'task')['current_blockers']
                    if row['code'] == 'external_input')
        self.assertEqual(wait['category'], 'mixed_hard_external_input')
        self.assertEqual(wait['condition_refs']['linked_prerequisite_ids'], ['optional-request'])
        self.assertIn('Configure preparation_tools.cfr', wait['resume_condition'])
        self.assertIn('Supply configured tool', wait['resume_condition'])
        self.assertIn('Provide license', wait['resume_condition'])

    def test_review_of_replaced_author_is_historical_even_at_same_attempt(self):
        self._work('old', status='blocked', attempts=1)
        self._work('successor', status='running', replacement_of='old')
        self._work('old-review', status='blocked', exit_review_for='old', exit_review_attempt=1,
                   exit_review_delivery='del-1', parent_delivery='del-1', wait_reason='Old audit blocked')
        state = blocking_state(self.store, 'task')
        self.assertFalse(any(row['work_order_id'] == 'old-review' for row in state['current_blockers']))
        historical = next(row for row in state['historical_reviews'] if row['work_order_id'] == 'old-review')
        self.assertEqual(historical['current_source_work_order_id'], 'successor')

    def test_review_identity_uses_source_delivery_under_accepted_wrapper(self):
        self._work('source', status='waiting', waiting_for='exit_gate_review', attempts=1)
        self._work('old-review', status='blocked', exit_review_for='source', exit_review_attempt=1,
                   exit_review_delivery='del-1', parent_delivery='del-1')
        self._work('current-review', status='blocked', exit_review_for='source', exit_review_attempt=1,
                   exit_review_delivery='del-2', parent_delivery='del-2')
        self.store.append_delivery('del-3', {'delivery_id': 'del-3', 'work_order_id': 'source',
            'attempt': 1, 'source_delivery_id': 'del-2', 'disposition': 'accepted'})
        state = blocking_state(self.store, 'task')
        self.assertEqual([row['work_order_id'] for row in state['historical_reviews']], ['old-review'])
        self.assertTrue(any(row['work_order_id'] == 'current-review' for row in state['current_blockers']))
        self.assertEqual(state['historical_reviews'][0]['current_source_delivery_id'], 'del-2')

    def test_stale_or_unreviewed_bundle_does_not_hide_a_fact_snapshot(self):
        self._work('blocked', status='blocked', wait_reason='Research unresolved')
        for state in ('stale', 'author_accepted_unreviewed', 'independently_reviewed'):
            with self.subTest(state=state):
                info = self._publish(port_packets=[{'port_type': 'ProductReportBundle'}],
                    closure_contract={'formal_report_review_status': state, 'original_goal_achieved': False})
                self.assertEqual(info['formal_report_review_status'], state)
                self.assertEqual(info['acceptance_effect'], 'none')
                self.assertFalse(info['original_goal_achieved'])

    def test_stop_and_unknown_cleanup_never_offer_automatic_continuation(self):
        self.assertEqual(continuation_state(self.store, 'task')['command'], '/continue')
        self.store._repo.save('application_resources', 'resource', {
            'task_id': 'task', 'cleanup_confirmed': False}, 0)
        continuation = continuation_state(self.store, 'task')
        self.assertIsNone(continuation['command'])
        self.assertEqual(continuation['action'], 'cleanup_required')
        self.assertFalse(continuation['automatic_resume'])
        self.store.append_decision('stopped', {'by': 'operator', 'task_id': 'task', 'disposition': 'stopped'})
        continuation = continuation_state(self.store, 'task')
        self.assertEqual(continuation['action'], 'new_task')
        self.assertIsNone(continuation['command'])
        self.assertEqual(self.store.load_task('task').record.status, 'paused')

    def test_active_research_is_not_projected_as_cleanup_wait(self):
        task = self.store.load_task('task')
        self.store.save_task(Stored(task.record.with_status('running'), task.revision))
        self._work('active', status='running')
        self.store.create_session(Session('session', 'active', 'task', 'expert'))
        state = blocking_state(self.store, 'task')
        self.assertEqual(state['continuation']['action'], 'unavailable')
        self.assertFalse(any(row['code'] == 'cleanup_unconfirmed' for row in state['current_blockers']))
        self.assertEqual(self.store.load_task('task').record.status, 'running')

    def test_normal_resume_hides_prior_snapshot_and_keeps_history(self):
        self._mixed_blockers()
        snapshot = self._publish()
        self.store.append_event(self.ids.mint('evt'), {'kind': 'recovery', 'task_id': 'task',
            'resumed': True, 'cleanup_confirmed': True})
        self.assertNotIn('constrained_report', research_summary(self.store, 'task'))
        self.assertTrue(Path(snapshot['report_path']).exists())
        self.assertEqual(len(blocking_state(self.store, 'task')['historical_work']), 4)

    def test_cleanup_absence_is_unknown_and_registered_layers_remain_separate(self):
        cleanup = recorded_cleanup(self.store, self.evidence, 'task', {'cleanup_confirmed': True})
        self.assertIsNone(cleanup['cleanup_confirmed'])
        self.assertEqual(cleanup['layers']['application_resources']['coverage'], 'no_records')
        self.assertEqual(cleanup['untracked_remote_applications'], 'unknown')
        self._work('work', status='completed')
        self.store.create_session(Session('session', 'work', 'task', 'expert', status='finished'))
        SessionRuntime(self.evidence, 'task', 'session').append({'phase': 'finished', 'cleanup_confirmed': True})
        self.store._repo.save('lab_operations', 'lab', {'task_id': 'task', 'session_id': 'session',
                                                     'cleanup_confirmed': True}, 0)
        self.store._repo.save('application_resources', 'app', {'task_id': 'task', 'session_id': 'session',
                                                            'cleanup_confirmed': False}, 0)
        cleanup = recorded_cleanup(self.store, self.evidence, 'task')
        self.assertTrue(cleanup['layers']['local_sessions']['cleanup_confirmed'])
        self.assertTrue(cleanup['layers']['lab_operations']['cleanup_confirmed'])
        self.assertFalse(cleanup['layers']['application_resources']['cleanup_confirmed'])
        self.assertFalse(cleanup['cleanup_confirmed'])

    def test_explicit_recovery_receipt_supersedes_old_local_cleanup_failure(self):
        self._work('work', status='completed')
        self.store.create_session(Session('session', 'work', 'task', 'expert', status='finished'))
        SessionRuntime(self.evidence, 'task', 'session').append({'phase': 'finished', 'cleanup_confirmed': False})
        self.store.append_event(self.ids.mint('evt'), {'kind': 'recovery', 'task_id': 'task',
            'evidence_id': 'recovery-receipt', 'resumed': False,
            'attempts': [{'session_id': 'session', 'cleanup_confirmed': True}]})
        cleanup = recorded_cleanup(self.store, self.evidence, 'task')
        self.assertTrue(cleanup['layers']['local_sessions']['cleanup_confirmed'])
        self.assertIsNone(cleanup['layers']['application_resources']['cleanup_confirmed'])

    def test_final_publication_failure_is_visible_without_reversing_goal_state(self):
        task = self.store.load_task('task')
        self.store.save_task(Stored(task.record.with_status('completed'), task.revision))
        self.store.append_event(self.ids.mint('evt'), {'kind': 'research_report_publication_failed',
            'task_id': 'task', 'reason': 'Report destination is unavailable', 'error_type': 'OSError',
            'original_goal_settlement_unchanged': True})
        summary = research_summary(self.store, 'task')
        self.assertEqual(summary['report_publication']['status'], 'failed')
        self.assertIn('Report destination is unavailable', '\n'.join(constrained_lines(summary)))
        self.assertEqual(self.store.load_task('task').record.status, 'completed')
        self.store.append_event(self.ids.mint('evt'), {'kind': 'research_report_publication_succeeded',
            'task_id': 'task', 'original_goal_settlement_unchanged': True})
        summary = research_summary(self.store, 'task')
        self.assertEqual(summary['report_publication']['status'], 'published')
        self.assertFalse(any(row['code'] == 'report_publication_failed' for row in summary['current_blockers']))


if __name__ == '__main__':
    unittest.main()
