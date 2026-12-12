"""Bind an evidence-aware material blocker to durable upstream work, without accepting research."""

from dataclasses import replace

from plumb.contracts.prerequisite import PHASE
from plumb.context.observations import observation_records
from plumb.kernel import gates
from plumb.kernel.review_scope import assigned_evidence_review
from plumb.kernel.scheduling import waiting_work
from plumb.kernel.store import Stored
from plumb.kernel.work_dependencies import (
    accepted_dependency, dependency_block_reason, dependency_problem, material_files,
    receives_dependency_inputs,
)


def judge_material_handoff(store, work, delivery, evidence):
    if not delivery.material_dependencies:
        return None
    if reason := _handoff_problem(work, delivery):
        return gates.GateOutcome(gates.BLOCKED, reason)
    if problem := gates._check_schema(delivery, work.work_order_id):
        return problem
    if problem := gates._check_evidence(delivery, evidence, work.task_id):
        return problem
    requests = tuple(row.as_dict() for row in delivery.material_dependencies)
    identifiers = tuple(row['work_order_id'] for row in requests)
    if reason := dependency_problem(store, work.task_id, work.work_order_id, identifiers):
        return gates.GateOutcome(gates.BLOCKED, reason, prerequisite_terminal=work.research_stage == PHASE)
    if reason := _request_problem(store, work, delivery, evidence):
        return gates.GateOutcome(gates.BLOCKED, reason)
    if assigned_evidence_review(store, work) or not receives_dependency_inputs(work):
        # Ordering cannot supply files that this role is forbidden to read. Keep the
        # original contract blocked even when a pre-existing dependency later settles.
        return gates.GateOutcome(gates.PARTIAL,
            'This work cannot receive upstream analysis through material dependencies. '
            'The blocked original criteria still require permitted original evidence or Lead action.',
            prerequisite_terminal=True)
    merged = with_material_dependencies(work, requests)
    reason = dependency_block_reason(store, merged)
    if not reason and not _new_inputs(store, work, requests):
        return gates.GateOutcome(gates.PARTIAL, 'Requested upstream material is already accepted and supplied; '
                                 'the remaining blocker needs a different upstream delivery or approach.')
    reason = reason or '上游材料已接纳，等待宿主装配所需制品后继续原工单。'
    return gates.GateOutcome(gates.PARTIAL, reason, deferred=True, material_dependencies=requests)


def _handoff_problem(work, delivery):
    if work.exit_review_for or (work.research_stage and not work.research_stage.startswith('lab:')):
        return 'Independent exit audits and fixed-input research cannot request new material dependencies.'
    if delivery.status != 'blocked':
        return 'Material dependencies require a blocked delivery, not a completed research claim.'
    if delivery.findings or delivery.evidence_produced or delivery.artifacts or delivery.artifact_refs:
        return 'A material handoff cannot publish findings, new evidence or artifacts.'
    coverage = {row.criterion_id: row for row in delivery.goal_coverage}
    if set(coverage) != set(work.acceptance):
        return 'A material handoff must cover every original acceptance criterion exactly.'
    return ''


def _request_problem(store, work, delivery, evidence):
    coverage = {row.criterion_id: row for row in delivery.goal_coverage}
    originals = _assigned_originals(store, work)
    requested = {criterion for row in delivery.material_dependencies for criterion in row.criterion_ids}
    if requested != {key for key, row in coverage.items() if row.verdict != 'met'}:
        return 'Every blocked criterion must name its material dependency; unrelated gaps require normal rework.'
    for request in delivery.material_dependencies:
        for criterion in request.criterion_ids:
            if criterion not in coverage or coverage[criterion].verdict == 'met':
                return 'Material dependencies must identify blocked original criteria, never met criteria.'
        for reference in request.evidence_refs:
            if reference not in originals or not evidence.exists(work.task_id, reference):
                return 'Material dependency evidence_refs must cite assigned or permitted original observations.'
    return ''


def _assigned_originals(store, work):
    originals = set(work.inputs)
    if work.research_stage.startswith('lab:'):
        originals.update(ref for ref, row in observation_records(store, work.task_id)
                         if receives_dependency_inputs(work) or row['work_order_id'] == work.work_order_id)
    # A submitted artifact can already be assigned elsewhere, but never proves a missing raw material.
    deliveries = (delivery for stored in store.list_work_orders(work.task_id)
                  for delivery in store.list_deliveries_for_work_order(stored.record.work_order_id))
    for delivery in deliveries:
        originals.difference_update(row['artifact_ref'] for row in delivery.get('artifacts', []))
        originals.discard(f"{delivery['session_id']}-artifact-manifest")
    originals.difference_update(work.dependency_inputs)
    return originals


def _new_inputs(store, work, requests):
    for request in requests:
        delivery = accepted_dependency(store, work.task_id, request['work_order_id'])
        refs = {row['artifact_ref'] for row in material_files(delivery, request)}
        if not refs.issubset(work.dependency_inputs):
            return True
    return False


def with_material_dependencies(work, requests):
    merged = {row['work_order_id']: row for row in work.material_dependencies}
    for request in requests:
        previous = merged.get(request['work_order_id'])
        if previous:
            paths = (list(dict.fromkeys(previous['artifact_paths'] + request['artifact_paths']))
                     if previous['artifact_paths'] and request['artifact_paths'] else [])
            request = {**request, 'artifact_paths': paths,
                       'criterion_ids': list(dict.fromkeys(previous['criterion_ids'] + request['criterion_ids']))}
        merged[request['work_order_id']] = request
    return replace(work, material_dependencies=tuple(merged.values()),
                   depends_on=tuple(dict.fromkeys((*work.depends_on, *merged))))


def settle_material_handoff(store, ids, work, session_id, outcome):
    fresh = store.load_work_order(work.work_order_id)
    bound = with_material_dependencies(fresh.record, outcome.material_dependencies)
    store.save_work_order(Stored(waiting_work(store, bound, outcome.reason), fresh.revision))
    store.append_event(ids.mint('evt'), {
        'kind': 'session_deferred', 'task_id': work.task_id, 'session_id': session_id,
        'work_order_id': work.work_order_id, 'attempt': work.attempts,
        'reason': outcome.reason, 'material_dependencies': list(outcome.material_dependencies),
        'simulation': True})
