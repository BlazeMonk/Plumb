"""Dynamic DAG expert roster unlocked from ``EXPERT_IO_REGISTRY``.

Online Dynamic DAG tasks dispatch across all ``research_dag`` + ``platform_ops`` experts
(58 specialists, including all 6 ``review_*`` independent review experts); ``governance_retro``
specialists are included when governance/retrospective mode is explicitly requested.
"""

from __future__ import annotations

from plumb.contracts.io_registry import (
    EXPERT_IO_REGISTRY,
    PLANE_GOVERNANCE_RETRO,
    PLANE_PLATFORM_OPS,
    PLANE_RESEARCH_DAG,
    experts_in_planes,
)

ONLINE_DISPATCH_PLANES = (PLANE_RESEARCH_DAG, PLANE_PLATFORM_OPS)
GOVERNANCE_DISPATCH_PLANES = (PLANE_RESEARCH_DAG, PLANE_PLATFORM_OPS, PLANE_GOVERNANCE_RETRO)

DISPATCHABLE_DAG_EXPERTS: tuple[str, ...] = tuple(
    contract.expert_id for contract in experts_in_planes(ONLINE_DISPATCH_PLANES)
)
ALL_SPECIALIST_EXPERTS: tuple[str, ...] = tuple(
    contract.expert_id for contract in experts_in_planes(GOVERNANCE_DISPATCH_PLANES)
)

# Kept as compatibility aliases with the full unlocked Dynamic DAG roster (58 online specialists).
PRODUCT_RESEARCH_EXPERTS = DISPATCHABLE_DAG_EXPERTS
PRODUCT_RESEARCH_EXPERTS_SET = frozenset(DISPATCHABLE_DAG_EXPERTS)


def dispatchable_experts(
    report: dict | None = None,
    *,
    include_governance: bool = False,
    goal_mode: bool = False,
    goal_reviewer: str = '',
) -> tuple[str, ...]:
    """Return mounted dispatchable experts from ``EXPERT_IO_REGISTRY``."""
    planes = GOVERNANCE_DISPATCH_PLANES if include_governance else ONLINE_DISPATCH_PLANES
    allowed_plane_set = set(planes)
    if report is None:
        base = [
            eid for eid, c in sorted(EXPERT_IO_REGISTRY.items())
            if c.plane in allowed_plane_set
        ]
    else:
        mounted = [
            entry.get('expert_id')
            for entry in report.get('experts', ())
            if isinstance(entry, dict) and isinstance(entry.get('expert_id'), str)
        ]
        base = []
        for eid in mounted:
            if eid == 'conductor':
                continue
            if eid in EXPERT_IO_REGISTRY:
                if EXPERT_IO_REGISTRY[eid].plane in allowed_plane_set:
                    base.append(eid)
            else:
                # Preserve custom/synthetic experts injected in unit tests.
                base.append(eid)
    # Return review_attack_validator to Lead and the DAG pipeline even in goal_mode so
    # poc_author -> review_attack_validator -> report_writer blind replay remains dispatchable.
    if goal_mode and goal_reviewer and goal_reviewer != 'review_attack_validator':
        base = [eid for eid in base if eid != goal_reviewer]
    return tuple(dict.fromkeys(base))


def task_dispatchable_roster(
    report: dict | None,
    *,
    goal: str = '',
    goal_criteria: tuple[str, ...] = (),
    goal_reviewer: str = '',
) -> tuple[str, ...]:
    """Compute the exact dispatchable expert roster shared by Lead prompt, schema, and gate."""
    gov_ids = tuple(c.expert_id for c in experts_in_planes((PLANE_GOVERNANCE_RETRO,)))
    goal_text = str(goal or '')
    wants_gov = (
        'governance' in goal_text.lower()
        or 'retro' in goal_text.lower()
        or any(gid in goal_text for gid in gov_ids)
    )
    return dispatchable_experts(
        report,
        include_governance=wants_gov,
        goal_mode=bool(goal_criteria),
        goal_reviewer=goal_reviewer,
    )


def filter_roster(report: dict, *, goal_mode: bool = False, include_governance: bool = False) -> tuple[str, ...]:
    return dispatchable_experts(report, include_governance=include_governance, goal_mode=goal_mode)


def append_goal_constraint(goal: str) -> str:
    """Validate non-empty goal without appending any artificial 10-expert restriction."""
    if not isinstance(goal, str) or not goal.strip():
        raise ValueError('Research goal must not be empty.')
    return goal.strip()
