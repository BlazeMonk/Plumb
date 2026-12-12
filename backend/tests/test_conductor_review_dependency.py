import tempfile
import unittest
from pathlib import Path

from plumb.contracts.plan import ProposedWorkOrder
from plumb.kernel.records import Task, WorkOrder
from plumb.kernel.store import KernelStore
from plumb.persistence.repository import Repository
from plumb.workflow.conductor.gate import ACCEPTED, REJECTED, ProposalVerdict, gate_dependencies


class ConductorReviewDependencyTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.store = KernelStore(Repository(root / 'store.db'))
        self.store.create_task(Task('task', 'product', 'source work', 'authorized',
                                    'simulation_only', status='running'))
        self.store.create_work_order(WorkOrder(
            'wo-source', 'task', 'source work', ('source criterion',), 'extractor',
            status='completed', attempts=1,
        ))
        self.store.create_work_order(WorkOrder(
            'wo-review', 'task', 'independent review', ('source criterion',), 'extractor',
            status='completed', attempts=1, parent_delivery='del-source',
            exit_review_for='wo-source', exit_review_attempt=1,
            exit_review_delivery='del-source',
        ))

    def tearDown(self):
        self.temp.cleanup()

    def test_review_dependency_is_normalised_to_original_research_work(self):
        proposal = ProposedWorkOrder(
            'Consume accepted extraction', 'api_extractor', 1, ('build the interface inventory',),
            operation='research', purpose='static', depends_on=('wo-review',),
            material_requirements=(), production_kind='analysis',
        )
        verdict = gate_dependencies(
            self.store, 'task', [ProposalVerdict(proposal, ACCEPTED, 'admitted')])
        self.assertEqual(verdict[0].disposition, ACCEPTED, verdict[0].reason)
        self.assertEqual(verdict[0].proposal.depends_on, ('wo-source',))

    def test_duplicate_dependencies_are_normalised_without_protocol_repair(self):
        proposal = ProposedWorkOrder(
            'Consume accepted extraction twice', 'api_extractor', 1, ('build the interface inventory',),
            operation='research', purpose='static', depends_on=('wo-source', 'wo-source'),
            material_requirements=(), production_kind='analysis',
        )
        verdict = gate_dependencies(
            self.store, 'task', [ProposalVerdict(proposal, ACCEPTED, 'admitted')])
        self.assertEqual(verdict[0].disposition, ACCEPTED, verdict[0].reason)
        self.assertEqual(verdict[0].proposal.depends_on, ('wo-source',))


    def test_broken_review_pointer_is_rejected_without_rewriting_dependencies(self):
        self.store.create_work_order(WorkOrder(
            'wo-bad-review', 'task', 'independent review', (), 'extractor',
            status='completed', attempts=1, parent_delivery='del-missing',
            exit_review_for='wo-missing', exit_review_attempt=1,
            exit_review_delivery='del-missing',
        ))
        proposal = ProposedWorkOrder(
            'Consume an unavailable source', 'api_extractor', 1, ('build evidence journey',),
            operation='research', purpose='static', depends_on=('wo-bad-review',),
            material_requirements=(), production_kind='analysis',
        )
        verdict = gate_dependencies(
            self.store, 'task', [ProposalVerdict(proposal, ACCEPTED, 'admitted')])
        self.assertEqual(verdict[0].disposition, REJECTED)
        self.assertEqual(verdict[0].field, 'depends_on')
        self.assertIn('missing original research work order wo-missing', verdict[0].reason)


if __name__ == '__main__':
    unittest.main()
