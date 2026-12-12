"""Reuse durable work by identity; wording changes do not create a second active queue."""

from dataclasses import replace

from plumb.contracts.environment import work_purpose
from plumb.contracts.plan import ProposedWorkOrder
from plumb.kernel import statuses
from plumb.kernel.runtime_prerequisites import RUNTIME_PREREQUISITE_WAIT
from plumb.workflow.conductor.gate import ACCEPTED, REJECTED, ProposalVerdict

ACTIVE = frozenset({statuses.PENDING, statuses.RUNNING, statuses.WAITING, statuses.PAUSED})
REUSABLE = frozenset({statuses.PENDING, statuses.RUNNING, statuses.WAITING})


def inherit_reuse(store, task_id, proposal):
    if not proposal.work_order_id:
        return proposal
    reference = ProposedWorkOrder('', '', 0, work_order_id=proposal.work_order_id)
    if proposal != reference:
        return proposal
    stored = store.load_work_order(proposal.work_order_id)
    if stored is None or stored.record.task_id != task_id:
        return proposal
    # Only the explicit empty reference carries no requested edits. A full proposal
    # must still pass exact comparison, and inherited scope still passes authorization.
    return replace(proposal, **_contract(stored.record))


def _contract(work):
    return {'goal': work.goal, 'profile_id': work.expert_id, 'acceptance': work.acceptance,
            'targets': work.targets, 'operation': work.operation, 'purpose': work_purpose(work),
            'priority': work.priority, 'depends_on': work.depends_on,
            'material_requirements': work.material_requirements, 'production_kind': work.production_kind,
            'port_bindings': dict(work.port_bindings)}


def _distinct_prober_bindings(expert_id: str, bindings_a: dict, bindings_b: dict) -> bool:
    return (
        expert_id == 'dynamic_prober'
        and bool(bindings_a)
        and bool(bindings_b)
        and dict(bindings_a) != dict(bindings_b)
    )


def gate_reuse(store, task_id, verdicts, *, immutable_inputs=False, resolving_work_ids=frozenset()):
    has_other_executable_work = any(
        verdict.disposition == ACCEPTED and not verdict.proposal.work_order_id
        for verdict in verdicts
    )
    outcomes, seen = [], set()
    for verdict in verdicts:
        proposal = verdict.proposal
        if verdict.disposition != ACCEPTED or not proposal.work_order_id:
            outcomes.append(verdict)
            continue
        reason = reuse_problem(
            store, task_id, proposal,
            immutable_inputs=immutable_inputs,
            resolving_work_ids=resolving_work_ids,
            has_other_executable_work=has_other_executable_work,
        )
        if proposal.work_order_id in seen:
            reason = 'This plan already refers to that work_order_id.'
        outcomes.append(ProposalVerdict(proposal, REJECTED, reason) if reason else verdict)
        seen.add(proposal.work_order_id)
    return outcomes


def reuse_problem(
    store,
    task_id,
    proposal,
    *,
    immutable_inputs=False,
    resolving_work_ids=frozenset(),
    has_other_executable_work=False,
):
    if proposal.replacement_of or proposal.replacement_reason or proposal.rebind_dependents:
        return 'Reuse cannot replace closed work or rebind dependencies.'
    if immutable_inputs:
        return 'Fixed artifact batches cannot reuse work through an open research plan.'
    stored = store.load_work_order(proposal.work_order_id)
    if stored is None or stored.record.task_id != task_id:
        return 'work_order_id must identify existing work in this Task.'
    work = stored.record
    if work.status not in REUSABLE:
        return 'Only pending, waiting or running work can be reused; terminal work stays closed.'
    changed = [name for name, value in _contract(work).items() if getattr(proposal, name) != value]
    if changed:
        return ('Reuse changes existing contract fields: ' + ', '.join(changed) + '. '
                'Queued work runs automatically; omit it, or use the documented empty reference '
                'with work_order_id. Full proposals must preserve every existing contract field.')
    if proposal.independent_reason:
        return ('A reused work_order_id cannot also declare a new independent investigation. '
                'For reuse, set independent_reason="" and preserve the existing contract; '
                'already queued work needs no proposal. For distinct new work, set work_order_id="".')
    if (
        work.status == statuses.WAITING
        and work.waiting_for == 'external_input'
        and work.work_order_id not in resolving_work_ids
        and not has_other_executable_work
    ):
        from plumb.kernel.external_input import (
            SCOPE_CONTROLLER_CONFIG_OPTIONAL,
            work_external_input_scope,
        )

        scope_info = work_external_input_scope(store, task_id, work.work_order_id)
        if scope_info.get('dependency_scope') == SCOPE_CONTROLLER_CONFIG_OPTIONAL:
            return (
                f'Work order {work.work_order_id} is WAITING(external_input) only for unconfigured '
                'local controller preparation_tools (controller_config_optional); reusing it alone '
                'is a no-op that does NOT unblock or accept it. Dispatch independently executable '
                'branches from port_planner_view (spine_next/ready_experts via degraded fallback), '
                'or replace it via replacement_of for a fallback pass, or return next_work_orders=[] '
                'if no further branch can run.'
            )
        return (
            f'Work order {work.work_order_id} is WAITING(external_input) for an unresolved external '
            'condition; reusing it alone without input_resolutions/repair_resolutions does NOT '
            'unblock or execute it. Omit it (next_work_orders=[]) if truly blocked, supply '
            'input_resolutions when new operator input exists, or dispatch independently ready '
            'branches from port_planner_view instead.'
        )
    return ''


def active_conflict(store, task_id, proposal, admitted, *, resolver_consumers=()):
    active = [row.record for row in store.list_work_orders(task_id) if row.record.status in ACTIVE]
    for work in active:
        if work.work_order_id == proposal.replacement_of:
            continue  # The replacement gate has already checked this exact predecessor.
        if (work.work_order_id in resolver_consumers
                and work.status == statuses.WAITING
                and work.waiting_for == RUNTIME_PREREQUISITE_WAIT):
            continue
        if (work.expert_id, work_purpose(work), frozenset(work.targets), work.operation) != _scope(proposal):
            continue
        if _distinct_prober_bindings(work.expert_id, work.port_bindings, proposal.port_bindings):
            continue
        if not _independent(proposal, work.goal, work.acceptance):
            return _conflict_reason(work.work_order_id)
    for previous in admitted:
        if _distinct_prober_bindings(previous.profile_id, previous.port_bindings, proposal.port_bindings):
            continue
        if _scope(previous) == _scope(proposal) and not _independent(
                proposal, previous.goal, previous.acceptance):
            return _conflict_reason('an earlier proposal in this plan')
    return ''


def _scope(proposal):
    return proposal.profile_id, proposal.purpose, frozenset(proposal.targets), proposal.operation


def _independent(proposal, goal, acceptance):
    return (bool(proposal.independent_reason.strip()) and proposal.goal != goal
            and not set(proposal.acceptance) <= set(acceptance))


def _conflict_reason(identifier):
    return (f'Active work already covers this expert, purpose and targets: {identifier}. '
            'Keep the existing queue or reuse its work_order_id. New independent work must '
            'state independent_reason and distinct goal/acceptance; rewording alone is not new work.')
