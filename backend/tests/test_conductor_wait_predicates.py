import tempfile
import unittest
from pathlib import Path

from plumb.kernel.records import Task, WorkOrder
from plumb.kernel.statuses import BLOCKED, WAITING
from plumb.kernel.store import KernelStore
from plumb.persistence.repository import Repository
from plumb.workflow.conductor.goal import active_wait_reasons


class ActiveWaitReasonsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = KernelStore(Repository(Path(self.temp.name) / 'store.db'))
        self.store.create_task(Task(
            'task', 'product', 'dynamic verification', 'authorized', 'simulation_only',
            status='running'))

    def tearDown(self):
        self.temp.cleanup()

    def test_blocked_work_keeps_its_reason_without_a_replacement(self):
        self.store.create_work_order(WorkOrder(
            'wo-old', 'task', 'dynamic verification', ('verify both candidates',),
            'dynamic_prober', status=BLOCKED, waiting_for='format_blocked',
            wait_reason='legacy protocol correction failed'))

        self.assertEqual(active_wait_reasons(self.store, 'task'),
                         ['legacy protocol correction failed'])

    def test_explicit_replacement_suppresses_the_source_wait_reason(self):
        self.store.create_work_order(WorkOrder(
            'wo-old', 'task', 'dynamic verification', ('verify both candidates',),
            'dynamic_prober', status=BLOCKED, waiting_for='format_blocked',
            wait_reason='legacy protocol correction failed'))
        self.store.create_work_order(WorkOrder(
            'wo-current', 'task', 'dynamic verification', ('verify both candidates',),
            'dynamic_prober', status=WAITING, waiting_for='external_input',
            wait_reason='need a live same-stack route', replacement_of='wo-old'))

        self.assertEqual(active_wait_reasons(self.store, 'task'),
                         ['need a live same-stack route'])

    def test_a_replacement_chain_suppresses_every_superseded_ancestor(self):
        self.store.create_work_order(WorkOrder(
            'wo-original', 'task', 'dynamic verification', ('verify both candidates',),
            'dynamic_prober', status=BLOCKED, waiting_for='format_blocked',
            wait_reason='original protocol correction failed'))
        self.store.create_work_order(WorkOrder(
            'wo-interim', 'task', 'dynamic verification', ('verify both candidates',),
            'dynamic_prober', status=BLOCKED, waiting_for='format_blocked',
            wait_reason='interim protocol correction failed', replacement_of='wo-original'))
        self.store.create_work_order(WorkOrder(
            'wo-current', 'task', 'dynamic verification', ('verify both candidates',),
            'dynamic_prober', status=WAITING, waiting_for='external_input',
            wait_reason='need an authoritative route mapping',
            replacement_of='wo-interim'))

        self.assertEqual(active_wait_reasons(self.store, 'task'),
                         ['need an authoritative route mapping'])


if __name__ == '__main__':
    unittest.main()
