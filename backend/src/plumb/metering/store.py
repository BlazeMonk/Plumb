"""MeteringStore — append-only usage records over the P0 Repository (docs/03 §1, docs/06 §4 P3).

One row per session in the ``usage_records`` collection. A ``UsageRecord`` is persisted *verbatim*:
unknown token categories stay ``None``, never ``0`` (docs/03 §1). This is the honest billing trail,
kept separate from the budget ledger (which draws down an estimate as a throttle). Written once at
revision 0 — a usage record is a fact, not a state machine, so it is never CAS-updated.
"""

from plumb.contracts.executor import UsageRecord
from plumb.persistence.repository import Repository

USAGE_RECORDS = 'usage_records'


class MeteringStore:
    """Typed append-only persistence for per-session usage. One ``Repository`` underneath."""

    def __init__(self, repository: Repository):
        self._repo = repository

    def append(self, session_id: str, task_id: str, usage: UsageRecord) -> None:
        """Record one session's usage. Idempotent on re-run: same session id + same bytes is a no-op.

        The body carries ``task_id`` so the roll-up can scope usage to one task without a join
        (cross-table links are id fields in the body, docs/02 §6).
        """
        body = {'session_id': session_id, 'task_id': task_id, 'usage': usage.as_dict()}
        self._repo.save(USAGE_RECORDS, session_id, body, 0)

    def list_for_task(self, task_id: str) -> list[UsageRecord]:
        """Every usage record for a task, in session-id order (stable → replayable report)."""
        return list(self.by_session(task_id).values())

    def by_session(self, task_id: str) -> dict[str, UsageRecord]:
        """Keep recorded ownership available without creating receipts for missing sessions."""
        return {body['session_id']: UsageRecord.from_dict(body['usage'])
                for _, body, _ in self._repo.list_collection(USAGE_RECORDS, task_id=task_id)}
