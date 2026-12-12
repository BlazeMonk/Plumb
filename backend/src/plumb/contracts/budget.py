"""Compatibility shape for historical caps; execution now records usage without caps."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Budget:
    """Historical values remain readable but cannot re-enable execution limits.

    New authorizations normalize to ``unbounded``. Old caps are retained only to interpret
    persisted usage balances. Scope, simulation, cancellation and acceptance stay independent.
    """

    rounds: int | None = None
    tokens: int | None = None
    wall_clock_s: float | None = None
    cost_usd: float | None = None
    unlimited: bool = False

    def as_dict(self) -> dict:
        # The taskpack seam serializes the budget verbatim (docs/06 §4 P1); one place owns the key names.
        return {
            'rounds': self.rounds,
            'tokens': self.tokens,
            'wall_clock_s': self.wall_clock_s,
            'cost_usd': self.cost_usd,
            **({'unlimited': True} if self.unlimited else {}),
        }

    def control(self) -> dict:
        """Describe the actual grant and measurement policy wherever it is presented."""
        return {'rounds': 'unlimited', 'tokens': 'unlimited', 'wall_clock_s': 'unlimited',
                'cost_usd': 'unlimited', 'usage_recording': 'observed; missing usage remains unknown'}

    @classmethod
    def unbounded(cls) -> 'Budget':
        return cls(None, None, None, None, unlimited=True)

    @classmethod
    def from_dict(cls, body: dict) -> 'Budget':
        # The mirror of as_dict: a task record carries its contract cap as this nested shape, so the
        # record's from_dict rebuilds the Budget through here rather than transcribing the key list.
        return cls(
            rounds=body['rounds'],
            tokens=body['tokens'],
            wall_clock_s=body['wall_clock_s'],
            cost_usd=body['cost_usd'],
            unlimited=body.get('unlimited', False),
        )
