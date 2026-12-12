"""Code-fallback dispatcher — deterministic, model-free expert selection (docs/02 §3 P1-a).

Its *only* reason to exist is to let the scheduling loop run and be unit-tested without a model
(docs/06 §7.5: "it is a test base, not a scaffold"). In production, Regime B's "next, dispatch
whom, with what goal" comes from the conductor LLM (P1-b); but the kernel ships this fallback
first so the state machine, gates, lease, and budget are all exercisable deterministically.

The rule is intentionally simple and total (KISS): a work order already names its ``expert_id``
(the loop sets it, or a conductor proposal did), and the dispatcher's job here is to confirm that
expert is in the mounted roster. If a work order arrives without a pick, we fall back to the first
roster expert in sorted id order — a stable, replayable choice, never random.
"""

from plumb.kernel.records import WorkOrder


class NoEligibleExpert(RuntimeError):
    """The roster is empty, or the work order names an expert not in the mount report."""


class CodeFallbackDispatcher:
    """Picks a roster expert for a work order by a fixed rule — no model, fully replayable."""

    def __init__(self, report: dict):
        # Sorted once so "first roster expert" is a stable, deterministic fallback.
        self._roster = tuple(sorted(entry['expert_id'] for entry in report['experts']))

    def select_expert(self, work_order: WorkOrder) -> str:
        from plumb.kernel.goal_review import is_goal_review

        if is_goal_review(work_order):
            return work_order.expert_id
        if not self._roster:
            raise NoEligibleExpert('Mount report carries no experts.')
        chosen = work_order.expert_id or self._roster[0]
        if chosen not in self._roster:
            raise NoEligibleExpert(
                f'Work order names expert {chosen!r}, not in the mounted roster.'
            )
        return chosen
