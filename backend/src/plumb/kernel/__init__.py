"""Kernel K — the deterministic, model-free scheduling core (docs/01 §2, docs/02, docs/06 §4 P1).

The heart of the project: dispatch, lease (TTL + heartbeat), the four-dim budget ledger, gate
enforcement (authorization start-gate + Delivery gate), ``taskpack.json``, and the concurrency /
retry gates. Everything here is code — never a model (docs/02 §2) — so the whole loop is
unit-testable and byte-for-byte replayable via injected ``Clock`` + ``IdSequencer`` (docs/06 §4 P1).

This module aggregates the public surface; callers import from ``plumb.kernel`` rather than
reaching into leaf modules.
"""

from plumb.kernel.clock import Clock, ManualClock, SystemClock
from plumb.kernel.dispatcher import CodeFallbackDispatcher, NoEligibleExpert
from plumb.kernel.gates import (
    ACCEPTED,
    BLOCKED,
    PARTIAL,
    AuthorizationError,
    GateOutcome,
    authorize_start,
    gate_delivery,
)
from plumb.kernel.ids import IdSequencer
from plumb.kernel.ledger import BudgetLedger
from plumb.kernel.lease import DEFAULT_TTL_S, LeaseManager
from plumb.kernel.loop import (
    DEFAULT_MAX_ATTEMPTS,
    DEFAULT_MAX_INFLIGHT,
    KernelLoop,
    RoundResult,
)
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.store import KernelStore, Stored
from plumb.kernel.taskpack_builder import build_taskpack

__all__ = [
    'ACCEPTED',
    'AuthorizationError',
    'BLOCKED',
    'BudgetLedger',
    'Clock',
    'CodeFallbackDispatcher',
    'DEFAULT_MAX_ATTEMPTS',
    'DEFAULT_MAX_INFLIGHT',
    'DEFAULT_TTL_S',
    'GateOutcome',
    'IdSequencer',
    'KernelLoop',
    'KernelStore',
    'LeaseManager',
    'ManualClock',
    'NoEligibleExpert',
    'PARTIAL',
    'RoundResult',
    'Session',
    'Stored',
    'SystemClock',
    'Task',
    'WorkOrder',
    'authorize_start',
    'build_taskpack',
    'gate_delivery',
]
