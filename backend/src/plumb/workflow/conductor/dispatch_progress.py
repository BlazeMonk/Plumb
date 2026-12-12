"""An empty claim round needs an actual wake source, not merely pending work."""

from plumb.kernel.environment_dispatch import dispatch_ready
from plumb.kernel.dispatcher import CodeFallbackDispatcher
from plumb.kernel.dialogue_admission import input_wait_reason
from plumb.kernel.execution import execution_block_reason
from plumb.kernel.research_contract import enabled
from plumb.workflow.conductor.impact import dispatch_guard
from plumb.workflow.conductor.material_index import static_baseline_gap


def wait_for_execution(conductor, task_id, outcome, *, admission_guard=None, candidate_filter=None):
    kernel = conductor._kernel
    if (execution_block_reason(conductor._store, task_id)
            or input_wait_reason(conductor._store, task_id)):
        return False
    if outcome.dispatched:
        return True
    if kernel.has_active(task_id):
        kernel.wait_for_activity(task_id)
        return True
    if outcome.scheduling_wait or _automatic_wait(conductor, task_id, admission_guard, candidate_filter):
        # Other Tasks and timer expiry may release admission without a local completion.
        # Bounded polling also observes operator stop and cross-process resource changes.
        kernel.wait_for_activity(task_id, timeout=1.0)
        return True
    return False


def _automatic_wait(conductor, task_id, admission_guard, candidate_filter=None):
    return any(problem is not None and problem.automatic_wait for problem in
               _pending_admission(conductor, task_id, admission_guard, candidate_filter))


def has_dispatch_path(conductor, store, task_id):
    return any(problem is None or problem.automatic_wait for problem in
               _pending_admission(conductor, task_id, None, store=store))


def _pending_admission(conductor, task_id, admission_guard, candidate_filter=None, *, store=None):
    from plumb.kernel.lab_admission import admission_blockers, needs_node

    store, kernel = store or conductor._store, conductor._kernel
    pending = store.list_pending_work_orders(task_id)
    reformed = enabled(store, task_id)
    if candidate_filter is not None and not reformed:
        pending = [row for row in pending if candidate_filter(store, row.record)]
    if not pending:
        return
    dispatcher = CodeFallbackDispatcher(kernel.mount_report(task_id))
    blockers = admission_blockers(store, task_id)
    for row in pending:
        work = row.record.with_expert(dispatcher.select_expert(row.record))
        if not dispatch_ready(store, work) or static_baseline_gap(store, task_id, candidate=work):
            continue
        if blockers and needs_node(store, work):
            continue
        if reformed:
            allowed = dispatch_guard(store, work, now=kernel._clock.now())
        else:
            allowed = admission_guard is None or admission_guard(store, work)
        if not allowed:
            continue
        yield kernel.session_admission_problem(store, task_id, work=work, role=kernel._work_role(work))


def dispatch_snapshot(conductor, store, task_id):
    kernel = conductor._kernel
    dispatcher = CodeFallbackDispatcher(kernel.mount_report(task_id))
    candidates = []
    for row in store.list_pending_work_orders(task_id):
        work = row.record.with_expert(dispatcher.select_expert(row.record))
        problem = kernel.session_admission_problem(store, task_id, work=work, role=kernel._work_role(work))
        candidates.append((work.work_order_id, row.revision, problem))
    return (conductor._planning_input_snapshot(store, task_id), tuple(candidates))
