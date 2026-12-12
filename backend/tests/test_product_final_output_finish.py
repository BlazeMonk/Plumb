import tempfile
import unittest
from pathlib import Path

import plumb.workflow.dag_engine as dag_engine
from plumb.kernel import statuses
from plumb.kernel.ids import IdSequencer
from plumb.kernel.product_final_output import ProductFinalOutputError
from plumb.kernel.records import Task
from plumb.kernel.store import KernelStore
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.workflow.conductor.plan_results import work_results
from report_closure_test_support import seed_exact_report_review, seed_report_author


class ProductFinalOutputFinishTest(unittest.TestCase):
    def setUp(self):
        root = Path(tempfile.mkdtemp())
        self.evidence = EvidenceStore(root / 'evidence')
        self.store = KernelStore(Repository(root / 'plumb.db'))
        self.store.create_task(Task(
            'task-1', 'product-a', 'objective', 'authorized', 'simulation',
            read_roots=(), status=statuses.RUNNING))
        self.store.append_event('evt-1', {
            'task_id': 'task-1', 'kind': 'product_research_registered',
            'manifest': {'artifacts': (), 'inputs': ()},
            'max_cycles': 1, 'regime': 'DAG', 'simulation': True,
        })
        self.store.append_event('evt-2', {
            'task_id': 'task-1', 'kind': 'plan', 'session_id': 'lead-1',
            'stop_recommendation': True, 'rejected': False,
        })
        self.ids = IdSequencer()
        self.ids.seed('evt', 2)
        self.cleanup = {'status': 'absent', 'cleanup_confirmed': True, 'open_items': []}

    def test_finish_persists_a_successful_projection_state(self):
        author = seed_report_author(self.store, self.evidence, self.ids, 'task-1')
        seed_exact_report_review(self.store, self.ids, author)
        self.store.append_event(self.ids.mint('evt'), {'task_id': 'task-1', 'kind': 'plan',
            'stop_recommendation': True, 'rejected': False,
            'work_results': work_results(self.store, 'task-1')})
        dag_engine.publish_dag_final_outputs(
            store=self.store, evidence=self.evidence, ids=self.ids,
            task_id='task-1', cleanup=self.cleanup,
        )
        dag_engine.settle_terminal_task_status(self.store, self.ids, 'task-1')
        self.assertEqual(self.store.load_task('task-1').record.status, statuses.COMPLETED)
        event = self.store.list_events('task-1', kinds=('product_final_output',))[-1]
        self.assertEqual(event['status'], 'published')
        self.assertEqual(event['reason'], '')
        self.assertEqual(event['result']['finding_count'], 0)

    def test_finish_persists_a_failed_projection_instead_of_losing_the_result(self):
        original = dag_engine.publish_final_product_outputs

        def raise_failure(*, store, task_id):
            raise ProductFinalOutputError('projection conflict')

        dag_engine.publish_final_product_outputs = raise_failure
        try:
            dag_engine.publish_dag_final_outputs(
                store=self.store, evidence=self.evidence, ids=self.ids,
                task_id='task-1', cleanup=self.cleanup,
            )
            dag_engine.settle_terminal_task_status(self.store, self.ids, 'task-1')
        finally:
            dag_engine.publish_final_product_outputs = original
        self.assertEqual(self.store.load_task('task-1').record.status, statuses.BLOCKED)
        event = self.store.list_events('task-1', kinds=('product_final_output',))[-1]
        self.assertEqual(event['status'], 'failed')
        self.assertEqual(event['reason'], 'projection conflict')
        report = dag_engine.read_dag_research(
            store=self.store, evidence=self.evidence, task_id='task-1',
        )
        self.assertEqual(report['final_output']['status'], 'failed')
        self.assertIn('Final output publication failed: projection conflict',
                      report['open_items'])


if __name__ == '__main__':
    unittest.main()
