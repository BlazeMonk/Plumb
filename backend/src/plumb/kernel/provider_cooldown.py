"""Shared provider backpressure after a rate-limit response, independent of research budgets."""

from plumb.persistence.provider_cooldown import (
    COLLECTION,
    RECOVERY_SPACING_S,
    RECOVERY_WINDOW_S,
    admission_reason,
    capacity_limit,
    record_admission,
    record_cooldown,
    record_success,
)

__all__ = [
    'COLLECTION',
    'RECOVERY_SPACING_S',
    'RECOVERY_WINDOW_S',
    'admission_reason',
    'capacity_limit',
    'record_admission',
    'record_cooldown',
    'record_success',
]
