"""roll_up — summarize per-session usage honestly (docs/03 §1, docs/06 §4 P3).

The rule that can't be sanded (docs/03 §1): unknown ≠ zero. So the roll-up sums only the token
counts a session actually reported, and separately *counts* the sessions that reported nothing
(``unknown_sessions``). It never folds an unknown into a total to make the number look whole. The
report is ``complete`` only when every session reported a full count — the honest signal that the
total is a real sum and not a floor.
"""

from dataclasses import dataclass

from plumb.contracts.budget import Budget
from plumb.contracts.executor import UsageRecord


@dataclass(frozen=True, slots=True)
class UsageReport:
    """A task's usage, summed where known and counted where unknown.

    ``input_tokens`` / ``cached_input_tokens`` / ``output_tokens`` are sums over the sessions that
    reported each category (a session silent on a category contributes nothing to it, not a zero).
    ``unknown_sessions`` is how many receipts reported no token categories. ``complete`` describes
    these recorded receipts only; running sessions without receipts are outside this roll-up.
    ``observed_total_tokens`` sums known input/output categories without adding cached input again.
    """

    total_sessions: int = 0
    unknown_sessions: int = 0
    input_tokens: int = 0
    cached_input_tokens: int = 0
    output_tokens: int = 0
    complete: bool = True
    actual_cost_usd: float | None = None
    observed_cost_usd: float | None = None
    cost_status: str = 'not_metered'
    observed_total_tokens: int | None = None
    incomplete_sessions: int = 0
    input_sessions: int = 0
    cached_input_sessions: int = 0
    output_sessions: int = 0

    def as_dict(self) -> dict:
        return {
            'total_sessions': self.total_sessions,
            'unknown_sessions': self.unknown_sessions,
            'input_tokens': self.input_tokens,
            'cached_input_tokens': self.cached_input_tokens,
            'output_tokens': self.output_tokens,
            'complete': self.complete,
            'actual_cost_usd': self.actual_cost_usd,
            'observed_cost_usd': self.observed_cost_usd,
            'cost_status': self.cost_status,
            'observed_total_tokens': self.observed_total_tokens,
            'incomplete_sessions': self.incomplete_sessions,
            'input_sessions': self.input_sessions,
            'cached_input_sessions': self.cached_input_sessions,
            'output_sessions': self.output_sessions,
            'budget_control': Budget.unbounded().control(),
        }


def roll_up(records: list[UsageRecord]) -> UsageReport:
    """Summarize usage records. Sum the known; count the unknown; never fake a total."""
    input_tokens = cached = output = 0
    unknown = 0
    all_complete = True
    for record in records:
        # A session that surfaced no token category at all is "unknown" — counted, not summed.
        if _is_unknown(record):
            unknown += 1
        input_tokens += record.input_tokens or 0
        cached += record.cached_input_tokens or 0
        output += record.output_tokens or 0
        all_complete = all_complete and record.complete
    costs = [record.cost_usd for record in records if record.cost_usd is not None]
    all_billed = bool(records) and len(costs) == len(records)
    inputs = sum(record.input_tokens is not None for record in records)
    outputs = sum(record.output_tokens is not None for record in records)
    return UsageReport(
        total_sessions=len(records),
        unknown_sessions=unknown,
        input_tokens=input_tokens,
        cached_input_tokens=cached,
        output_tokens=output,
        # An empty ledger is vacuously complete; otherwise every record must have been complete.
        complete=all_complete if records else True,
        actual_cost_usd=sum(costs) if all_billed else None,
        observed_cost_usd=sum(costs) if costs else None,
        cost_status='reported' if all_billed else ('partial' if costs else 'not_metered'),
        # Cached input is already part of input, not an extra token category to charge.
        observed_total_tokens=input_tokens + output if inputs or outputs else None,
        incomplete_sessions=sum(not record.complete for record in records),
        input_sessions=inputs,
        cached_input_sessions=sum(record.cached_input_tokens is not None for record in records),
        output_sessions=outputs,
    )


def _is_unknown(record: UsageRecord) -> bool:
    # No token category reported → we have no usable count for this session (docs/03 §1).
    return (
        record.input_tokens is None
        and record.cached_input_tokens is None
        and record.output_tokens is None
    )
