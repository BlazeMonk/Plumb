"""Explicit takeover may safely retry an interrupted, tool-free Lead result."""
from pathlib import Path
import tempfile
import unittest

from plumb.executor.base import ExecutorError
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.runtime_failures import retryable_startup
from plumb.kernel.runtime_failures import retry_state
from plumb.kernel.runtime_recovery import recover_startup_failures
from plumb.kernel.store import KernelStore
from plumb.persistence.repository import Repository


class RuntimeRecoveryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._temp = tempfile.TemporaryDirectory()
        cls.temp = Path(cls._temp.name)

    @classmethod
    def tearDownClass(cls):
        cls._temp.cleanup()

    def test_external_state_backfill_timeout_is_retryable_startup(self):
        error = ExecutorError(
            'Codex app-server failed during initialize: Codex app-server closed before the '
            'requested operation completed: failed to initialize sqlite state runtime under '
            '/tmp/state: timed out waiting for state db backfill after 30s',
            diagnostics={'phase': 'initialize', 'turn_start_attempted': False,
                        'error_kind': 'executor_error', 'retryable_startup': False})
        self.assertTrue(retryable_startup(error))
        self.assertFalse(retryable_startup(
            ExecutorError('failed to initialize sqlite state runtime after a model turn',
                          diagnostics={'phase': 'initialize', 'turn_start_attempted': True,
                                       'error_kind': 'executor_error'})))

    def test_historical_cleanup_confirmed_state_backfill_failure_is_rearmed(self):
        store = self.historical_failure()
        recover_startup_failures(store, object(), 'task-1', 100)
        work = store.load_work_order('wo-1').record
        state = retry_state(store, 'task-1', work)
        self.assertEqual(work.status, 'pending')
        self.assertEqual(work.waiting_for, 'startup_retry')
        self.assertEqual(state['retry_at'], 100)
        self.assertTrue(state['retryable_startup'])

    def historical_failure(self, **changes):
        root = Path(tempfile.mkdtemp(dir=self.temp, prefix='backfill-'))
        store = KernelStore(Repository(root / 'store.db'))
        store.create_task(Task(
            'task-1', 'product-1', 'continue research', 'authorized', 'simulation',
            status='running'))
        store.create_work_order(WorkOrder(
            'wo-1', 'task-1', 'audit class', ('deliver report',), 'vuln_crypto_misuse',
            status='blocked', attempts=2,
            wait_reason='Codex app-server failed during initialize'))
        store.create_session(Session('sess-1', 'wo-1', 'task-1', 'expert'))
        reason = ('Codex app-server failed during initialize: Codex app-server closed before '
                  'the requested operation completed: failed to initialize sqlite state '
                  'runtime under /tmp/state: timed out waiting for state db backfill')
        failure = {
            'task_id': 'task-1', 'session_id': 'sess-1', 'work_order_id': 'wo-1',
            'expert_id': 'vuln_crypto_misuse', 'attempt': 2, 'scope_key': 'work:wo-1',
            'phase': 'initialize', 'turn_start_attempted': False, 'prior_error': None,
            'error_kind': 'executor_error', 'reason': reason, 'cleanup_confirmed': True,
            'retryable_startup': False, 'startup_failures': 0,
            'max_starting_attempts': 3, 'retry_at': None, 'created_at': 10,
            'recovery_sessions': [], 'resolved': False,
        }
        failure.update(changes)
        store._repo.save('runtime_failures', 'sess-1', failure, 0)
        store._repo.save('runtime_retry_state', 'work:wo-1', failure, 0)
        return store

    def assert_historical_failure_stays_blocked(self, **changes):
        store = self.historical_failure(**changes)
        original = store._repo.load('runtime_failures', 'sess-1')
        recover_startup_failures(store, object(), 'task-1', 100)
        work = store.load_work_order('wo-1').record
        state = retry_state(store, 'task-1', work)
        self.assertEqual((work.status, work.attempts), ('blocked', 2))
        self.assertIsNone(state['retry_at'])
        self.assertFalse(state['retryable_startup'])
        self.assertEqual(store._repo.load('runtime_failures', 'sess-1'), original)
        self.assertEqual(store.list_events('task-1', kinds=('runtime_retry_rearmed',)), [])

    def test_historical_backfill_after_a_model_turn_is_not_rearmed(self):
        self.assert_historical_failure_stays_blocked(turn_start_attempted=True)

    def test_unrelated_or_incomplete_initialize_message_is_not_backfill_recovery(self):
        for reason in ('Codex app-server initialize failed.',
                       'failed to initialize sqlite state runtime with another cause',
                       'timed out waiting for state db backfill without the initialization receipt'):
            with self.subTest(reason=reason):
                self.assert_historical_failure_stays_blocked(reason=reason)

    def test_historical_backfill_without_confirmed_cleanup_is_not_rearmed(self):
        for cleanup in (False, None):
            with self.subTest(cleanup=cleanup):
                self.assert_historical_failure_stays_blocked(cleanup_confirmed=cleanup)

    def test_historical_backfill_in_another_phase_is_not_rearmed(self):
        self.assert_historical_failure_stays_blocked(phase='turn/stream')

    def test_historical_backfill_can_use_explicit_takeover_cleanup_confirmation(self):
        store = self.historical_failure(cleanup_confirmed=False, recovery_cleanup_confirmed=True)
        original = store._repo.load('runtime_failures', 'sess-1')
        recover_startup_failures(store, object(), 'task-1', 100)
        work = store.load_work_order('wo-1').record
        self.assertEqual((work.status, work.attempts), ('pending', 2))
        self.assertEqual(retry_state(store, 'task-1', work)['retry_at'], 100)
        self.assertEqual(store._repo.load('runtime_failures', 'sess-1'), original)

    def test_confirmed_failed_lead_result_is_rearmed_after_takeover(self):
        root = self.temp / self.id()
        root.mkdir(parents=True)
        store = KernelStore(Repository(root / 'store.db'))
        store.create_task(Task(
            'task-1', 'product-1', 'continue research', 'authorized', 'simulation',
            status='running'))
        store.create_session(Session('lead-1', 'lead-1', 'task-1', 'lead'))
        failure = {
            'task_id': 'task-1', 'session_id': 'lead-1', 'work_order_id': None,
            'expert_id': 'conductor', 'attempt': None, 'scope_key': 'lead:task-1',
            'phase': 'result', 'turn_start_attempted': True, 'prior_error': None,
            'error_kind': 'executor_error', 'reason': 'Codex app-server result transport failed.',
            'cleanup_confirmed': True, 'retryable_startup': False, 'startup_failures': 0,
            'max_starting_attempts': 3, 'retry_at': None, 'created_at': 10,
            'recovery_sessions': [], 'resolved': False,
        }
        store._repo.save('runtime_failures', 'lead-1', failure, 0)
        store._repo.save('runtime_retry_state', 'lead:task-1', failure, 0)
        recover_startup_failures(store, object(), 'task-1', 100)
        state = retry_state(store, 'task-1')
        self.assertFalse(state['resolved'])
        self.assertEqual(state['retry_at'], 100)
        self.assertEqual(state['active_session_id'], None)
        self.assertEqual(state['startup_failures'], 0)
        self.assertTrue(state['retryable_startup'])


if __name__ == '__main__':
    unittest.main()
