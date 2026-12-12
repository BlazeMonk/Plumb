"""The Lead may commit impact while its one planning turn continues running."""

import json
from dataclasses import replace

from plumb.kernel import statuses
from plumb.kernel.research_contract import enabled
from plumb.service.tool_arguments import ToolArgumentError, validate_arguments
from plumb.workflow.conductor.impact import (
    DECISION, IMPACT_CANDIDATE_STATUSES, contract_matches_frozen, hard_wait, impact_basis_for,
    turn_for, validity_basis, work_basis,
)

TOOL_NAME = 'plumb_plan_impact'
MAX_CANDIDATE_GOAL_CHARACTERS = 240


def tool_spec():
    classification = {'type': 'object', 'additionalProperties': False,
        'required': ['work_order_id', 'disposition', 'reason'], 'properties': {
            'work_order_id': {'type': 'string'},
            'disposition': {'type': 'string', 'enum': ['unaffected', 'affected', 'unknown']},
            'reason': {'type': 'string'}}}
    return {'name': TOOL_NAME,
        'description': 'Commit final impact of the frozen planning inputs on existing approved '
            'work once per planning turn. After committed, stop calling this tool and return the '
            'full plan. Arguments contain only planning_turn_id and classifications; tool-description '
            'metadata is not an argument. Existing work may be pending, waiting, running, or '
            'completed; classifications for running/completed work are governance records and '
            'do not grant admission or reopen work. Unlisted work remains unknown and later '
            'inputs are not covered. This cannot create work or mark goals accepted.',
        'inputSchema': {'type': 'object', 'additionalProperties': False,
            'required': ['planning_turn_id', 'classifications'], 'properties': {
                'planning_turn_id': {'type': 'string'},
                'classifications': {'type': 'array', 'items': classification}}}}


def attach(request, kernel, session_id):
    session = kernel._store.load_session(session_id).record
    if (request.role != 'lead' or session.work_order_id != session_id or session.repair_of_session_id
            or not enabled(kernel._store, request.task_id)):
        return request
    turn = turn_for(kernel._store, request.task_id, session_id)
    if turn is None:
        return request
    frozen = {key: turn[key] for key in ('id', 'inputs', 'candidate_states', 'basis')}
    frozen['candidates'] = {
        work_id: _candidate_projection(work_id, candidate, turn['candidate_states'].get(work_id))
        for work_id, candidate in turn['candidates'].items()
        if turn['candidate_states'].get(work_id) in (statuses.PENDING, statuses.WAITING, statuses.RUNNING)
    }
    frozen['candidate_contract_source'] = (
        'Classify unknown if this summary is insufficient to justify affected or unaffected.')
    prompt = request.prompt + '\nimpact_decision_context: ' + json.dumps(
        frozen, ensure_ascii=False, separators=(',', ':'),
    )
    return replace(request, prompt=prompt, tool_profile='lead',
        dynamic_tools=(*request.dynamic_tools, tool_spec()),
        call_tool=lambda name, args, call_id: _call(request, kernel, session_id, name, args, call_id))


def _candidate_projection(work_id, candidate, state):
    """Return only classification-needed identity; the frozen contract remains authoritative."""
    return {
        'work_order_id': work_id,
        'expert_id': candidate.get('expert_id'),
        'status': state,
        'operation': candidate.get('operation'),
        'research_stage': candidate.get('research_stage'),
        'goal': _bounded_text(candidate.get('goal'), MAX_CANDIDATE_GOAL_CHARACTERS),
        'depends_on_count': len(candidate.get('depends_on') or ()),
        'dependency_count': len(candidate.get('dependency_inputs') or ()),
        'material_requirement_count': len(candidate.get('material_requirements') or ()),
        'target_count': len(candidate.get('targets') or ()),
    }


def _bounded_text(value, limit):
    text = str(value or '')
    return text if len(text) <= limit else text[:limit] + '...'


def _call(request, kernel, session_id, name, args, call_id):
    if name != TOOL_NAME:
        return request.call_tool(name, args, call_id) if request.call_tool else {
            'status': 'blocked', 'reason': 'Tool is not assigned to this planning Session.'}
    try:
        validate_arguments(tool_spec()['inputSchema'], args)
        _validate_rows(args['classifications'])
        with kernel._store.transaction() as store:
            receipt = _commit(store, kernel._ids, session_id, args, call_id, kernel._clock.now())
        if receipt['status'] == 'committed' and (wake := kernel._lead_wakes.get(request.task_id)):
            wake.set()
        return receipt
    except ToolArgumentError:
        raise
    except ValueError as error:
        return {'status': 'blocked', 'reason': str(error)}


def _environment_only_basis_change(frozen, current):
    """Whether only the environment generation moved after planning froze.

    Runtime-sensitive work can legitimately be classified ``unknown`` or ``affected`` in that
    case; it cannot be declared ``unaffected`` against a different runtime identity.  Static
    work removes the generation first and is handled by the normal comparison.
    """
    if frozen == current:
        return False
    remove_generation = lambda basis: {**basis, 'environment_generation': None}
    return remove_generation(frozen) == remove_generation(current)


def _validate_rows(rows):
    schema = tool_spec()['inputSchema']['properties']['classifications']['items']
    seen = set()
    for index, row in enumerate(rows):
        validate_arguments(schema, row, path=f'$.classifications[{index}]')
        if not row['reason'].strip() or row['work_order_id'] in seen:
            raise ValueError('Each work needs one classification with a nonempty reason.')
        seen.add(row['work_order_id'])


def _commit(store, ids, session_id, args, call_id, now):
    session = store.load_session(session_id).record
    turn = turn_for(store, session.task_id, session_id)
    prior = [row for row in store.list_decisions(session.task_id, author='lead')
             if row.get('kind') == DECISION and row['session_id'] == session_id]
    if prior:
        row = prior[-1]
        if row['call_id'] == call_id:
            if row['arguments'] != args:
                raise ValueError('A committed impact call ID cannot identify different arguments.')
            return {**_committed_receipt(row, new=False), 'replayed': True}
        return _closed_receipt(row)
    _check_submission(store, session, turn, args, now)
    identifier = ids.mint('impact')
    candidate_states = turn.get('candidate_states', {})
    # Only non-completed work orders can ever be admitted or verified against frozen work_basis;
    # omitting completed contracts prevents O(N^2) multi-MB decision/event bloat across planning turns.
    active_work_basis = {
        work_id: basis
        for work_id, basis in turn['candidates'].items()
        if candidate_states.get(work_id) != statuses.COMPLETED
    }
    decision = {'id': identifier, 'by': 'lead', 'kind': DECISION,
        'task_id': session.task_id, 'session_id': session_id,
        'thread_id': session.thread_id, 'turn_id': session.turn_id,
        'lease_owner': session.lease_owner, 'call_id': call_id,
        'planning_turn_id': turn['id'], 'arguments': args,
        'inputs': turn['inputs'], 'basis': turn['basis'],
        'work_basis': active_work_basis, 'candidate_states': candidate_states,
        'classifications': args['classifications'],
        'recorded_at': now, 'disposition': 'committed', 'simulation': True}
    store.append_decision(identifier, decision)
    event_body = {k: v for k, v in decision.items() if k != 'work_basis'}
    store.append_event(ids.mint('evt'), {**event_body, 'kind': 'plan_impact_committed'})
    from plumb.kernel.host_waits import reconcile_host_waits, resolve_wait

    for row in args['classifications']:
        if (row['disposition'] == 'unaffected'
                and turn.get('candidate_states', {}).get(row['work_order_id']) in
                    (statuses.PENDING, statuses.WAITING)):
            resolve_wait(store, ids, row['work_order_id'], decision_id=identifier, session_id=session_id)
    reconcile_host_waits(store, ids, session.task_id)
    return _committed_receipt(decision, new=True)


def _continuation(decision):
    return {'decision_id': decision['id'], 'planning_turn_id': decision['planning_turn_id'],
            'next_action': 'continue_full_plan',
            'guidance': 'The impact stage is complete for this planning turn. Do not call this tool '
                'again; return the full plan. This decision covers only its frozen inputs; later '
                'inputs need a new planning turn and are not authorized by this receipt.'}


def _committed_receipt(decision, *, new):
    return {'status': 'committed', **_continuation(decision), 'new_decision_recorded': new,
            'reason': 'Eligible approved work may proceed under the recorded frozen-input decision.'}


def _closed_receipt(decision):
    # A new call is not a replay or another authorization, even when its values happen to match.
    return {'status': 'blocked', 'code': 'impact_already_committed', 'deterministic': True,
            **_continuation(decision), 'new_decision_recorded': False,
            'existing_decision_id': decision['id'],
            'reason': 'This Lead turn already committed its impact decision.'}


def _candidate_matches_frozen(store, task_id: str, work, frozen_candidate: dict) -> bool:
    """Validate candidate contract immutability across concurrent claim-time host bindings.

    When a pending candidate is concurrently claimed (and possibly re-claimed or completed)
    while Lead thinks, ``kernel._dispatch`` mutates execution/binding fields (``attempts``,
    ``expert_exit_gate``, ``artifact_contract``, ``dependency_inputs``, etc.) and records
    ``approved_contract`` (pre-claim) and ``bound_contract`` (post-claim) in
    ``research_work_claimed`` via ``record_claim_basis``. Accepting that exact contiguous
    recorded chain preserves ``work_basis`` tamper detection without falsely rejecting
    Lead's impact call during normal parallel dispatch.
    """
    return contract_matches_frozen(
        store, task_id, work.work_order_id, work_basis(work), frozen_candidate,
    )


def _check_submission(store, session, turn, args, now):
    if (turn is None or args['planning_turn_id'] != turn['id']
            or session.status != statuses.SESSION_RUNNING
            or session.lease_owner != turn['lease_owner']
            or session.format_revision != turn['format_revision']
            or session.lease_expires_at is None or session.lease_expires_at <= now
            or not session.thread_id or not session.turn_id):
        raise ValueError('Impact must belong to the current live Lead lease and observed model turn.')
    if hard_wait(store, session.task_id):
        raise ValueError('Task input, authorization or environment changed; impact cannot grant admission.')
    current_basis = validity_basis(store, session.task_id)
    for row in args['classifications']:
        identifier = row['work_order_id']
        if identifier not in turn['candidates']:
            raise ValueError('Impact can classify only existing work supplied in this frozen turn.')
        work = store.load_work_order(identifier).record
        if (work.status not in IMPACT_CANDIDATE_STATUSES
                or not _candidate_matches_frozen(store, session.task_id, work, turn['candidates'][identifier])):
            raise ValueError('The candidate changed after the planning input was frozen.')
        if impact_basis_for(work, turn['basis']) != impact_basis_for(work, current_basis):
            from plumb.kernel.effective_tags import runtime_environment_sensitive

            if (runtime_environment_sensitive(work)
                    and _environment_only_basis_change(impact_basis_for(work, turn['basis']),
                                                        impact_basis_for(work, current_basis))):
                if row['disposition'] in ('affected', 'unknown'):
                    continue
                raise ValueError(
                    'The runtime environment generation changed after this planning input was '
                    "frozen; classify this work 'affected' or 'unknown', not 'unaffected'.")
            raise ValueError('Impact must belong to the current frozen work and task basis.')
