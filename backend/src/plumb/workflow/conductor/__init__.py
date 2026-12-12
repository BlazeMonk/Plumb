"""Regime-B conductor — the adaptive planning loop, public surface (docs/02 §2, §4; docs/06 §4 P3).

This is ``plumb.workflow.conductor``: the "invent the next work orders" half of Regime B that P1 left
to the Lead. The conductor has zero execution authority — it returns a ``plan/v1`` and the kernel
gates every proposal (``gate_plan``) before any becomes a real ``WorkOrder``. ``ConductorLoop`` drives
propose → gate → materialize, then reuses ``kernel.KernelLoop`` for dispatch; ``convergence_report``
is the operator's read on where a task stands. Callers take the surface from here.
"""

from plumb.workflow.conductor.gate import ACCEPTED, REJECTED, ProposalVerdict, gate_plan
from plumb.workflow.conductor.loop import ConductorLoop, PlanRoundResult
from plumb.workflow.conductor.report import ConvergenceReport, convergence_report

__all__ = [
    'ACCEPTED',
    'REJECTED',
    'ConductorLoop',
    'ConvergenceReport',
    'PlanRoundResult',
    'ProposalVerdict',
    'convergence_report',
    'gate_plan',
]
