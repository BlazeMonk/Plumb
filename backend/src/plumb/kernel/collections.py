"""The eight kernel collections (docs/02 §6).

The kernel keeps eight logical tables. The old code only ever had two of them as real tables
(`tasks`, `deliveries`), both as ``(id, revision, body)`` stores — which is exactly the shape of
the P0 ``Repository`` ``(collection, id, revision, body)``. So the eight "tables" are eight
*collections* over that one store: revision CAS comes for free and we don't hand-roll eight SQL
schemas (docs/06 §7.2: don't re-validate what the store already guarantees; DRY). Cross-table
"foreign keys" are just id fields inside each record body — there is no join engine here.
"""

TASKS = 'tasks'
WORK_ORDERS = 'work_orders'
SESSIONS = 'sessions'
GOAL_CRITERIA = 'goal_criteria'
DELIVERIES = 'deliveries'
BUDGETS = 'budgets'
EVENTS = 'events'
DECISIONS = 'decisions'

ALL = (
    TASKS,
    WORK_ORDERS,
    SESSIONS,
    GOAL_CRITERIA,
    DELIVERIES,
    BUDGETS,
    EVENTS,
    DECISIONS,
)
