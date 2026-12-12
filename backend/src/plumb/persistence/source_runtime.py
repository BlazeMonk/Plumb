"""Append-only execution phases and one inherited lock per source experiment session."""

import fcntl
import json
import os
from contextlib import contextmanager

from plumb.persistence.evidence_store import EvidenceStore


class RuntimeBusy(RuntimeError):
    """The coordinator or one of its Docker CLI children still owns this execution."""


class SourceRuntime:
    def __init__(self, evidence: EvidenceStore, task_id: str, session_id: str):
        self._evidence = evidence
        self._task_id = task_id
        self._session_id = session_id

    def append(self, event: dict):
        evidence_id = f'{self._session_id}-runtime-{event["phase"]}'
        content = json.dumps(event, ensure_ascii=False, sort_keys=True).encode('utf-8')
        return self._evidence.put(self._task_id, evidence_id, content, kind='source_runtime')

    def read(self, phase: str) -> dict | None:
        evidence_id = f'{self._session_id}-runtime-{phase}'
        if not self._evidence.exists(self._task_id, evidence_id):
            return None
        return json.loads(self._evidence.read_bytes(self._task_id, evidence_id))

    @contextmanager
    def lock(self):
        directory = self._evidence.root / self._task_id
        directory.mkdir(mode=0o700, exist_ok=True)
        path = directory / f'.{self._session_id}-runtime.lock'
        descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise RuntimeBusy(f'Source runtime {self._session_id} is still owned.') from None
            yield descriptor
        finally:
            # The child inherits the same open-file description. Unlocking here would release its
            # ownership too; replacing the inode would let recovery bypass the child's live lock.
            os.close(descriptor)
