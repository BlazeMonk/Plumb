"""Settle one claimed attempt without turning a recorded transport fault into task cancellation."""

import gzip
import re
import sqlite3
from threading import Lock
import traceback

from plumb.executor.base import ExecutorError
from plumb.kernel import gates, statuses
from plumb.kernel.format_recovery import archive_final
from plumb.persistence.session_runtime import RuntimeBusy, SessionRuntime
from plumb.persistence.write_gate import RepositoryBusy

INTERNAL_PRESTART_CIRCUIT_BREAKER_THRESHOLD = 3
_DYNAMIC_ID_TOKEN = re.compile(r'\b(?:sess|wo|agent|del|lab|evt|dec|task)-\d+\b')


class CoordinatorCircuitBreakerError(RuntimeError):
    """Raised when repeated identical internal pre-start errors trip the per-task circuit breaker."""

    def __init__(self, message, *, fingerprint, count, original_type):
        super().__init__(message)
        self.fingerprint = fingerprint
        self.count = count
        self.original_type = original_type


def _is_storage_or_shared_state_error(error: BaseException) -> bool:
    seen = set()
    current = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, (sqlite3.Error, RepositoryBusy, RuntimeBusy, MemoryError, OSError)):
            return True
        current = current.__cause__ or current.__context__
    return False


def _has_uncleaned_session_lab_ops(store, task_id: str, session_id: str) -> bool:
    repo = getattr(store, '_repo', None)
    if repo is None:
        return False
    try:
        rows = repo.list_collection('lab_operations', task_id=task_id)
    except Exception:
        return True
    for _, body, _ in rows:
        if (isinstance(body, dict)
                and body.get('session_id') == session_id
                and body.get('cleanup_confirmed') is False):
            return True
    return False


def persist_traceback_blob(evidence, task_id: str, session_id: str, error: BaseException) -> str | None:
    if evidence is None or not task_id or not session_id:
        return None
    try:
        rendered = ''.join(traceback.format_exception(type(error), error, error.__traceback__))
        ref = f'{session_id}-traceback'
        if not evidence.exists(task_id, ref):
            evidence.put(task_id, ref, rendered.encode('utf-8', errors='replace'),
                         kind='session_traceback')
        return ref
    except Exception:
        return None


def _error_fingerprint(phase: str, error: BaseException) -> tuple[str, str, str]:
    normalized = _DYNAMIC_ID_TOKEN.sub('<id>', str(error or '').strip())[:160]
    return (phase, type(error).__name__, normalized)


def _record_prestart_streak(kernel, task_id: str, fingerprint: tuple[str, str, str]) -> int:
    lock = getattr(kernel, '_internal_error_lock', None)
    if lock is None:
        lock = kernel._internal_error_lock = Lock()
        kernel._internal_error_streaks = {}
    with lock:
        prev = kernel._internal_error_streaks.get(task_id)
        if prev is not None and prev[0] == fingerprint:
            count = prev[1] + 1
        else:
            count = 1
        kernel._internal_error_streaks[task_id] = (fingerprint, count)
        return count


def _reset_prestart_streak(kernel, task_id: str) -> None:
    lock = getattr(kernel, '_internal_error_lock', None)
    streaks = getattr(kernel, '_internal_error_streaks', None)
    if lock is not None and streaks is not None:
        with lock:
            streaks.pop(task_id, None)


class CompletedSessionWriteBusy(RepositoryBusy):
    """Carry completed observations across a failed post-execution write admission."""

    def __init__(self, error, result, elapsed):
        super().__init__(str(error))
        self.result = result
        self.elapsed = elapsed


def archive_result(kernel, request, session_id, result, elapsed, *, raw_stdout=None,
                   diagnostics=None, cleanup_confirmed=True):
    archive_final(kernel._evidence, kernel._store.load_session(session_id).record, result)
    archive_id = f'{session_id}-events'
    raw = '\n'.join(result.raw_events) if raw_stdout is None else raw_stdout
    kernel._evidence.put(request.task_id, archive_id, gzip.compress(raw.encode('utf-8'), mtime=0),
                         kind='session_events_gzip')
    if request.publish_runtime is not None:
        request.publish_runtime({
            'phase': 'result', 'usage': result.usage.as_dict(), 'elapsed_s': elapsed,
            'stop_reason': result.stop_reason, 'output_error': result.output_error,
            'event_archive': archive_id, 'cleanup_confirmed': cleanup_confirmed,
            **({'finalization_diagnostics': result.finalization_diagnostics}
               if result.finalization_diagnostics is not None else {}),
            **({'usage_diagnostics': result.usage_diagnostics}
               if result.usage_diagnostics is not None else {}),
            **({'execution_error': diagnostics} if diagnostics else {})})


def archive_completed_session(kernel, request, session_id, result, elapsed):
    from plumb.kernel.agents import bind_runtime
    from plumb.kernel.author_patch import compose_author_patch

    try:
        # Preserve the successful protocol result before a metadata write can contend.
        kernel._archive_result(request, session_id, result, elapsed)
        bind_runtime(kernel._store, session_id,
                     {'thread_id': result.thread_id, 'turn_id': result.turn_id})
        return compose_author_patch(kernel._store, kernel._evidence,
                                    kernel._store.load_session(session_id).record, result)
    except RepositoryBusy as error:
        raise CompletedSessionWriteBusy(error, result, elapsed) from error


def commit_completed_session(kernel, work_order, session, result, elapsed):
    try:
        return kernel._commit_delivery(work_order, session, result, elapsed).disposition
    except RepositoryBusy as error:
        raise CompletedSessionWriteBusy(error, result, elapsed) from error


def _record_busy(kernel, task_id, session_id, error):
    current = kernel._store.load_session(session_id).record
    if current.status != statuses.SESSION_RUNNING:
        return
    runtime = SessionRuntime(kernel._evidence, task_id, session_id)
    failure = ExecutorError(str(error),
        cleanup_confirmed=runtime.cleanup_receipt()['cleanup_confirmed'],
        diagnostics={'error_kind': 'repository_busy', 'source': 'session_completion'})
    completed = isinstance(error, CompletedSessionWriteBusy)
    # ExecutorError deliberately marks transport observations incomplete. A finished
    # executor's result must retain its actual completeness and elapsed time instead.
    kernel._record_executor_error(task_id, session_id, failure,
        error.elapsed if completed else None,
        completed_result=error.result if completed else None)


def execute_claimed(kernel, work_order, report, task_id, session, policy):
    session_id = session.record.session_id
    try:
        disposition = kernel._execute_locked(work_order, report, task_id, session, policy)
        _reset_prestart_streak(kernel, task_id)
        return disposition
    except ExecutorError as error:
        if kernel._store._repo.load('session_accounting', session_id) is None:
            kernel._record_executor_error(task_id, session_id, error, None)
        # Transport faults are already durable work outcomes. Raising here would turn
        # one isolated failure into the coordinator's cancellation of every sibling.
        return gates.BLOCKED
    except RepositoryBusy as error:
        _record_busy(kernel, task_id, session_id, error)
        # Once the failure is recorded, keep this attempt isolated from its siblings.
        # A second persistence failure must still propagate; no completion is invented.
        return gates.BLOCKED
    except RuntimeBusy:
        # Another active owner holds this session's execution lock; NEVER write not_started
        # or mutate its session status.
        raise
    except Exception as error:
        runtime = SessionRuntime(kernel._evidence, task_id, session_id)
        try:
            uncleaned_lab = _has_uncleaned_session_lab_ops(kernel._store, task_id, session_id)
            process_started = bool(uncleaned_lab or runtime.read('spawned') or runtime._process_groups())
            registered = runtime.read('registered') is not None
        except Exception:
            uncleaned_lab = True
            process_started = True
            registered = True
        phase = ('execution' if process_started
                 else 'pre_start' if registered
                 else 'preparation')
        tb_ref = persist_traceback_blob(kernel._evidence, task_id, session_id, error)
        cleanup_confirmed = False
        recorded_ok = False
        try:
            if not process_started:
                runtime.record_not_started(
                    phase=phase,
                    reason=str(error),
                    error_kind='internal_prestart_error',
                    exception_type=type(error).__name__,
                    traceback_ref=tb_ref,
                )
            receipt = runtime.cleanup_receipt()
            cleanup_confirmed = bool(receipt.get('cleanup_confirmed')) and not uncleaned_lab
            current = kernel._store.load_session(session_id).record
            if current.status == statuses.SESSION_RUNNING:
                diagnostics = {
                    'error_kind': 'internal_prestart_error' if not process_started else 'internal_execution_error',
                    'phase': phase,
                    'process_started': process_started,
                    'turn_start_attempted': False if not process_started else None,
                    'exception_type': type(error).__name__,
                    **({'traceback_ref': tb_ref} if tb_ref else {}),
                }
                failure = ExecutorError(
                    str(error),
                    cleanup_confirmed=cleanup_confirmed,
                    diagnostics=diagnostics,
                )
                kernel._record_executor_error(
                    task_id,
                    session_id,
                    failure,
                    0.0 if not process_started else None,
                    unstarted=not process_started,
                )
            recorded_ok = True
        except Exception:
            # Never mask the root exception with a secondary persistence or evidence error;
            # because recording failed, this error cannot be isolated and must escalate.
            recorded_ok = False

        if (recorded_ok
                and not process_started
                and cleanup_confirmed
                and not _is_storage_or_shared_state_error(error)):
            fingerprint = _error_fingerprint(phase, error)
            streak = _record_prestart_streak(kernel, task_id, fingerprint)
            if streak < INTERNAL_PRESTART_CIRCUIT_BREAKER_THRESHOLD:
                return gates.BLOCKED
            _reset_prestart_streak(kernel, task_id)
            raise CoordinatorCircuitBreakerError(
                f'Isolated internal pre-start error repeated {streak} consecutive times '
                f'({type(error).__name__} in {phase}): {error}',
                fingerprint=fingerprint,
                count=streak,
                original_type=type(error).__name__,
            ) from error
        raise
