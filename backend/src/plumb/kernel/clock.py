"""Time seam for the kernel (docs/02 §7 lease TTL + wall_clock budget).

Lease expiry and the wall-clock budget dimension both need "now". The kernel must be
deterministically replayable in integration tests (docs/06 §4 P1), so time is an injected
dependency, never a bare ``time.time()`` call buried in logic. Tests pass a ``ManualClock`` and
step it explicitly; production passes ``SystemClock``.
"""

import time
from typing import Protocol


class Clock(Protocol):
    def now(self) -> float:
        ...


class SystemClock:
    """Wall-clock time. The only place the kernel reads the real clock."""

    def now(self) -> float:
        return time.time()


class ManualClock:
    """A clock the test drives by hand, so lease-TTL and wall-clock budget are deterministic."""

    def __init__(self, start: float = 0.0):
        self._now = start

    def now(self) -> float:
        return self._now

    def advance(self, seconds: float) -> float:
        # Returns the new time so a test can assert against it inline.
        self._now += seconds
        return self._now
