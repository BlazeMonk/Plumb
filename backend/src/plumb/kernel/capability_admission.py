"""Read capability evidence before claims and stop only after healthy work has drained."""

from contextlib import contextmanager

from plumb.kernel.environment_dispatch import dispatch_ready
from plumb.executor.preflight import check_requests, capability_failure
from plumb.kernel import statuses
from plumb.kernel.capability_requests import candidate_requests, pending_repair
from plumb.kernel.task_blocking import block_task


def candidate_problem(kernel, store, work):
    if work.operation not in ('read', 'research') or getattr(kernel._executor, 'preflight', None) is None:
        return None
    state = pending_repair(store, work)
    return check_requests(candidate_requests(kernel, store, work), work_order_id=work.work_order_id,
                          logical_delivery_id=state.get('logical_delivery_id') if state else None)


@contextmanager
def candidate_admission(kernel, task_id, guard=None):
    failures = []
    selected = {}

    def admit(store, work):
        failures[:] = [row for row in failures if row['work_order_id'] != work.work_order_id]
        if guard is not None and not guard(store, work):
            return False
        selected[work.work_order_id] = work.expert_id
        if error := candidate_problem(kernel, store, work):
            failures.extend(error.diagnostics['capability_failures'])
            return False
        return True

    yield admit
    if failures:
        with kernel._store.transaction() as store:
            current = _current_failures(kernel, store, task_id, failures, selected, guard)
            if error := capability_failure(current):
                _block_capability(kernel, store, task_id, error)


def _current_failures(kernel, store, task_id, failures, selected, guard):
    if kernel.has_active(task_id):
        return []
    current = []
    failed_work = {row['work_order_id'] for row in failures}
    for stored in store.list_pending_work_orders(task_id):
        work = stored.record
        if work.work_order_id not in failed_work:
            continue
        work = work.with_expert(work.expert_id or selected[work.work_order_id])
        if kernel.session_admission_reason(store, task_id, work=work, role=kernel._work_role(work)):
            continue
        if not dispatch_ready(store, work) or (guard is not None and not guard(store, work)):
            continue
        # Input holds or explicit receipt refreshes may arrive while healthy siblings run.
        if error := candidate_problem(kernel, store, work):
            current.extend(error.diagnostics['capability_failures'])
    return current


def block_capability(kernel, task_id, error):
    with kernel._store.transaction() as store:
        _block_capability(kernel, store, task_id, error)


def _block_capability(kernel, store, task_id, error):
    if store.load_task(task_id).record.status != statuses.RUNNING or kernel.has_active(task_id):
        return
    blocked = block_task(store, kernel._ids, task_id, str(error))
    store.append_event(kernel._ids.mint('evt'), {'task_id': task_id,
        'kind': 'executor_capability_blocked', 'task_revision': blocked.revision,
        'reason': str(error), 'diagnostics': error.diagnostics,
        'capability_failures': error.diagnostics['capability_failures'], 'simulation': True})
