"""Task / session status vocabulary — reproduced from the golden baseline (docs/06 §2).

These enum values are a behavior contract the old code encoded (``Task.status`` at
``contracts/__init__.py:141`` in the reference tree). We keep the exact strings so downstream
readers (control plane, reports) that learned the old vocabulary still line up. The kernel is
model-free, so every transition here is deterministic and unit-testable (docs/02 §2).
"""

# Task lifecycle (reference: Task.status Literal, default 'pending').
PENDING = 'pending'
WAITING = 'waiting'
RUNNING = 'running'
CANCELLING = 'cancelling'
PAUSING = 'pausing'
PAUSED = 'paused'
COMPLETED = 'completed'
CANCELLED = 'cancelled'
FAILED = 'failed'
BUDGET_EXHAUSTED = 'budget_exhausted'
BLOCKED = 'blocked'

#: Once a task reaches one of these it never transitions again (reference: engine.py:12).
TERMINAL = frozenset({COMPLETED, CANCELLED, FAILED, BUDGET_EXHAUSTED, BLOCKED})

# Work-order outcome beyond the shared lifecycle: a work order that exhausts ``max_attempts`` is
# BLOCKED, not FAILED (docs/02 §7 "超限 blocked") — blocked = "we stopped trying", kept distinct
# from a task-level FAILED. Re-queued attempts return a work order to PENDING; a satisfied one
# reaches COMPLETED.

# Session lifecycle (one expert run = one session; the old "attempt" analog, docs/02 §6).
# Kept minimal on purpose: lease/concurrency state lives on the session record, not as extra enums.
SESSION_RUNNING = 'running'
SESSION_FINISHED = 'finished'
SESSION_BLOCKED = 'blocked'
