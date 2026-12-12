"""Observed usage and measurement gaps, with no execution threshold in any mode."""

from dataclasses import dataclass, field, fields

from plumb.contracts.budget import Budget


@dataclass(frozen=True, slots=True)
class BudgetLedger:
    """The old budget seam now accumulates observations without granting or denying work."""

    rounds: int | None = None
    tokens: int | None = None
    wall_clock_s: float | None = None
    cost_usd: float | None = None
    tokens_complete: bool = True
    cost_complete: bool = True
    unlimited: bool = True
    spent: dict = field(default_factory=lambda: {
        'rounds': 0, 'tokens': 0, 'wall_clock_s': 0.0, 'cost_usd': 0.0,
    })
    wall_clock_complete: bool = True
    rounds_complete: bool = True
    legacy_debits: dict | None = None

    def __post_init__(self):
        # Compatibility constructor arguments cannot turn usage accounting into a budget gate.
        for name in ('rounds', 'tokens', 'wall_clock_s', 'cost_usd'):
            object.__setattr__(self, name, None)
        object.__setattr__(self, 'unlimited', True)

    @classmethod
    def from_dict(cls, body: dict, budget: Budget | None = None) -> 'BudgetLedger':
        if body.get('unlimited', False):
            known = {item.name for item in fields(cls)}
            return cls(**{key: value for key, value in body.items() if key in known})
        debits = {key: _legacy_spend(body, budget, key)
                  for key in ('rounds', 'tokens', 'wall_clock_s', 'cost_usd')}
        spent = {key: value or 0 for key, value in debits.items()}
        # Old recovery reserved unobserved wall time. Preserve that debit separately instead
        # of presenting it as observed duration; new sessions accumulate actual elapsed time.
        spent['wall_clock_s'] = 0.0
        return cls(spent=spent, legacy_debits=debits,
                   rounds_complete=debits['rounds'] is not None,
                   tokens_complete=body.get('tokens_complete', True) and debits['tokens'] is not None,
                   cost_complete=body.get('cost_complete', True) and debits['cost_usd'] is not None,
                   wall_clock_complete=debits['wall_clock_s'] == 0)

    @classmethod
    def from_budget(cls, budget: Budget) -> 'BudgetLedger':
        return cls()

    @property
    def exhausted(self) -> bool:
        """Compatibility predicate; usage never exhausts an authorization."""
        return False

    def spend(self, *, rounds=0, tokens=0, wall_clock_s=0.0, cost_usd=0.0,
              tokens_complete=True, cost_complete=True) -> 'BudgetLedger':
        amounts = {'rounds': rounds, 'tokens': tokens, 'wall_clock_s': wall_clock_s, 'cost_usd': cost_usd}
        spent = {key: self.spent[key] + (value or 0) for key, value in amounts.items()}
        return BudgetLedger(
            spent=spent, legacy_debits=self.legacy_debits,
            rounds_complete=self.rounds_complete and rounds is not None,
            tokens_complete=self.tokens_complete and tokens_complete and tokens is not None,
            cost_complete=self.cost_complete and cost_complete and cost_usd is not None,
            wall_clock_complete=self.wall_clock_complete and wall_clock_s is not None,
        )

    def as_dict(self) -> dict:
        return {**self.remaining(), 'spent': dict(self.spent),
                'rounds_complete': self.rounds_complete, 'tokens_complete': self.tokens_complete,
                'cost_complete': self.cost_complete, 'wall_clock_complete': self.wall_clock_complete,
                **({'legacy_debits': dict(self.legacy_debits)} if self.legacy_debits is not None else {})}

    def remaining(self) -> dict:
        return Budget.unbounded().as_dict()

    def observed_usage(self) -> dict:
        return {**self.spent, 'rounds_complete': self.rounds_complete,
                'tokens_complete': self.tokens_complete, 'cost_complete': self.cost_complete,
                'wall_clock_complete': self.wall_clock_complete,
                **({'legacy_debits': dict(self.legacy_debits)} if self.legacy_debits is not None else {})}

    def observed_remaining(self) -> dict:
        return self.remaining()


def _legacy_spend(body, budget, key):
    cap = getattr(budget, key) if budget is not None else None
    balance = body[key]
    return max(0, cap - balance) if cap is not None and balance is not None else None
