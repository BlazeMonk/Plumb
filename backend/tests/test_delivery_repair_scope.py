import tempfile
import unittest
from pathlib import Path

from dataclasses import replace
from plumb.contracts.delivery import Delivery
from plumb.kernel.delivery_repair import DELIVERY_REPAIR_EXIT_GATE
from plumb.kernel.exit_review import settle_exit_reviews
from plumb.kernel.expert_policy import bind_exit_gate
from plumb.kernel.gates import (PARTIAL, REVIEW_REQUIRED, gate_delivery,)
from plumb.kernel.delivery_machine_checks import machine_gate_checks
from plumb.kernel.ids import IdSequencer
from plumb.kernel.records import Task, WorkOrder
from plumb.kernel.statuses import COMPLETED, WAITING
from plumb.kernel.store import KernelStore
from plumb.kernel.work_dependencies import accepted_dependency
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository


REQUEST = 'Fix the requested bounded delivery without extending the research scope.'
POLICY_GATE = {'id': 'gate-research', 'items': (
    {'id': 'g7', 'assert': 'Solve the unrelated research question.', 'check_kind': 'manual'},
)}
POLICY = {'exit_gate': POLICY_GATE, 'artifacts': {}, 'forbidden': ()}


def _coverage(gate, verdict='met'):
    return [dict(gate_id=gate['id'], item_id=item['id'], verdict=verdict,
                 reason='Bounded repair checked.', evidence_refs=['ev-1'],
                 artifact_paths=['artifact.md']) for item in gate['items']]


def _delivery(work):
    return Delivery.from_dict({
        'work_order_id': work.work_order_id, 'status': 'complete', 'findings': [],
        'open_items': [], 'evidence_produced': [], 'material_dependencies': [],
        'exit_gate_coverage': _coverage(work.expert_exit_gate), 'artifacts': [],
        'artifact_refs': [], 'external_input_requests': [], 'runtime_prerequisite_gaps': [],
        'goal_coverage': [{'criterion_id': criterion, 'verdict': 'met',
                           'evidence_ref': ['ev-1'], 'reason': REQUEST}
                          for criterion in work.acceptance],
    })


def _work(**changes):
    return WorkOrder('wo-1', 'task-1', REQUEST,
                     ('Repair artifact set.', 'Preserve outside-scope content.',
                      'Satisfy the repaired content contract.'),
                     'fixture', operation='research', **changes)


class DeliveryRepairScopeTest(unittest.TestCase):
    def test_repair_uses_bounded_gate_instead_of_full_profile_gate(self):
        work = bind_exit_gate(_work(acceptance_scope='delivery_repair',
                                     artifact_contract={'static_audit': {'assigned_baseline_identities': ()}}),
                               POLICY, store=object())
        self.assertEqual(work.expert_exit_gate, DELIVERY_REPAIR_EXIT_GATE)
        self.assertNotEqual(work.expert_exit_gate['id'], POLICY_GATE['id'])
        self.assertTrue(all(item['id'] in ('r1', 'r2', 'r3')
                            for item in work.expert_exit_gate['items']))
        # The ordinary static/dynamic host binds are not attached to this bounded order.
        self.assertEqual(work.artifact_contract, {})

    def test_ordinary_research_keeps_the_full_profile_gate(self):
        work = bind_exit_gate(_work(), POLICY, store=object())
        self.assertEqual(work.expert_exit_gate, POLICY_GATE)
        self.assertEqual(work.acceptance_scope, 'research')

    def test_historical_work_order_defaults_to_research_and_ordinary_gate(self):
        body = {
            'work_order_id': 'wo-old', 'task_id': 'task-1', 'goal': REQUEST,
            'acceptance': [], 'expert_id': 'fixture', 'status': 'pending',
            'attempts': 0, 'parent_delivery': None,
        }
        work = WorkOrder.from_dict(body)
        self.assertEqual(work.acceptance_scope, 'research')
        self.assertEqual(bind_exit_gate(work, POLICY).expert_exit_gate, POLICY_GATE)

    def test_ordinary_research_cannot_pass_while_its_full_gate_is_unresolved(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = EvidenceStore(Path(directory) / 'evidence')
            evidence.put('task-1', 'ev-1', b'evidence', kind='text')
            work = bind_exit_gate(_work(), POLICY, store=object())
            body = Delivery.from_dict({
                **_delivery(work).as_dict(),
                'exit_gate_coverage': _coverage(POLICY_GATE, verdict='unresolved'),
            })
            outcome = gate_delivery(body, work.acceptance, evidence, 'task-1',
                                    object(), expected_work_order_id=work.work_order_id,
                                    work_order=work,
                                    artifacts=({'relative_path': 'artifact.md', 'media_type': 'text/plain',
                                                'artifact_ref': 'ev-1', 'evidence_refs': ['ev-1']},),
                                    static_checks=())
            self.assertEqual(outcome.disposition, PARTIAL)
            self.assertIn('g7', outcome.reason)

    def test_repair_gate_ignores_a_research_g7_and_requires_independent_review(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = EvidenceStore(Path(directory) / 'evidence')
            evidence.put('task-1', 'ev-1', b'repair evidence', kind='text')
            work = bind_exit_gate(_work(acceptance_scope='delivery_repair'), POLICY, store=object())
            delivery = _delivery(work)

            outcome = gate_delivery(delivery, work.acceptance, evidence, 'task-1',
                                    object(), expected_work_order_id=work.work_order_id,
                                    work_order=work,
                                    artifacts=({'relative_path': 'artifact.md', 'media_type': 'text/plain',
                                                'artifact_ref': 'ev-1', 'evidence_refs': ['ev-1']},),
                                    static_checks=())
            self.assertEqual(outcome.disposition, REVIEW_REQUIRED)
            self.assertEqual([row['item_id'] for row in outcome.checks
                              if row['gate_id'] == 'gate-delivery-repair'],
                             ['r1', 'r2', 'r3'])
            self.assertNotIn('g7', {row['item_id'] for row in outcome.checks})

    def test_accepted_repair_cannot_satisfy_ordinary_research_dependency(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            store.create_task(Task('task-1', 'product', REQUEST, 'authorized',
                                    'simulation_only', status='running'))
            store.create_work_order(_work(acceptance_scope='delivery_repair',
                                           status=COMPLETED, attempts=1,
                                           expert_exit_gate=DELIVERY_REPAIR_EXIT_GATE))
            store.append_delivery('del-1001', {
                'delivery_id': 'del-1001', 'work_order_id': 'wo-1',
                'attempt': 1, 'disposition': 'accepted', 'reason': REQUEST,
                'output': {}, 'artifacts': [],
            })
            ordinary = _work()
            repair = _work(acceptance_scope='delivery_repair')

            self.assertIsNone(accepted_dependency(store, 'task-1', 'wo-1'))
            self.assertIsNone(accepted_dependency(
                store, 'task-1', 'wo-1', consumer_acceptance_scope=ordinary.acceptance_scope))
            self.assertIsNotNone(accepted_dependency(
                store, 'task-1', 'wo-1', consumer_acceptance_scope=repair.acceptance_scope))

            # A repair may consume an ordinary research result, but the reverse is forbidden.
            research = replace(_work(), work_order_id='wo-research', status=COMPLETED, attempts=1)
            research = replace(research, acceptance_scope='research')
            store.create_work_order(research)
            store.append_delivery('del-1003', {
                'delivery_id': 'del-1003', 'work_order_id': 'wo-research',
                'attempt': 1, 'disposition': 'accepted', 'reason': REQUEST,
                'output': {}, 'artifacts': [],
            })
            self.assertIsNotNone(accepted_dependency(
                store, 'task-1', 'wo-research', consumer_acceptance_scope=repair.acceptance_scope))


    def test_independent_repair_review_can_complete_without_a_full_research_gate(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            store.create_task(Task('task-1', 'product', REQUEST, 'authorized',
                                    'simulation_only', status='running'))
            source = bind_exit_gate(_work(acceptance_scope='delivery_repair'), POLICY,
                                    store=object())
            source = WorkOrder(
                source.work_order_id, source.task_id, source.goal, source.acceptance,
                source.expert_id, status=WAITING, attempts=1,
                expert_exit_gate=DELIVERY_REPAIR_EXIT_GATE,
                acceptance_scope='delivery_repair', waiting_for='exit_gate_review')
            store.create_work_order(source)
            store.create_work_order(WorkOrder(
                'wo-review', 'task-1', 'bounded repair review', source.acceptance, source.expert_id,
                status=COMPLETED, attempts=1, parent_delivery='del-1001',
                expert_exit_gate=DELIVERY_REPAIR_EXIT_GATE,
                exit_review_for=source.work_order_id, exit_review_attempt=1,
                exit_review_delivery='del-1001'))
            store.append_delivery('del-1001', {
                'delivery_id': 'del-1001', 'work_order_id': 'wo-1', 'attempt': 1,
                'session_id': 'source-session', 'delivery_contract_version': 3,
                'acceptance_items': [{'id': f'c{index}', 'text': text}
                                     for index, text in enumerate(source.acceptance, 1)],
                'disposition': 'review_required', 'reason': 'pending', 'output': {},
                'artifacts': [],
            })
            store.append_delivery('del-1002', {
                'delivery_id': 'del-1002', 'work_order_id': 'wo-review', 'attempt': 1,
                'disposition': 'accepted', 'reason': 'All three bounded repair checks passed.',
                'output': {'exit_gate_coverage': _coverage(DELIVERY_REPAIR_EXIT_GATE),
                           'goal_coverage': [{'criterion_id': row, 'verdict': 'met',
                                              'evidence_ref': ['ev-1'], 'reason': REQUEST}
                                             for row in source.acceptance]},
                'artifacts': [],
            })

            settle_exit_reviews(store, IdSequencer(), 'task-1')

            settled = store.load_work_order('wo-1').record
            self.assertEqual(settled.status, COMPLETED)
            self.assertEqual(settled.acceptance_scope, 'delivery_repair')
            accepted = [row for row in store.list_deliveries_for_work_order('wo-1')
                        if row['disposition'] == 'accepted'][-1]
            self.assertEqual([row['item_id'] for row in accepted.get('review_coverage', [])],
                             ['r1', 'r2', 'r3'])


if __name__ == '__main__':
    unittest.main()


class _MemoryEvidence:
    def __init__(self):
        self.documents = {}

    def put(self, task_id, evidence_id, data, kind='test'):
        self.documents[(task_id, evidence_id)] = data

    def read_bytes(self, task_id, evidence_id):
        return self.documents[(task_id, evidence_id)]

    def exists(self, task_id, evidence_id):
        return (task_id, evidence_id) in self.documents


class DeliveryRepairSourceSnapshotTest(unittest.TestCase):
    SNAPSHOT = {
        'schema': 'delivery-repair-source/v1',
        'source_context_ref': 'input-context',
        'mode': 'byte-identical',
        'artifacts': [
            {'relative_path': 'analysis_report.md', 'source_artifact_ref': 'input-source-report'},
            {'relative_path': 'coverage_matrix.csv', 'source_artifact_ref': 'input-source-matrix'},
        ],
    }

    def test_bind_exit_gate_retains_the_host_source_snapshot_for_repair(self):
        work = _work(acceptance_scope='delivery_repair',
                     artifact_contract={'static_audit': {'assigned_baseline_identities': ()},
                                        'delivery_repair_source': self.SNAPSHOT})
        bound = bind_exit_gate(work, POLICY, store=object())

        self.assertEqual(bound.expert_exit_gate, DELIVERY_REPAIR_EXIT_GATE)
        self.assertEqual(bound.artifact_contract, {'delivery_repair_source': self.SNAPSHOT})

    def test_machine_check_compares_exact_host_bytes_before_review(self):
        evidence = _MemoryEvidence()
        evidence.put('task-1', 'input-source-report', b'unchanged report')
        evidence.put('task-1', 'input-source-matrix', b'unchanged matrix')
        evidence.put('task-1', 'submit-report', b'unchanged report')
        evidence.put('task-1', 'submit-matrix', b'unchanged matrix')
        work = _work(acceptance_scope='delivery_repair',
                     artifact_contract={'delivery_repair_source': self.SNAPSHOT})
        artifacts = (
            {'relative_path': 'analysis_report.md', 'artifact_ref': 'submit-report'},
            {'relative_path': 'coverage_matrix.csv', 'artifact_ref': 'submit-matrix'},
        )

        checks = machine_gate_checks(work, artifacts, evidence, 'task-1')

        self.assertEqual([row['item_id'] for row in checks], [
            'source.path_set',
            'source.byte_equality:analysis_report.md',
            'source.byte_equality:coverage_matrix.csv',
        ])
        self.assertTrue(all(row['verdict'] == 'met' for row in checks))

    def test_machine_check_rejects_modified_bytes_and_invented_paths(self):
        evidence = _MemoryEvidence()
        evidence.put('task-1', 'input-source-report', b'unchanged report')
        evidence.put('task-1', 'input-source-matrix', b'unchanged matrix')
        evidence.put('task-1', 'submit-report', b'modified report')
        work = _work(acceptance_scope='delivery_repair',
                     artifact_contract={'delivery_repair_source': self.SNAPSHOT})
        artifacts = (
            {'relative_path': 'analysis_report.md', 'artifact_ref': 'submit-report'},
            {'relative_path': 'invented.md', 'artifact_ref': 'submit-report'},
        )

        checks = machine_gate_checks(work, artifacts, evidence, 'task-1')
        item = {row['item_id']: row for row in checks}

        self.assertEqual(item['source.path_set']['verdict'], 'unmet')
        self.assertIn('missing paths', item['source.path_set']['reason'])
        self.assertIn('invented paths', item['source.path_set']['reason'])
        self.assertEqual(item['source.byte_equality:analysis_report.md']['verdict'], 'unmet')
        self.assertEqual(item['source.byte_equality:coverage_matrix.csv']['verdict'], 'unmet')

    def test_declared_artifact_change_is_excluded_from_host_byte_equality(self):
        evidence = _MemoryEvidence()
        evidence.put('task-1', 'input-source-report', b'original report')
        evidence.put('task-1', 'input-source-matrix', b'unchanged matrix')
        evidence.put('task-1', 'submit-report', b'allowed repaired report')
        evidence.put('task-1', 'submit-matrix', b'unchanged matrix')
        config = {
            **self.SNAPSHOT,
            'mode': 'bounded-repair',
            'allowed_artifact_changes': ['analysis_report.md'],
        }
        work = _work(acceptance_scope='delivery_repair',
                     artifact_contract={'delivery_repair_source': config})
        artifacts = (
            {'relative_path': 'analysis_report.md', 'artifact_ref': 'submit-report'},
            {'relative_path': 'coverage_matrix.csv', 'artifact_ref': 'submit-matrix'},
        )

        checks = machine_gate_checks(work, artifacts, evidence, 'task-1')
        item = {row['item_id']: row for row in checks}

        self.assertEqual(sorted(item), [
            'source.byte_equality:coverage_matrix.csv',
            'source.declared_change:analysis_report.md',
            'source.path_set',
        ])
        self.assertTrue(all(row['verdict'] == 'met' for row in checks))
        self.assertIn('independent r3 review', item[
            'source.declared_change:analysis_report.md']['reason'])

    def test_allowed_change_must_be_declared_and_supported_by_the_source_mode(self):
        for config in (
            {**self.SNAPSHOT, 'allowed_artifact_changes': ['coverage_matrix.csv']},
            {**self.SNAPSHOT, 'mode': 'bounded-repair',
             'allowed_artifact_changes': ['not-in-source.md']},
        ):
            work = _work(acceptance_scope='delivery_repair',
                         artifact_contract={'delivery_repair_source': config})
            checks = machine_gate_checks(work, (), _MemoryEvidence(), 'task-1')
            self.assertEqual(checks[0]['item_id'], 'source.contract')
            self.assertEqual(checks[0]['verdict'], 'unmet')
