"""Proven pre-submit local dependency failures never masquerade as unknown remote state."""

from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from plumb.adapters.lab_ssh import SSHLab, LabDependencyError
from plumb.adapters.lab_ssh import LEGACY_OPTIONAL_LAB_DEPENDENCY_ERROR
from plumb.kernel.ids import IdSequencer
from plumb.kernel.records import Task, WorkOrder
from plumb.kernel.store import KernelStore
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.service.lab import LabService
from plumb.service.prerequisite_results import capture_result
from plumb.service.prerequisites import PrerequisiteService
from plumb.service.prerequisite_inline import schedule_inline_recovery


class LabDependencyRecoveryTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = KernelStore(Repository(self.root / 'store.db'))
        self.evidence = EvidenceStore(self.root / 'evidence')
        self.ids = IdSequencer()
        self.store.create_task(Task('task', 'product', 'research', 'authorized', 'simulation_only',
                                     status='running'))
        self.store.create_work_order(WorkOrder('work', 'task', 'research', ('dep',), 'env_doctor',
                                                operation='research'))
        self.work = self.store.load_work_order('work').record

    def test_missing_paramiko_raises_before_ssh_connect(self):
        with patch.dict(sys.modules, {'paramiko': None}):
            with self.assertRaises(LabDependencyError) as context:
                SSHLab(SimpleNamespace(host='fixture')).__enter__()
        self.assertEqual(context.exception.missing_dependency, 'paramiko')
        self.assertEqual(str(context.exception), LEGACY_OPTIONAL_LAB_DEPENDENCY_ERROR)

    def test_lab_service_persists_proven_not_submitted_dependency_failure(self):
        grant = SimpleNamespace(task_id='task', workdir='/lab', lab_observation=None,
                                receipt_path=lambda operation_id, session_id=None: '/tmp/lab.json')
        node = SimpleNamespace(node_id='node', host='node', port=22,
                               auth=SimpleNamespace(password='secret'))
        service = LabService(store=self.store, evidence=self.evidence, ids=self.ids,
                            node_resolver=lambda _: node, transport_factory=SSHLab)
        service._grant = lambda *args, **kwargs: (grant, node)
        with patch.dict(sys.modules, {'paramiko': None}):
            result = service.read('task', '/product/source.java')
        self.assertEqual(result['target_submitted'], False)
        self.assertEqual(result['submission_stage'], 'local_dependency_check')
        self.assertEqual(result['error_code'], 'runtime_dependency_missing')
        self.assertEqual(result['missing_dependency'], 'paramiko')
        self.assertTrue(result['cleanup_confirmed'])
        row = self.store._repo.load('lab_operations', result['operation_id'])[0]
        self.assertEqual(row['target_submitted'], False)
        self.assertEqual(row['submission_stage'], 'local_dependency_check')
        self.assertEqual(row['error_code'], 'runtime_dependency_missing')
        self.assertEqual(row['missing_dependency'], 'paramiko')
        self.assertTrue(row['cleanup_confirmed'])

    def test_capture_result_distinguishes_runtime_dependency_from_unknown_remote_state(self):
        request = {'task_id': 'task', 'shared_operation_id': 'lab-1'}
        result = {'status': 'failed', 'cleanup_confirmed': True, 'exit_code': None,
                  'error': LEGACY_OPTIONAL_LAB_DEPENDENCY_ERROR,
                  'evidence_ids': ['lab-1-receipt'], 'error_code': 'runtime_dependency_missing',
                  'target_submitted': False, 'submission_stage': 'local_dependency_check',
                  'missing_dependency': 'paramiko'}
        changes = capture_result(self.evidence, request, result)
        self.assertEqual(changes['status'], 'blocked')
        self.assertEqual(changes['blocker_code'], 'runtime_dependency_missing')
        self.assertEqual(changes['target_submitted'], False)
        self.assertEqual(changes['submission_stage'], 'local_dependency_check')
        self.assertEqual(changes['result_refs'], ['lab-1-receipt'])
        self.assertIn('显式替换请求', changes['resume_condition'])

    def _dependency_row(self):
        return {'request_id': 'prereq-old', 'task_id': 'task', 'consumer_work_order_id': 'work',
                'source_refs': [],
                'action_kind': 'path_access', 'validated_parameters': {'paths': ['/src']},
                'source_snapshot': [], 'tool_configuration': {}, 'shared_operation_id': 'lab-1',
                'status': 'blocked', 'blocker_code': 'runtime_dependency_missing',
                'cleanup_confirmed': True, 'target_submitted': False,
                'submission_stage': 'local_dependency_check', 'error_code': 'runtime_dependency_missing',
                'missing_dependency': 'paramiko', 'input_material_generation': 0,
                'environment_mutation_epoch': 0, 'producer_work_order_id': '',
                'execution_mode': 'host', 'request_session_id': 'sess',
                'request_call_id': 'call'}
    
    def test_recovery_dependency_replacement_requires_proven_failure_cleanup_and_importability(self):
        service = PrerequisiteService(self.store, self.ids, self.evidence, lab=object(),
                                      trusted_tools=lambda _node: {})
        grant = SimpleNamespace(owner='owner', node={'node_id': 'node'})
        spec = {'replaces_request_id': 'prereq-old', 'source_refs': [],
                'action_kind': 'path_access', 'parameters': {'paths': ['/src']}}
        self.store._repo.save('prerequisite_requests', 'prereq-old', self._dependency_row(), 0)
        row = self._dependency_row()
        revision = self.store._repo.load('prerequisite_requests', 'prereq-old')[1]

        for cleanup, available in ((False, True), (True, False), (True, True)):
            with self.subTest(cleanup=cleanup, available=available):
                candidate = {**row, 'cleanup_confirmed': cleanup}
                if not available:
                    candidate['missing_dependency'] = 'not-installed'
                self.store._repo.save('prerequisite_requests', 'prereq-old', candidate, revision)
                revision += 1
                with patch.object(PrerequisiteService, '_local_dependency_available',
                                  staticmethod(lambda dependency: available)):
                    if cleanup and available:
                        loaded = service._replacement(self.store, self.work, spec, grant)
                        self.assertEqual(loaded[0]['request_id'], 'prereq-old')
                    else:
                        with self.assertRaises(ValueError):
                            service._replacement(self.store, self.work, spec, grant)

        candidate = {**row, 'validated_parameters': {'paths': ['/changed']}}
        self.store._repo.save('prerequisite_requests', 'prereq-old', candidate, revision)
        with patch.object(PrerequisiteService, '_local_dependency_available',
                          staticmethod(lambda _dependency: True)):
            with self.assertRaisesRegex(ValueError, 'request identity'):
                service._replacement(self.store, self.work, spec, grant)

    def test_true_unknown_remote_state_still_cannot_be_replaced(self):
        service = PrerequisiteService(self.store, self.ids, self.evidence, lab=object(),
                                      trusted_tools=lambda _node: {})
        grant = SimpleNamespace(owner='owner', node={'node_id': 'node'})
        row = {**self._dependency_row(), 'blocker_code': 'operation_result_unknown',
               'error_code': '', 'target_submitted': None, 'submission_stage': ''}
        self.store._repo.save('prerequisite_requests', 'prereq-old', row, 0)
        spec = {'replaces_request_id': 'prereq-old', 'source_refs': [],
                'action_kind': 'path_access', 'parameters': {'paths': ['/src']}}
        with self.assertRaisesRegex(ValueError, 'Unknown operation results'):
            service._replacement(self.store, self.work, spec, grant)

    def _old_operation(self, error=LEGACY_OPTIONAL_LAB_DEPENDENCY_ERROR):
        return {'operation_id': 'lab-1', 'task_id': 'task', 'operation': 'prerequisite',
                'request': {'action_kind': 'path_access'}, 'status': 'failed',
                'cleanup_confirmed': True, 'exit_code': None, 'stdout': '', 'stderr': '',
                'error': error, 'receipt_evidence_id': 'lab-1-receipt'}

    def test_historical_receipt_reconciliation_preserves_the_old_operation(self):
        old_row = {**self._dependency_row(), 'blocker_code': 'operation_result_unknown',
                   'cleanup_confirmed': False, 'target_submitted': None,
                   'submission_stage': '', 'error_code': ''}
        self.store._repo.save('prerequisite_requests', 'prereq-old', old_row, 0)
        self.store._repo.save('lab_operations', 'lab-1', self._old_operation(), 0)
        service = PrerequisiteService(self.store, self.ids, self.evidence, lab=object())
        with patch.object(PrerequisiteService, '_local_dependency_available',
                          staticmethod(lambda _dependency: True)):
            reconciled = service.reconcile_provable_local_dependency_failure(self.store, 'prereq-old')
        self.assertEqual(reconciled['blocker_code'], 'runtime_dependency_missing')
        self.assertEqual(reconciled['target_submitted'], False)
        self.assertEqual(reconciled['result_refs'], ['lab-1-receipt'])
        self.assertTrue(reconciled['local_dependency_reconciliation']['old_evidence_unchanged'])
        operation = self.store._repo.load('lab_operations', 'lab-1')[0]
        self.assertEqual(operation, self._old_operation())
        self.assertNotIn('target_submitted', operation)

    def test_schedule_inline_recovery_reclassifies_only_the_exact_historical_shape(self):
        old_row = {**self._dependency_row(), 'blocker_code': 'operation_result_unknown',
                   'cleanup_confirmed': False, 'target_submitted': None,
                   'submission_stage': '', 'error_code': ''}
        self.store._repo.save('prerequisite_requests', 'prereq-old', old_row, 0)
        self.store._repo.save('lab_operations', 'lab-1', self._old_operation(), 0)
        service = PrerequisiteService(self.store, self.ids, self.evidence, lab=object())
        with patch.object(PrerequisiteService, '_local_dependency_available',
                          staticmethod(lambda _dependency: True)):
            schedule_inline_recovery(service, self.store, 'task')
        row = self.store._repo.load('prerequisite_requests', 'prereq-old')[0]
        self.assertEqual(row['blocker_code'], 'runtime_dependency_missing')
        self.assertEqual(row['target_submitted'], False)

        self.store._repo.save('prerequisite_requests', 'prereq-bad', {**old_row,
                              'request_id': 'prereq-bad', 'shared_operation_id': 'lab-bad',
                              'producer_work_order_id': 'wo-existing'}, 0)
        self.store._repo.save('lab_operations', 'lab-bad',
                              self._old_operation(error='network timeout'), 0)
        original = self.store._repo.load('prerequisite_requests', 'prereq-bad')[0]
        with patch.object(PrerequisiteService, '_local_dependency_available',
                          staticmethod(lambda _dependency: True)):
            schedule_inline_recovery(service, self.store, 'task')
        unchanged = self.store._repo.load('prerequisite_requests', 'prereq-bad')[0]
        self.assertEqual(unchanged['blocker_code'], 'operation_result_unknown')
        self.assertEqual(unchanged, original)

    def test_network_transport_failure_remains_operation_result_unknown(self):
        request = {'task_id': 'task', 'shared_operation_id': 'lab-1'}
        result = {'status': 'failed', 'cleanup_confirmed': True, 'exit_code': None,
                  'error': 'SSH session disappeared', 'evidence_ids': ['lab-1-receipt']}
        changes = capture_result(self.evidence, request, result)
        self.assertEqual(changes['blocker_code'], 'operation_result_unknown')
        self.assertNotIn('target_submitted', changes)
        self.assertNotIn('submission_stage', changes)


    def _unstarted_prereq_row(self):
        return {'request_id': 'prereq-unstarted', 'task_id': 'task',
                'consumer_work_order_id': 'work', 'consumer_criterion_ids': ['restore-src'],
                'source_refs': [], 'action_kind': 'cfr_batch',
                'validated_parameters': {'members': ['a.jar'], 'path': '/archive.tar.gz'},
                'source_snapshot': [], 'tool_configuration': {},
                'shared_operation_id': 'lab-unstarted', 'status': 'blocked',
                'blocker_code': 'operation_result_unknown', 'cleanup_confirmed': False,
                'error_code': '', 'target_submitted': None, 'submission_stage': '',
                'missing_dependency': '', 'input_material_generation': 0,
                'input_scope_revision': 0, 'environment_mutation_epoch': 0,
                'producer_work_order_id': '', 'execution_mode': 'host',
                'request_session_id': 'sess', 'request_call_id': 'call'}

    def _unstarted_operation(self, *, target_started=False):
        return {'operation_id': 'lab-unstarted', 'task_id': 'task', 'operation': 'prerequisite',
                'request': {'action_kind': 'cfr_batch'}, 'status': 'recovered',
                'cleanup_confirmed': True, 'error_code': 'command_timeout',
                'target_submitted': False, 'target_started': target_started,
                'submission_state': 'not_submitted' if not target_started else 'stream',
                'output_complete': False, 'error': 'Explicit recovery sealed an operation without a submitted target.',
                'receipt_evidence_id': 'lab-unstarted-recovery'}

    def test_terminal_proven_unstarted_operation_becomes_missing_and_replaceable(self):
        self.store._repo.save('prerequisite_requests', 'prereq-unstarted',
                               self._unstarted_prereq_row(), 0)
        self.store._repo.save('lab_operations', 'lab-unstarted', self._unstarted_operation(), 0)
        service = PrerequisiteService(self.store, self.ids, self.evidence, lab=object(),
                                       trusted_tools=lambda _node: {})
        grant = SimpleNamespace(owner='owner', node={'node_id': 'node'})
        spec = {'replaces_request_id': 'prereq-unstarted', 'source_refs': [],
                'action_kind': 'cfr_batch', 'criterion_ids': ['restore-src'],
                'parameters': {'members': ['a.jar'], 'path': '/archive.tar.gz'}}

        # Before reconciliation, an unknown remote result stays non-replayable.
        with self.assertRaisesRegex(ValueError, 'Unknown operation results'):
            service._replacement(self.store, self.work, spec, grant)

        reconciled = service.reconcile_proven_unstarted_operation(self.store, 'prereq-unstarted')
        self.assertEqual(reconciled['blocker_code'], 'operation_result_missing')
        self.assertTrue(reconciled['cleanup_confirmed'])
        self.assertEqual(reconciled['result_refs'], ['lab-unstarted-recovery'])
        self.assertEqual(reconciled['unstarted_reconciliation']['old_evidence_unchanged'], True)
        original = self.store._repo.load('lab_operations', 'lab-unstarted')[0]
        self.assertEqual(original, self._unstarted_operation())

        loaded = service._replacement(self.store, self.work, spec, grant)
        self.assertEqual(loaded[0]['request_id'], 'prereq-unstarted')

        changed = {**spec, 'parameters': {'members': ['changed.jar'], 'path': '/archive.tar.gz'}}
        with self.assertRaisesRegex(ValueError, 'request identity'):
            service._replacement(self.store, self.work, changed, grant)

    def test_recovery_does_not_read_or_replay_a_proven_unstarted_operation(self):
        row = {**self._unstarted_prereq_row(), 'cleanup_confirmed': True}
        self.store._repo.save('prerequisite_requests', 'prereq-unstarted', row, 0)
        self.store._repo.save('lab_operations', 'lab-unstarted', self._unstarted_operation(), 0)
        service = PrerequisiteService(self.store, self.ids, self.evidence, lab=object(),
                                       trusted_tools=lambda _node: {})
        result = service._recover_result(row, '/prerequisites/lab-unstarted', None, None)
        self.assertEqual(result['blocker_code'], 'operation_result_missing')
        self.assertTrue(result['cleanup_confirmed'])
        self.assertEqual(result['evidence_ids'], ['lab-unstarted-recovery'])
        self.assertNotEqual(result['blocker_code'], 'operation_result_unknown')

    def test_stream_submitted_but_protocol_not_started_is_still_proven_missing(self):
        row = self._unstarted_prereq_row()
        operation = self._unstarted_operation(target_started=False)
        operation['target_submitted'] = True
        self.store._repo.save('prerequisite_requests', 'prereq-unstarted', row, 0)
        self.store._repo.save('lab_operations', 'lab-unstarted', operation, 0)
        service = PrerequisiteService(self.store, self.ids, self.evidence, lab=object())
        reconciled = service.reconcile_proven_unstarted_operation(self.store, 'prereq-unstarted')
        self.assertEqual(reconciled['blocker_code'], 'operation_result_missing')
        self.assertEqual(reconciled['target_submitted'], True)
        self.assertEqual(reconciled['target_started'], False)
        self.assertEqual(reconciled['unstarted_reconciliation']['target_started'], False)

    def test_operation_result_missing_replaces_only_a_proven_unstarted_receipt(self):
        self.store._repo.save('prerequisite_requests', 'prereq-unstarted',
                               self._unstarted_prereq_row(), 0)
        self.store._repo.save('lab_operations', 'lab-unstarted',
                               self._unstarted_operation(target_started=False), 0)
        service = PrerequisiteService(self.store, self.ids, self.evidence, lab=object())
        self.assertIsNone(service.reconcile_proven_unstarted_operation(
            self.store, 'prereq-unstarted-not-real'))

        self.store._repo.save('lab_operations', 'lab-unstarted',
                              self._unstarted_operation(target_started=True), 1)
        self.store._repo.save('prerequisite_requests', 'prereq-unstarted',
                              self._unstarted_prereq_row(), 1)
        self.assertIsNone(service.reconcile_proven_unstarted_operation(
            self.store, 'prereq-unstarted'))
        row = self.store._repo.load('prerequisite_requests', 'prereq-unstarted')[0]
        self.assertEqual(row['blocker_code'], 'operation_result_unknown')

    def _cleaned_preparation_row(self):
        return {'request_id': 'prereq-cleaned', 'task_id': 'task',
                'consumer_work_order_id': 'work', 'consumer_criterion_ids': ['restore-src'],
                'source_refs': [], 'action_kind': 'cfr_batch',
                'validated_parameters': {'members': ['b348.jar'], 'path': '/archive.tar.gz'},
                'source_snapshot': [], 'tool_configuration': {},
                'shared_operation_id': 'lab-cleaned', 'status': 'blocked',
                'blocker_code': 'operation_result_unknown', 'cleanup_confirmed': False,
                'error_code': '', 'target_submitted': None, 'submission_stage': '',
                'input_material_generation': 0, 'input_scope_revision': 0,
                'environment_mutation_epoch': 0, 'producer_work_order_id': 'wo-helper',
                'execution_mode': 'host', 'request_session_id': 'sess', 'request_call_id': 'call'}

    def _cleaned_preparation_operation(self):
        return {'operation_id': 'lab-cleaned', 'task_id': 'task', 'operation': 'prerequisite',
                'request': {'action_kind': 'cfr_batch'}, 'status': 'recovered',
                'target_submitted': True, 'target_started': None, 'output_complete': False,
                'cleanup_confirmed': True, 'receipt_evidence_id': 'lab-cleaned-recovery',
                'error_code': None, 'error': None}

    def test_confirmed_cleaned_preparation_becomes_missing_and_replaceable(self):
        self.store._repo.save('prerequisite_requests', 'prereq-cleaned',
                              self._cleaned_preparation_row(), 0)
        self.store._repo.save('lab_operations', 'lab-cleaned',
                              self._cleaned_preparation_operation(), 0)
        service = PrerequisiteService(self.store, self.ids, self.evidence, lab=object(),
                                      trusted_tools=lambda _node: {})
        grant = SimpleNamespace(owner='owner', node={'node_id': 'node'})
        spec = {'replaces_request_id': 'prereq-cleaned', 'source_refs': [],
                'action_kind': 'cfr_batch', 'criterion_ids': ['restore-src'],
                'parameters': {'members': ['b348.jar'], 'path': '/archive.tar.gz'}}

        with self.assertRaisesRegex(ValueError, 'Unknown operation results'):
            service._replacement(self.store, self.work, spec, grant)
        row = service.reconcile_confirmed_cleaned_preparation_operation(
            self.store, 'prereq-cleaned')
        self.assertEqual(row['blocker_code'], 'operation_result_missing')
        self.assertTrue(row['cleanup_confirmed'])
        self.assertEqual(row['result_refs'], ['lab-cleaned-recovery'])
        self.assertTrue(row['cleaned_preparation_reconciliation']['old_evidence_unchanged'])
        self.assertEqual(self.store._repo.load('lab_operations', 'lab-cleaned')[0],
                         self._cleaned_preparation_operation())
        loaded = service._replacement(self.store, self.work, spec, grant)
        self.assertEqual(loaded[0]['request_id'], 'prereq-cleaned')

    def test_confirmed_cleaned_recovery_rejects_unclean_or_compatible_terminal_receipt(self):
        row = self._cleaned_preparation_row()
        self.store._repo.save('prerequisite_requests', 'prereq-cleaned', row, 0)
        service = PrerequisiteService(self.store, self.ids, self.evidence, lab=object())

        operation = self._cleaned_preparation_operation()
        operation.update(target_submitted=None, receipt_evidence_id='lab-cleaned-recovery')
        self.store._repo.save('lab_operations', 'lab-cleaned', operation, 0)
        self.assertIsNone(service.reconcile_confirmed_cleaned_preparation_operation(
            self.store, 'prereq-cleaned'))
        operation.update(target_submitted=True, cleanup_confirmed=False)
        self.store._repo.save('lab_operations', 'lab-cleaned', operation, 1)
        self.assertIsNone(service.reconcile_confirmed_cleaned_preparation_operation(
            self.store, 'prereq-cleaned'))
        operation.update(cleanup_confirmed=True, output_complete=True)
        self.store._repo.save('lab_operations', 'lab-cleaned', operation, 2)
        self.assertIsNone(service.reconcile_confirmed_cleaned_preparation_operation(
            self.store, 'prereq-cleaned'))
        self.assertEqual(self.store._repo.load('prerequisite_requests', 'prereq-cleaned')[0]['blocker_code'],
                         'operation_result_unknown')

    def test_inline_recovery_reconciles_confirmed_cleaned_preparation(self):
        self.store._repo.save('prerequisite_requests', 'prereq-cleaned',
                              self._cleaned_preparation_row(), 0)
        self.store._repo.save('lab_operations', 'lab-cleaned',
                              self._cleaned_preparation_operation(), 0)
        service = PrerequisiteService(self.store, self.ids, self.evidence, lab=object())
        schedule_inline_recovery(service, self.store, 'task')
        row = self.store._repo.load('prerequisite_requests', 'prereq-cleaned')[0]
        self.assertEqual(row['blocker_code'], 'operation_result_missing')
        self.assertTrue(row['cleanup_confirmed'])

if __name__ == '__main__':
    unittest.main()
