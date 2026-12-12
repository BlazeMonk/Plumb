"""The proposal gate — the kernel's bouncer on the conductor's plan (docs/02 §2, §4).

The conductor has zero execution authority (docs/02 §2); the kernel gates every proposal it makes
before any becomes real work. This is the mirror of the Delivery gate (``kernel.gates``): domain
logic, fixed order, first failure decides — not defensive validation. Four steps, in order:

    authorized read scope → profile existence → goal judgability → priority

- **profile existence**: ``profile_id`` must be in the mount roster. A hallucinated expert is the
  classic Lead failure mode (docs/02 §2 "模型幻觉/越 scope/过度派单被内核挡住").
- **goal judgability**: a non-empty ``goal`` *and* non-empty ``acceptance`` — the Delivery gate
  judges per acceptance criterion (docs/02 §5), so a proposal with nothing to judge can never pass.
- **priority**: must be a non-negative orderable — it decides dispatch order.

A rejected proposal is recorded in ``decisions(by=kernel)`` by the loop; an accepted one is
materialized into a real ``WorkOrder``.
"""

from dataclasses import dataclass, replace
import re

from plumb.contracts.scope import read_targets
from plumb.contracts.plan import Plan, ProposedWorkOrder, new_acceptance_problem
from plumb.kernel.ledger import BudgetLedger

# Proposal dispositions. Accepted → materialize a WorkOrder; rejected → decisions(by=kernel).
ACCEPTED = 'accepted'
REJECTED = 'rejected'


@dataclass(frozen=True, slots=True)
class ProposalVerdict:
    """The kernel's verdict on one proposed work order and why it landed there."""

    proposal: ProposedWorkOrder
    disposition: str
    reason: str
    field: str = ''


def gate_plan(
    plan: Plan, *, roster: frozenset[str], ledger: BudgetLedger,
    allowed_read_roots: tuple[str, ...] = (),
    allowed_operations: tuple[str, ...] = ('read', 'research'),
) -> list[ProposalVerdict]:
    """Gate every proposal in a plan, in list order. Each verdict is independent.

    ``roster`` is the set of expert ids the mount report advertises (the profile-existence oracle).
    ``ledger`` is accepted for compatibility and does not restrict admission. The
    loop records rejections and materializes acceptances.
    """
    return [
        _gate_one(proposal, roster=roster, ledger=ledger, allowed_read_roots=allowed_read_roots,
                  allowed_operations=allowed_operations)
        for proposal in plan.next_work_orders
    ]


def _gate_one(
    proposal: ProposedWorkOrder, *, roster: frozenset[str], ledger: BudgetLedger,
    allowed_read_roots: tuple[str, ...],
    allowed_operations: tuple[str, ...] = ('read', 'research'),
) -> ProposalVerdict:
    if proposal.operation not in allowed_operations:
        return _reject(proposal, 'Scope permits only the authorized operation: ' + ', '.join(allowed_operations),
                       field='operation')
    if not proposal.work_order_id and not proposal.replacement_of:
        if failure := _new_contract_problem(proposal):
            return failure
    try:
        targets = read_targets(proposal.targets, allowed_read_roots)
    except ValueError as error:
        return _reject(proposal, str(error), field='targets')
    proposal = replace(proposal, targets=targets)
    # 1. profile existence — the named expert must actually be in the mount roster.
    if proposal.profile_id not in roster:
        reason = f'Profile {proposal.profile_id!r} is not in the expert roster.'
        if proposal.profile_id.startswith('expert:') and proposal.profile_id[7:].strip() in roster:
            reason += f' Use the exact profile_id {proposal.profile_id[7:].strip()!r} without the label.'
        return _reject(proposal, reason, field='profile_id')

    # 2. goal judgability — a goal the Delivery gate can judge needs both a goal and criteria.
    if not proposal.goal:
        return _reject(proposal, 'Proposal has an empty goal; nothing to judge.', field='goal')
    if not proposal.acceptance:
        return _reject(proposal, 'Proposal has no acceptance criteria; goal is not judgable.', field='acceptance')

    # 3. priority — must be a non-negative orderable for deterministic dispatch.
    if proposal.priority < 0:
        return _reject(proposal, f'Priority {proposal.priority} is negative.', field='priority')

    return ProposalVerdict(proposal, ACCEPTED, 'Proposal admitted within authorized scope.')


def _reject(proposal: ProposedWorkOrder, reason: str, *, field='') -> ProposalVerdict:
    return ProposalVerdict(proposal, REJECTED, reason, field)


def _new_contract_problem(proposal):
    from plumb.kernel.environment_work import proposal_purpose_problem

    if problem := proposal_purpose_problem(proposal):
        return _reject(proposal, problem, field='purpose')
    # References inherit frozen contracts; only new author work adopts today's contract rules.
    if proposal.operation != 'research':
        return _reject(proposal, 'New work must use operation="research" so its expert machine '
                       'contracts apply; read is only a legacy reference label.', field='operation')
    if problem := new_acceptance_problem(proposal.acceptance):
        return _reject(proposal, problem[1], field=problem[0])
    return None


def _normalise_review_dependencies(store, task_id, proposal):
    """Resolve a reference to an exit-review work order into its source research work."""

    if not proposal.depends_on:
        return proposal, ''
    resolved = []
    for identifier in proposal.depends_on:
        source = store.load_work_order(identifier)
        if source is None or source.record.task_id != task_id:
            continue
        if not source.record.exit_review_for:
            resolved.append(identifier)
            continue
        review_identifier = identifier
        identifier = source.record.exit_review_for
        original = store.load_work_order(identifier)
        if original is None or original.record.task_id != task_id:
            return proposal, (
                f'depends_on review work order {review_identifier} points to missing original '
                f'research work order {identifier}.')
        resolved.append(identifier)
    # Repeated IDs carry no additional material semantics; material_requirements selects files.
    return replace(proposal, depends_on=tuple(dict.fromkeys(resolved))), ''


MAX_SAME_EXPERT_REPLACEMENT_CHAIN = 2


def _id_seq(identifier: str) -> int:
    match = re.search(r'(\d+)$', str(identifier or ''))
    return int(match.group(1)) if match else 0


def _stack_mismatch_problem(store, task_id, proposal) -> str:
    if proposal.work_order_id:
        return ''
    from plumb.contracts.io_registry import EXPERT_IO_REGISTRY
    from plumb.kernel.port_bus import expert_stack_mismatch, task_detected_stacks

    contract = EXPERT_IO_REGISTRY.get(proposal.profile_id)
    if contract is None or not contract.activation_stacks:
        return ''
    detected = task_detected_stacks(store, task_id)
    if not detected:
        return ''
    if expert_stack_mismatch(contract, detected):
        return (
            f'Target stack {list(detected)!r} does not match expert {proposal.profile_id!r} '
            f'activation_stacks {list(contract.activation_stacks)!r}.'
        )
    return ''


def _has_failed_env_verification(store, task_id) -> bool:
    from plumb.contracts.environment import environment_for

    state = environment_for(store, task_id)
    if isinstance(state, dict):
        if state.get('deployment_failure'):
            return True
        if state.get('status') in ('blocked', 'failed', 'degraded'):
            return True

    failed = False
    for event in store.list_events(task_id):
        kind = event.get('kind', '')
        if kind in ('environment_verification_failed', 'deployment_verification_failed', 'environment_failed'):
            failed = True
        elif kind in ('environment_verification_succeeded', 'deployment_verification_succeeded'):
            failed = False
        elif kind == 'host_tool' and event.get('tool') == 'plumb_lab_verify':
            if event.get('ok') is False or event.get('status') in ('failed', 'error') or event.get('failure_class'):
                failed = True
            elif event.get('ok') is True or event.get('status') == 'succeeded':
                failed = False
        elif kind == 'environment_progress':
            phase = event.get('phase')
            if phase in ('failed', 'blocked'):
                failed = True
            elif phase == 'ready':
                failed = False
    if failed:
        return True

    verify_calls = [
        (rec_id, row)
        for rec_id, row, _rev in store._repo.list_collection('host_tool_calls', task_id=task_id)
        if row.get('name') == 'plumb_lab_verify' and row.get('status') == 'finished'
    ]
    if verify_calls:
        verify_calls.sort(key=lambda item: _id_seq(item[0]))
        latest_res = (verify_calls[-1][1].get('result') or {})
        if latest_res.get('status') in ('failed', 'error') or latest_res.get('failure_class'):
            return True
    return False


def _controller_config_env_doctor_problem(store, task_id, proposal) -> str:
    if proposal.profile_id != 'env_doctor' or proposal.work_order_id:
        return ''
    from plumb.contracts.prerequisite import COLLECTION
    from plumb.kernel.runtime_prerequisites import pending_gap_requests

    controller_blockers = [
        row for _id, row, _rev in store._repo.list_collection(COLLECTION, task_id=task_id)
        if isinstance(row, dict)
        and not row.get('superseded_by')
        and row.get('status') == 'blocked'
        and row.get('blocker_code') == 'capability_missing'
        and (
            row.get('blocker_scope') == 'controller_config'
            or row.get('action_kind') in ('cfr', 'cfr_batch', 'ilspy')
        )
    ]
    if not controller_blockers:
        return ''
    text = f"{proposal.goal} {' '.join(proposal.acceptance)}".lower()
    mentions_prep_tool = any(
        token in text
        for token in ('cfr', 'ilspy', 'preparation_tools', '反编译', '恢复工具链', '还原工具链')
    )
    if not mentions_prep_tool:
        return ''
    actions = sorted({str(row.get('action_kind', '')) for row in controller_blockers if row.get('action_kind')})
    return (
        f'Controller-config env_doctor rejected: preparation_tools capability_missing ({", ".join(actions)}) '
        'is a local controller plumb.json configuration absence (repairable_by_expert=false) that remote SSH '
        'env_doctor cannot modify. Proceed with code_restorer parallel_restore.py fallback or degraded '
        'EXTRACTED_TREE audit instead of dispatching env_doctor.'
    )


def _redundant_deployment_problem(store, task_id, proposal) -> str:
    if proposal.profile_id != 'deployment_engineer' or proposal.work_order_id or proposal.replacement_of:
        return ''
    from plumb.contracts.io_registry import PortType
    from plumb.kernel.port_bus import (
        CAP_HTTP_REACHABLE,
        _effective_runtime_capabilities,
        list_packets,
    )
    from plumb.kernel.runtime_prerequisites import pending_gap_requests

    active_all = list_packets(store, task_id)
    active_env = [pkt for pkt in active_all if pkt.port_type == PortType.RUNTIME_ENV_STATE.value]
    if not active_env:
        return ''
    caps = _effective_runtime_capabilities(active_all)
    if CAP_HTTP_REACHABLE not in caps:
        return ''
    if pending_gap_requests(store, task_id):
        return ''
    if _has_failed_env_verification(store, task_id):
        return ''
    return (
        'Redundant deployment_engineer rejected: active non-stale RuntimeEnvState(http_reachable) '
        'already exists with no open runtime_prerequisite_gaps or failed environment verification.'
    )


def _has_new_upstream_packet(store, task_id, source, proposal) -> bool:
    from plumb.contracts.io_registry import EXPERT_IO_REGISTRY
    from plumb.kernel.port_bus import list_packets

    contract = EXPERT_IO_REGISTRY.get(proposal.profile_id)
    upstream_types = {slot.port_type.value for slot in contract.inputs} if contract else set()
    active_upstream = [
        pkt for pkt in list_packets(store, task_id)
        if (not upstream_types or pkt.port_type in upstream_types)
        and pkt.producer_expert_id != proposal.profile_id
    ]
    if not active_upstream:
        return False

    for dec in reversed(store.list_decisions(task_id)):
        if dec.get('work_order_id') == source.work_order_id and 'upstream_packet_ids' in dec:
            baseline = set(dec['upstream_packet_ids'])
            return any(pkt.packet_id not in baseline for pkt in active_upstream)

    if proposal.port_bindings and proposal.port_bindings != source.port_bindings:
        return True
    added_deps = set(proposal.depends_on) - set(source.depends_on)
    if added_deps and any(pkt.work_order_id in added_deps for pkt in active_upstream):
        return True

    source_wo_seq = _id_seq(source.work_order_id)
    if source_wo_seq > 0 and any(_id_seq(pkt.work_order_id) > source_wo_seq for pkt in active_upstream):
        return True

    deliveries = store.list_deliveries_for_work_order(source.work_order_id)
    max_del_seq = max((_id_seq(row.get('delivery_id', '')) for row in deliveries), default=0)
    if max_del_seq > 0 and any(_id_seq(pkt.delivery_id) > max_del_seq for pkt in active_upstream):
        return True

    sessions = store._repo.list_collection('sessions', work_order_id=source.work_order_id)
    max_sess_seq = max((_id_seq(body.get('session_id', '')) for _, body, _ in sessions), default=0)
    if max_sess_seq > 0 and any(_id_seq(pkt.session_id) > max_sess_seq for pkt in active_upstream):
        return True

    return False


def _port_binding_problem(store, task_id, proposal) -> str:
    from plumb.kernel.port_bus import proposal_port_problems

    problems = proposal_port_problems(
        store, task_id, proposal.profile_id, proposal.port_bindings,
        existing_work=bool(proposal.work_order_id or proposal.replacement_of))
    if any(problem.startswith('static_candidates has 0 verifiable') for problem in problems):
        return 'Zero-candidate dynamic_prober rejected: ' + '; '.join(problems)
    return '; '.join(problems)


def _zero_confirmed_chain_problem(store, task_id, proposal) -> str:
    if proposal.profile_id != 'chain_analyst' or proposal.work_order_id or proposal.replacement_of:
        return ''
    from plumb.contracts.io_registry import PortType
    from plumb.kernel.port_bus import VULN_LEDGER, list_packets

    active_all = list_packets(store, task_id)
    verif_pkts = [
        pkt for pkt in active_all
        if pkt.port_type in (
            PortType.DYNAMIC_VERIFICATION_SET.value,
            PortType.VALIDATED_VULN_REGISTRY.value,
        )
    ]
    if not verif_pkts:
        return ''
    positive_states = {'DYNAMIC_EXISTS', 'INDEPENDENTLY_CONFIRMED', 'EXPORTED_0DAY'}
    for _id, row, _rev in store._repo.list_collection(VULN_LEDGER, task_id=task_id):
        if isinstance(row, dict) and str(row.get('state', '')) in positive_states:
            return ''
    saw_explicit_zero = False
    for pkt in verif_pkts:
        meta = pkt.summary_meta or {}
        if 'verified_keys' in meta or 'exists_count' in meta:
            vkeys = meta.get('verified_keys') or ()
            exists_cnt = int(meta.get('exists_count', len(vkeys)) or 0)
            if vkeys or exists_cnt > 0:
                return ''
            saw_explicit_zero = True
        else:
            # Legacy test packet without explicit count metadata.
            return ''
    if saw_explicit_zero:
        return (
            'Zero-confirmed chain_analyst rejected: 0 dynamically verified vulnerabilities exist; '
            'dispatch report_writer for a truthful interim/final summary or resolve open '
            'coverage_gaps/condition_blocked items before chaining.'
        )
    return ''


def _duplicate_completed_audit_problem(store, task_id, proposal) -> str:
    eid = proposal.profile_id
    if (
        (eid != 'free_auditor' and not eid.startswith('vuln_'))
        or proposal.work_order_id
        or proposal.replacement_of
    ):
        return ''
    if (proposal.independent_reason or '').strip():
        return ''
    from plumb.kernel import statuses

    completed = [
        row.record for row in store.list_work_orders(task_id)
        if row.record.expert_id == eid
        and not row.record.exit_review_for
        and row.record.status == statuses.COMPLETED
    ]
    if not completed:
        return ''
    completed.sort(key=lambda w: _id_seq(w.work_order_id))
    latest = completed[-1]
    if _has_new_upstream_packet(store, task_id, latest, proposal):
        return ''
    return (
        f'Duplicate {eid!r} dispatch rejected after completed {latest.work_order_id} with no new '
        'upstream PortPacket: supply independent_reason explicitly stating the uncovered '
        'incremental delta scope (what the prior round did not cover vs what this round adds).'
    )


def _excessive_replacement_problem(store, task_id, proposal) -> str:
    if not proposal.replacement_of:
        return ''
    stored = store.load_work_order(proposal.replacement_of)
    if stored is None or stored.record.task_id != task_id or stored.record.exit_review_for:
        return ''
    chain: list[str] = []
    seen: set[str] = set()
    cur = stored.record
    while cur is not None and cur.work_order_id not in seen:
        if cur.expert_id != proposal.profile_id:
            break
        seen.add(cur.work_order_id)
        chain.append(cur.work_order_id)
        if not cur.replacement_of:
            break
        parent = store.load_work_order(cur.replacement_of)
        cur = parent.record if parent and parent.record.task_id == task_id else None

    if len(chain) < MAX_SAME_EXPERT_REPLACEMENT_CHAIN:
        return ''
    if _has_new_upstream_packet(store, task_id, stored.record, proposal):
        return ''
    return (
        f'Excessive blind replacement rejected for {proposal.profile_id!r}: '
        f'consecutive replacement_of chain depth ({len(chain)} >= {MAX_SAME_EXPERT_REPLACEMENT_CHAIN}) '
        f'for {" -> ".join(reversed(chain))} with no new upstream PortPacket.'
    )


def gate_dependencies(store, task_id, verdicts, *, immutable_inputs=False):
    from plumb.kernel.work_dependencies import proposal_dependency_problem
    from plumb.kernel.work_replacement import replacement_problem
    from plumb.kernel.material_admission import proposal_material_problem

    has_repo = store is not None and hasattr(store, '_repo')
    outcomes, replaced = [], set()
    for verdict in verdicts:
        if verdict.disposition != ACCEPTED:
            outcomes.append(verdict)
            continue
        proposal, normalisation_problem = _normalise_review_dependencies(
            store, task_id, verdict.proposal)
        if normalisation_problem:
            outcomes.append(_reject(proposal, normalisation_problem, field='depends_on'))
            continue
        verdict = replace(verdict, proposal=proposal)
        dependency_reason = proposal_dependency_problem(
            store, task_id, verdict.proposal, immutable_inputs=immutable_inputs)
        replacement_reason = '' if dependency_reason else replacement_problem(
            store, task_id, verdict.proposal, immutable_inputs=immutable_inputs)
        material_reason = '' if dependency_reason or replacement_reason else proposal_material_problem(
            store, task_id, verdict.proposal, immutable_inputs=immutable_inputs)
        reason = dependency_reason or replacement_reason or material_reason
        field = ('depends_on' if dependency_reason
                 else 'replacement_of' if replacement_reason
                 else 'material_requirements' if material_reason else '')
        if verdict.proposal.replacement_of in replaced:
            reason = 'A plan may create only one replacement for the same blocked contract.'
            field = 'replacement_of'
        if not reason and has_repo:
            domain_problems = []
            for check_fn, check_field in (
                (_stack_mismatch_problem, 'profile_id'),
                (_controller_config_env_doctor_problem, 'profile_id'),
                (_redundant_deployment_problem, 'profile_id'),
                (_port_binding_problem, 'port_bindings'),
                (_zero_confirmed_chain_problem, 'profile_id'),
                (_duplicate_completed_audit_problem, 'independent_reason'),
                (_excessive_replacement_problem, 'replacement_of'),
            ):
                if problem_text := check_fn(store, task_id, verdict.proposal):
                    domain_problems.append((problem_text, check_field))
            if domain_problems:
                reason = '; '.join(item[0] for item in domain_problems)
                field = domain_problems[0][1]
        outcomes.append(_reject(verdict.proposal, reason, field=field) if reason else verdict)
        if not reason and verdict.proposal.replacement_of:
            replaced.add(verdict.proposal.replacement_of)
    return outcomes
