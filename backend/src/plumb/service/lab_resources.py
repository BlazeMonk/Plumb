"""Local ownership of SSH resources; ordinary contention waits without failing work."""

import base64
import fcntl
import json
import os
import time
from contextlib import contextmanager
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class LabCallContext:
    task_id: str
    work_order_id: str | None = None
    agent_id: str | None = None
    session_id: str | None = None
    resource_held: bool = False
    resource_lock: str | None = None

    def ownership(self):
        return {name: getattr(self, name) for name in
                ('task_id', 'work_order_id', 'agent_id', 'session_id')}

    def held(self, *, exclusive=True):
        return replace(self, resource_held=True,
                       resource_lock='exclusive' if exclusive else 'shared')


@contextmanager
def node_resource(store, node, *, exclusive, cancelled=None, on_wait=None):
    # Aliases of one configured host must contend for the same service, including across Tasks.
    key = base64.urlsafe_b64encode(json.dumps([node.host, node.port]).encode()).decode()
    parts = [key[index:index + 100] for index in range(0, len(key), 100)]
    path = (store.sessions_root / '.lab-resources').joinpath(*parts).with_suffix('.lock')
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        _acquire(descriptor, exclusive, cancelled, on_wait)
        yield
    finally:
        os.close(descriptor)


def _acquire(descriptor, exclusive, cancelled, on_wait):
    mode = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
    announced = False
    while True:
        if cancelled and cancelled():
            raise InterruptedError('Cancelled while waiting for the laboratory resource.')
        try:
            fcntl.flock(descriptor, mode | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            if not announced and on_wait:
                on_wait()
            announced = True
            time.sleep(0.05)
