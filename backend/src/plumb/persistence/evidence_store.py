"""Append-only evidence store (docs/06 §4 P0; docs/00 §2 principle 3).

Evidence is append-only: a conclusion cites an evidence ``id``, and that id must keep
pointing at the same bytes forever. We get append-only from the filesystem itself —
``os.link`` publishes complete bytes atomically and refuses to overwrite an existing name —
rather than from a defensive re-read guard (docs/06 §7.2). Same id + same bytes is a no-op
(idempotent writes); same id + different bytes is a programming error and raises.

This is the evidence *blob* layer. The no-hash rule (docs/06 §7.3) means we do not compute
a sha256 to validate our own data; an id is an opaque content reference, not a checksum.
"""

import os
import re
import time
from pathlib import Path
from tempfile import NamedTemporaryFile

from plumb.contracts import Evidence

# Same identifier gate as plumb.modules.knowledge / adapters.evidence: a leading '.'/'-',
# emptiness, over-length, or a path separator is rejected before any path is built.
_SAFE_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,100}')


class EvidenceStore:
    def __init__(self, root: Path, *, create: bool = True):
        self.root = Path(root).resolve()
        if create:
            self.root.mkdir(parents=True, exist_ok=True, mode=0o700)

    def _path(self, task_id: str, evidence_id: str) -> Path:
        # Validate at the boundary (ids may originate from outside); build the path only
        # after both pass, so a traversal attempt never touches the filesystem.
        if not _SAFE_ID.fullmatch(task_id) or not _SAFE_ID.fullmatch(evidence_id):
            raise ValueError('Invalid evidence identifier')
        directory = self.root / task_id
        if directory.is_symlink():
            raise ValueError('Evidence task directory must not be a symlink')
        path = directory / f'{evidence_id}.blob'
        if path.is_symlink() or not path.resolve().is_relative_to(self.root):
            raise ValueError('Evidence path escapes the store root')
        return path

    def put(
        self,
        task_id: str,
        evidence_id: str,
        content: bytes,
        *,
        kind: str,
        simulation: bool = True,
    ) -> Evidence:
        """Store ``content`` under ``(task_id, evidence_id)`` and return its Evidence record.

        Append-only: re-putting identical bytes under the same id succeeds (idempotent); a
        different-bytes collision raises rather than silently mutating cited evidence.
        """
        path = self._path(task_id, evidence_id)
        _publish(path, content)
        return Evidence(
            id=evidence_id,
            task_id=task_id,
            kind=kind,
            uri_or_blob_ref=str(path.relative_to(self.root)),
            created_at=time.time(),
            simulation=simulation,
        )

    def conversation_path(self, conversation_id: str, evidence_id: str) -> Path:
        """Dialogue receipts have an explicit owner, outside every Task evidence namespace."""
        if not _SAFE_ID.fullmatch(conversation_id) or not _SAFE_ID.fullmatch(evidence_id):
            raise ValueError('Invalid conversation evidence identifier')
        directory = self.root / 'conversations' / conversation_id
        path = directory / f'{evidence_id}.blob'
        if directory.is_symlink() or path.is_symlink() or not path.resolve().is_relative_to(self.root):
            raise ValueError('Conversation evidence path escapes the store root')
        return path

    def put_conversation(self, conversation_id, evidence_id, content, *, kind):
        path = self.conversation_path(conversation_id, evidence_id)
        _publish(path, content)
        return {'id': evidence_id, 'conversation_id': conversation_id, 'kind': kind,
                'uri_or_blob_ref': str(path.relative_to(self.root)), 'simulation': True}

    def read_conversation(self, conversation_id, evidence_id):
        path = self.conversation_path(conversation_id, evidence_id)
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), 'rb') as source:
            return source.read()

    def exists(self, task_id: str, evidence_id: str) -> bool:
        """Whether a blob is stored under ``(task_id, evidence_id)``.

        The Delivery gate's "evidence existence" step (docs/02 §5) uses this to confirm a cited
        evidence id actually resolves to stored bytes before trusting the claim that cites it.

        Unlike ``put``/``read`` (which operate on ids our own code built and so treat a bad id as a
        programming error), this query receives ids straight from a session's self-reported Delivery
        — untrusted input. ``put`` enforces the *same* identifier gate, so an id that fails it could
        never have been stored: the correct answer to "does it exist" is simply ``False``. Collapsing
        the gate's ValueError to ``False`` here keeps a real expert's malformed evidence ref a clean
        gate BLOCK (docs/02 §5) instead of an exception that aborts the whole dispatch — boundary
        semantics, not a defensive catch-all.
        """
        try:
            return self._path(task_id, evidence_id).is_file()
        except ValueError:
            return False

    def read(self, evidence: Evidence) -> bytes:
        """Return the stored bytes for an Evidence record.

        O_NOFOLLOW refuses a symlink swapped in after the fact; we trust our own record's
        path field (it came from our put) and do not re-hash to "verify" it (no-hash rule).
        """
        path = self._path(evidence.task_id, evidence.id)
        if str(path.relative_to(self.root)) != evidence.uri_or_blob_ref:
            raise ValueError('Evidence reference path mismatch')
        return self.read_bytes(evidence.task_id, evidence.id)

    def read_bytes(self, task_id: str, evidence_id: str) -> bytes:
        """Return the stored bytes for ``(task_id, evidence_id)`` without an Evidence record.

        The id-addressed counterpart of ``exists`` (docs/02 §5): a reader that holds a cited id —
        e.g. the Regime-A adjudication step reading back an artifact inventory it wrote earlier —
        resolves the bytes directly, no record needed. Same O_NOFOLLOW safety as ``read``.
        """
        path = self._path(task_id, evidence_id)
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), 'rb') as source:
            return source.read()


def _publish(path, content):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(mode='wb', dir=path.parent, prefix=f'.{path.stem}.') as tmp:
        tmp.write(content)
        tmp.flush()
        os.fsync(tmp.fileno())
        try:
            os.link(tmp.name, path)
        except FileExistsError:
            if path.read_bytes() != content:
                raise ValueError('Evidence id already holds different content (append-only)') from None
