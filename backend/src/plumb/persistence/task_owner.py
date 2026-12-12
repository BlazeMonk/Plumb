"""One scheduling writer per Task, including synchronous manual entry points."""

from contextlib import contextmanager
from threading import local

from plumb.persistence.session_runtime import execution_lock

_ownership = local()


@contextmanager
def task_owner(store, task_id):
    path = store.sessions_root / '.dispatch' / f'{task_id}.lock'
    key = str(path.resolve())
    owned = getattr(_ownership, 'tasks', set())
    if key in owned:
        yield
        return
    # Reentrancy belongs to this thread, never to a process-wide Task flag: a tool
    # callback or a second API thread cannot become a second scheduling writer.
    with execution_lock(path):
        _ownership.tasks = owned | {key}
        try:
            yield
        finally:
            _ownership.tasks = owned
