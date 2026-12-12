"""Metering — the honest usage ledger (docs/03 §1, docs/06 §4 P3).

The budget ledger (``kernel.ledger``) draws down a best-effort estimate as a *throttle*; metering
is the separate, honest record of what each session actually reported. The distinction is the whole
point: a missing provider / response-id / token count is ``unknown`` (``None``), never ``0``
(docs/03 §1 "don't write 0 to fake it"). The roll-up never sums an unknown into a total — it counts
how many sessions were unmetered, so the report can say "this is a partial count" out loud.

Callers import the surface from here rather than the leaf modules.
"""

from plumb.metering.report import UsageReport, roll_up
from plumb.metering.store import MeteringStore

__all__ = [
    'MeteringStore',
    'UsageReport',
    'roll_up',
]
