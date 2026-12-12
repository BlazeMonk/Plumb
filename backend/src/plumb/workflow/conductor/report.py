"""convergence_report — the operator's read on where a task stands (docs/02 §4, docs/06 §4 P3).

True convergence (``is_converged``) is reported separately from loop halting (``is_loop_halted``)
so paused, cancelling, blocked, failed, or cancelled tasks never report ``converged=True``. This is
the read that shows an operator *how far along* a task is, and whether to approve more work or stop:
the coverage matrix (which criteria are met, and where the gaps are), the work orders grouped by
their lifecycle status, and the honest usage roll-up (docs/03 §1). It is pure read-over-stored-facts
— no model, no writes — so two identical runs report identically.

The coverage join lives in ``coverage`` (shared with the Lead brief); the usage roll-up lives in
``metering.report`` (shared usage accounting). This module composes them
into one operator-facing shape; it invents no judgment of its own.
"""

from dataclasses import dataclass

from plumb.contracts import Budget
from plumb.metering import roll_up
from plumb.kernel import statuses
from plumb.kernel.pause import pause_details
from plumb.kernel.ledger import BudgetLedger
from plumb.kernel.runtime_failures import execution_failures, root_failure_reason
from plumb.workflow.conductor.goal import goal_summary
from plumb.workflow.conductor.planning_status import planning_status
from plumb.workflow.conductor.convergence import is_converged
from plumb.workflow.conductor.coverage import (
    CoverageRow,
    coverage_matrix,
    open_criteria,
)


@dataclass(frozen=True, slots=True)
class ConvergenceReport:
    """Where a task stands: coverage, work-order standings, convergence, honest usage."""

    task_id: str
    status: str
    converged: bool
    coverage: tuple[CoverageRow, ...]
    open_criteria: tuple[CoverageRow, ...]
    work_orders_by_status: dict
    usage: dict | None
    stop_reason: str | None = None
    goal: dict | None = None
    budget_observed: dict | None = None
    execution_failures: tuple[dict, ...] = ()
    pause: dict | None = None
    planning: dict | None = None

    def as_dict(self) -> dict:
        return {
            'task_id': self.task_id,
            'status': self.status,
            'converged': self.converged,
            'coverage': [row.as_dict() for row in self.coverage],
            'open_criteria': [row.as_dict() for row in self.open_criteria],
            'work_orders_by_status': dict(self.work_orders_by_status),
            'usage': self.usage,
            'stop_reason': self.stop_reason,
            'budget_observed': self.budget_observed,
            'execution_failures': list(self.execution_failures),
            'pause': self.pause,
            'planning': self.planning,
            **({'goal': self.goal} if self.goal is not None else {}),
        }


def convergence_report(store, task_id: str, *, metering=None, usage_records=None) -> ConvergenceReport:
    """Build the convergence report for a task from stored facts only.

    ``metering`` is the optional ``MeteringStore``: present → an honest usage roll-up, absent → the
    usage section is ``None`` (we have no billing trail, which is distinct from a zeroed one).
    A supplied ``usage_records`` snapshot keeps the roll-up aligned with diagnostic projections.
    """
    task = store.load_task(task_id).record
    usage = None
    if metering is not None:
        records = metering.list_for_task(task_id) if usage_records is None else usage_records
        usage = roll_up(records).as_dict()
        usage['budget_control'] = Budget.unbounded().control()
    return ConvergenceReport(
        task_id=task_id,
        status=task.status,
        converged=is_converged(store, task_id),
        coverage=tuple(coverage_matrix(store, task_id)),
        open_criteria=tuple(open_criteria(store, task_id)),
        work_orders_by_status=work_orders_by_status(store, task_id),
        usage=usage,
        stop_reason=stop_reason(store, task_id),
        goal=goal_summary(store, task_id),
        budget_observed=BudgetLedger.from_dict(store.load_budget(task_id)[0], task.budget).observed_usage(),
        execution_failures=tuple(execution_failures(store, task_id)),
        pause=pause_details(store, task),
        planning=planning_status(store, task_id),
    )


def work_orders_by_status(store, task_id: str) -> dict:
    # Group the task's work orders by lifecycle status (pending / completed / blocked / …), each as a
    # list of ids in id order — the operator's "what landed, what's queued, what's stuck" at a glance.
    # Public because the service's lightweight ``status`` read reuses it without the coverage join.
    grouped: dict[str, list[str]] = {}
    for stored in store.list_work_orders(task_id):
        work_order = stored.record
        grouped.setdefault(work_order.status, []).append(work_order.work_order_id)
    return grouped


def stop_reason(store, task_id: str) -> str | None:
    task = store.load_task(task_id).record
    if task.status == statuses.COMPLETED:
        return None
    if task.status in (statuses.PAUSING, statuses.PAUSED):
        return 'Pausing; waiting for session exit.' if task.status == statuses.PAUSING else 'Task paused.'
    if task.status not in statuses.TERMINAL | {statuses.CANCELLING}:
        return None
    if task.status in (statuses.CANCELLING, statuses.CANCELLED):
        if task.status == statuses.CANCELLED:
            return 'Task cancelled.'
        stopped = any(row.get('by') == 'operator' and row.get('disposition') == 'stopped'
                      for row in store.list_decisions(task_id))
        if stopped:
            return 'Operator stop; waiting for session exit.'
        reason = 'Execution cleanup is unconfirmed; waiting for session exit.'
        cause = root_failure_reason(store, task_id)
        return reason + (' ' + cause if cause else '')
    if reason := root_failure_reason(store, task_id):
        return reason
    for decision in reversed(store.list_decisions(task_id)):
        if decision.get('disposition') in ('blocked', 'rejected') and decision.get('reason'):
            return decision['reason']
    return None
