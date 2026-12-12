"""Resolve new environment work once, before its contract is frozen."""

from plumb.contracts.environment import ENVIRONMENT_EXPERTS, new_work_purpose

ENV_CONDITION_KINDS = frozenset({
    'missing_listener', 'missing_route', 'binding_failure', 'product_form_not_supported',
})
GAP_RESOLVER_EXPERTS = frozenset({'deployment_engineer', 'env_doctor'})
FORBIDDEN_GAP_RESOLVERS = frozenset({'ops_fleet_engineer', 'env_restorer', 'conductor'})


def proposal_purpose_problem(proposal):
    if proposal.work_order_id or proposal.replacement_of:
        return ''
    purpose = new_work_purpose(proposal.profile_id, proposal.purpose)
    if proposal.profile_id in ENVIRONMENT_EXPERTS and purpose != 'environment':
        return (f'Environment role {proposal.profile_id!r} requires purpose="environment" '
                f'for new work; explicit purpose={proposal.purpose!r} conflicts with its contract.')
    if purpose == 'environment' and proposal.profile_id not in ENVIRONMENT_EXPERTS:
        return (f'Role {proposal.profile_id!r} cannot own environment work; choose an '
                'authorized environment role or retain the actual research purpose.')
    return ''


def gap_resolver_problem(proposal, gap):
    from plumb.contracts.io_registry import (
        EXPERT_IO_REGISTRY, PLANE_GOVERNANCE_RETRO, PLANE_PLATFORM_OPS,
    )

    expert = proposal.profile_id
    contract = EXPERT_IO_REGISTRY.get(expert)
    disallowed_ops = (contract is not None and contract.plane == PLANE_PLATFORM_OPS
                      and expert not in GAP_RESOLVER_EXPERTS)
    if (expert in FORBIDDEN_GAP_RESOLVERS or expert.startswith('review_') or disallowed_ops
            or (contract is not None and contract.plane == PLANE_GOVERNANCE_RETRO)):
        return (f'gap_assignments resolver {expert!r} cannot resolve target runtime prerequisite '
                'gaps; fleet-monitoring, cleanup-only ops, review, and governance roles '
                'are ineligible even with an independent_reason.')
    if (expert and gap.get('condition_kind') in ENV_CONDITION_KINDS
            and expert not in GAP_RESOLVER_EXPERTS
            and expert != gap.get('suggested_owner_expert_id')):
        return (f'Environment runtime gap ({gap.get("condition_kind")!r}) must be routed to '
                'deployment_engineer or env_doctor (or its observed suggested_owner_expert_id), '
                f'not {expert!r}.')
    if (expert and gap.get('suggested_owner_expert_id')
            and expert != gap['suggested_owner_expert_id'] and not proposal.independent_reason):
        return ('gap_assignments resolver must use the observed suggested owner expert '
                f'({gap["suggested_owner_expert_id"]!r}) unless a distinct capability is '
                'explicitly justified in independent_reason.')
    return proposal_purpose_problem(proposal)
