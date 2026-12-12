"""Takeover must read lease fields from the Session record itself."""

from contextlib import contextmanager
from pathlib import Path
import tempfile
import unittest

from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.store import KernelStore
from plumb.persistence.repository import Repository
from plumb.service import recovery


class FakeSessionRuntime:
    def __init__(self, evidence, task_id, session_id):
        self.task_id = task_id
        self.session_id = session_id
        self.read_values = {
            'result': None,
            'registered': {'protocol': 'codex-handshake/v1'},
            'spawned': None,
        }
        self.legacy_expired = None

    @contextmanager
    def lock(self):
        yield

    def read(self, name):
        return self.read_values.get(name)

    def cleanup_receipt(self, *, legacy_expired=False):
        self.legacy_expired = legacy_expired
        return {'cleanup_confirmed': False}


class RecoverySessionLegacyLeaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._temp = tempfile.TemporaryDirectory()
        cls.temp = Path(cls._temp.name)

    @classmethod
    def tearDownClass(cls):
        cls._temp.cleanup()

    def test_takeover_uses_session_record_lease_field(self):
        root = self.temp / self.id()
        root.mkdir(parents=True)
        store = KernelStore(Repository(root / 'store.db'))
        store.create_task(Task('task-1', 'product-1', 'continue research', 'authorized',
                               'simulation', status='running'))
        store.create_work_order(WorkOrder('wo-1', 'task-1', 'audit class', (),
                                         'dynamic_prober'))
        store.create_session(Session('sess-1', 'wo-1', 'task-1', 'expert',
                                     lease_expires_at=10))
        original = recovery.SessionRuntime
        recovery.SessionRuntime = FakeSessionRuntime
        try:
            runtime_holder = {}
            def factory(evidence, task_id, session_id):
                runtime = FakeSessionRuntime(evidence, task_id, session_id)
                runtime_holder[session_id] = runtime
                return runtime

            recovery.SessionRuntime = factory
            receipt = recovery._recover_session(
                store, object(), store.load_session('sess-1').record,
                {'cleanup_confirmed': True}, metering=False, max_attempts=3, now=20,
            )
        finally:
            recovery.SessionRuntime = original

        self.assertFalse(receipt['cleanup_confirmed'])
        self.assertTrue(runtime_holder['sess-1'].legacy_expired)


if __name__ == '__main__':
    unittest.main()
