"""Run the admitted limited report and its exact audit through the ordinary kernel queue."""

from plumb.kernel import statuses
from plumb.kernel.dialogue_admission import input_wait_reason
from plumb.kernel.execution import execution_block_reason
from plumb.kernel.exit_review import settle_exit_reviews
from plumb.kernel.research_contract import enabled
from plumb.kernel.limited_report import (
    cancel_pending, current, ensure_request, request_family_ids, finish_request,
    requests, reviewed_delivery, settlement,
)
from plumb.workflow.conductor.dispatch_progress import wait_for_execution


def drive(conductor, task_id, *, reason=''):
    store, kernel = conductor._store, conductor._kernel
    if not enabled(store, task_id) or execution_block_reason(store, task_id):
        return False
    if reason:
        with store.transaction() as tx:
            ensure_request(tx, conductor._ids, kernel._evidence, task_id, reason)
    request = next((row for row in reversed(requests(store, task_id))
                    if not settlement(store, row)), None)
    if request is None:
        return False
    kernel.collect_completed(task_id)
    settle_exit_reviews(store, conductor._ids, task_id,
                        max_attempts=kernel._max_attempts, evidence=kernel._evidence)
    experts = {row['expert_id'] for row in kernel.mount_report(task_id)['experts']}
    if _settle(conductor, request, experts):
        return False
    outcome = conductor.dispatch_batch(task_id)
    if outcome.dispatched or outcome.completed:
        return True
    if wait_for_execution(conductor, task_id, outcome):
        return True
    if execution_block_reason(store, task_id) or input_wait_reason(store, task_id):
        return False
    with store.transaction() as tx:
        if execution_block_reason(tx, task_id) or input_wait_reason(tx, task_id):
            return False
        cancel_pending(tx, request)
        finish_request(tx, conductor._ids, request, 'blocked',
                       reason='The frozen report or its audit has no admissible execution or automatic wake source.')
    return False


def _settle(conductor, request, experts):
    task_id = request['task_id']
    with conductor._store.transaction() as store:
        if execution_block_reason(store, task_id) or input_wait_reason(store, task_id):
            return True  # Operator control suspends the responsibility; it does not settle it.
        work = store.load_work_order(request['work_order_id']).record
        active = {row.record.work_order_id for row in store.list_inflight_sessions()
                  if row.record.task_id == task_id}
        family = request_family_ids(store, request)
        if not current(store, request):
            if active & family:
                return False  # Let the owned attempt settle; never take over a live report.
            cancel_pending(store, request)
            finish_request(store, conductor._ids, request, 'stale',
                           reason='Research, authorization or continuation inputs changed after the report froze.')
            return True
        pending = [row.record for row in store.list_pending_work_orders(task_id)
                   if row.record.work_order_id in family]
        missing = sorted({work.expert_id for work in pending} - experts)
        if missing and not active & family:
            cancel_pending(store, request)
            finish_request(store, conductor._ids, request, 'blocked',
                           reason='Report supply is unavailable: ' + ', '.join(missing))
            return True
        if active & family or pending:
            return False
        deliveries = store.list_deliveries_for_work_order(work.work_order_id)
        latest = deliveries[-1] if deliveries else None
        accepted = (work.status == statuses.COMPLETED and reviewed_delivery(store, work, latest))
        finish_request(store, conductor._ids, request, 'accepted' if accepted else 'blocked',
                       delivery_id=latest['delivery_id'] if latest else '',
                       reason='Exact independent report review accepted.' if accepted else
                       'The report did not obtain an accepted independent review; the original goal remains unresolved.')
        return True
