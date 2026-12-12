"""Repository admission failures must not escalate a single session to the whole task."""

from types import SimpleNamespace
from unittest.mock import Mock, patch

from plumb.executor.base import ExecutorError
from plumb.kernel import gates, statuses
from plumb.kernel.loop import KernelLoop
from plumb.persistence.write_gate import RepositoryBusy, WRITE_WAIT_SECONDS


def test_write_admission_allows_large_database_settlements():
    assert WRITE_WAIT_SECONDS >= 30


def test_session_repository_busy_is_recorded_without_raising():
    loop = KernelLoop.__new__(KernelLoop)
    loop._store = Mock()
    loop._store._repo.load.return_value = None
    loop._store.load_session.return_value = SimpleNamespace(
        record=SimpleNamespace(status=statuses.SESSION_RUNNING)
    )
    loop._evidence = Mock()
    loop._record_executor_error = Mock()

    session = Mock()
    session.record.session_id = 'sess-repository-busy'
    session.record.task_id = 'task-repository-busy'
    runtime = Mock()
    runtime.cleanup_receipt.return_value = {'cleanup_confirmed': True}

    work_order, report, policy = Mock(), Mock(), Mock()
    with patch('plumb.kernel.attempt_execution.SessionRuntime', return_value=runtime), \
         patch.object(loop, '_execute_locked',
                     side_effect=RepositoryBusy('Repository write lock remained busy')):
        result = loop._execute_claimed(work_order, report, 'task-repository-busy',
                                        session, policy)

    assert result == gates.BLOCKED
    recorded = loop._record_executor_error.call_args.args[2]
    assert isinstance(recorded, ExecutorError)
    assert recorded.cleanup_confirmed is True
    assert recorded.diagnostics == {
        'error_kind': 'repository_busy', 'source': 'session_completion'
    }
