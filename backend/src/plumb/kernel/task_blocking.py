"""Persist an idle Task blocker and its existing decision/event evidence together."""

from plumb.kernel import statuses
from plumb.kernel.store import Stored


def block_task(store, ids, task_id, reason, *, lead_narrative: str = '', convergence_audit: dict | None = None):
    with store.transaction() as transaction:
        task = transaction.load_task(task_id)
        if task.record.status != statuses.RUNNING:
            return None
        blocked = transaction.save_task(Stored(task.record.with_status(statuses.BLOCKED), task.revision))
        extra = {}
        if lead_narrative:
            extra['lead_narrative'] = lead_narrative
        if isinstance(convergence_audit, dict):
            extra['convergence_audit'] = convergence_audit
        transaction.append_decision(ids.mint('dec'), {'by': 'kernel', 'task_id': task_id,
                                                    'disposition': 'blocked', 'reason': reason, **extra})
        transaction.append_event(ids.mint('evt'), {'task_id': task_id, 'kind': 'goal_blocked',
                                                 'simulation': True, 'reason': reason, **extra})
        return blocked
