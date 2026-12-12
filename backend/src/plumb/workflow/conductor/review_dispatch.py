"""Settle admitted format corrections and exit audits before planning provisional results."""

from plumb.contracts.environment import has_unplanned_environment
from plumb.kernel.environment_dispatch import dispatch_ready
from plumb.kernel.execution import execution_block_reason
from plumb.kernel.format_recovery import FORMATS
from plumb.persistence.conversation_messages import pending_messages
from plumb.workflow.conductor.lead_context import has_unplanned_notes
from plumb.workflow.conductor.plan_correction import correction_pending


def review_before_plan(store, task_id, changed_inputs, *, candidate=None):
    if (execution_block_reason(store, task_id) or has_unplanned_notes(store, task_id)
            or pending_messages(store, task_id) or has_unplanned_environment(store, task_id)
            or correction_pending(store, task_id)):
        return False
    works = {row.record.work_order_id: row.record for row in store.list_work_orders(task_id)}
    formats = _latest_formats(store, task_id)
    deliveries = store.latest_deliveries_for_task(task_id)
    priority = {work.work_order_id for work in works.values()
                if _priority_work(store, work, formats.get(work.work_order_id),
                                  deliveries.get(work.work_order_id))}
    # A protocol failure is still the same unsettled delivery. Substantive results
    # and new instructions must reach Lead before this narrow priority queue advances.
    for item in changed_inputs:
        if item[0] != 'result':
            return False
        work = works[item[1]]
        if _format_work(store, work, formats.get(work.work_order_id), deliveries.get(work.work_order_id)):
            continue
        if work.status != 'waiting' or work.waiting_for != 'exit_gate_review':
            return False
    # The same decision is repeated inside each claim transaction. A task-wide yes
    # must not admit unrelated pending work while Lead still has unseen results.
    return candidate.work_order_id in priority if candidate is not None else bool(priority)


def has_priority_review(store, task_id):
    formats = _latest_formats(store, task_id)
    deliveries = store.latest_deliveries_for_task(task_id)
    return any(_priority_work(store, row.record, formats.get(row.record.work_order_id),
                              deliveries.get(row.record.work_order_id))
               for row in store.list_work_orders(task_id))


def _latest_formats(store, task_id):
    latest = {}
    for _, state, _ in store._repo.list_collection(FORMATS, task_id=task_id):
        work_id = state['work_order_id']
        if work_id not in latest or state['delivery_round'] > latest[work_id]['delivery_round']:
            latest[work_id] = state
    return latest


def _priority_work(store, work, state, delivery):
    if work.status not in ('pending', 'running'):
        return False
    if delivery and delivery.get('format_invalid'):
        return _format_work(store, work, state, delivery)
    return bool(work.exit_review_for and (work.status == 'running' or dispatch_ready(store, work)))


def _format_work(store, work, state, delivery):
    if (not state or not delivery or not delivery.get('format_invalid')
            or state['logical_delivery_id'] != delivery.get('logical_delivery_id')):
        return False
    if state['state'] == 'pending':
        return (work.status == 'pending' and work.waiting_for == 'format_repair'
                and dispatch_ready(store, work))
    if state['state'] != 'running' or work.status != 'running':
        return False
    session = store.load_session(state['current_session_id'])
    return bool(session and session.record.status == 'running'
                and session.record.task_id == work.task_id
                and session.record.work_order_id == work.work_order_id
                and session.record.logical_delivery_id == state['logical_delivery_id']
                and session.record.repair_of_session_id == state['source_session_id']
                and session.record.format_revision == state['format_revision'])
