"""Persist planning rejection feedback until Lead corrects it or exhausts protocol repair."""

import json

from plumb.workflow.conductor.lead_context import operator_notes
from plumb.workflow.conductor.plan_results import result_inputs, work_results
from plumb.persistence.conversation_messages import pending_messages
from plumb.persistence.leader_inputs import list_leader_inputs

CORRECTIONS = 'planning_corrections'
WIRE_RECOVERED = 'planning_wire_compatibility_recovered'
MAX_PLAN_CORRECTIONS = 10


def result_snapshot(results):
    return [list(row) for row in sorted(result_inputs(results))]


def observed_user_inputs(store, task_id):
    advice = [('advice', row['input_id']) for row in list_leader_inputs(store, task_id)
              if row['status'] == 'assessed']
    leads = {row['session_id'] for _, row, _ in store._repo.list_collection('sessions', task_id=task_id)
             if row['role'] == 'lead'}
    messages = [('message', row['message_id']) for _, row, _ in
                store._repo.list_collection('conversation_messages', task_id=task_id)
                if row['status'] == 'delivered' and row.get('session_id') in leads]
    return [list(item) for item in sorted(advice + messages)]


def current_correction(store, task_id):
    loaded = store._repo.load(CORRECTIONS, task_id)
    if not loaded:
        return None
    state, _revision = loaded
    if (state['state'] in ('resolved', 'superseded') or state['note_count'] != len(operator_notes(store, task_id))
            or not _results_current(store, task_id, state)
            or _input_basis(state) != _input_basis(_input_snapshot(store, task_id))
            or pending_messages(store, task_id)):
        return None
    return state


def _results_current(store, task_id, state):
    from plumb.workflow.conductor.correction_basis import result_basis, unchanged_units

    results = work_results(store, task_id)
    if 'units' in state:
        return unchanged_units(store, task_id, state, results)
    return state['results'] == result_basis(store, task_id, results)


def _wire_noise_rejection_resolved(store, task_id, state):
    """Require proof that compatibility fixes the original wire rejection alone."""
    from plumb.contracts.plan import plan_defaults
    from plumb.kernel.delivery_validation import schema_problems
    from plumb.persistence.evidence_store import EvidenceStore
    from plumb.workflow.conductor.lead_format import lead_schema

    diagnostics = state.get('diagnostics', ())
    if not diagnostics or state.get('review_only') or state.get('planning_input_ids'):
        return False
    session_id = state['session_id']
    try:
        stored = store.load_session(session_id)
        if stored is None or stored.record.task_id != task_id or stored.record.role != 'lead':
            return False
        evidence = EvidenceStore(store._repo.path.parent / 'evidence', create=False)
        if not evidence.exists(task_id, session_id + '-final'):
            return False
        output = json.loads(evidence.read_bytes(
            task_id, session_id + '-final').decode('utf-8'))
        schema = lead_schema(stored.record, compatibility=True)
        old_problems = schema_problems(plan_defaults(output, normalize_wire=False), schema)
        original_slots = {(row['path'], row['code']) for row in old_problems}
        return (bool(old_problems)
                and all((row['path'], row['code']) in original_slots for row in diagnostics)
                and not schema_problems(plan_defaults(output), schema))
    except (OSError, UnicodeError, json.JSONDecodeError, TypeError, ValueError):
        # A missing or still-invalid original remains an exhausted correction; never
        # silently manufacture a plan from partial evidence.
        return False


def obsolete_wire_noise_rejection(store, task_id):
    """Whether a persisted plan correction remains exhausted only because of old wire defaults."""
    loaded = store._repo.load(CORRECTIONS, task_id)
    if not loaded or store.list_events(task_id, kinds=(WIRE_RECOVERED,)):
        return False
    state, _revision = loaded
    return state.get('state') == 'exhausted' and _wire_noise_rejection_resolved(
        store, task_id, state)


def recover_obsolete_wire_rejection(store, ids, task_id, now):
    """One transactional compatibility migration; it cannot pardon a semantic rejection."""
    from plumb.kernel.dialogue_admission import input_wait_reason
    from plumb.kernel.execution import execution_block_reason
    from plumb.workflow.conductor.lead_format import lead_format_block
    from plumb.workflow.conductor.planning_status import blocked_problem, continue_planning

    problem = blocked_problem(store, task_id)
    if (store.load_task(task_id).record.status != 'running' or not problem
            or problem['failure_kind'] != 'planning_rejected'
            or execution_block_reason(store, task_id) or input_wait_reason(store, task_id)
            or lead_format_block(store, task_id)):
        return False
    if not obsolete_wire_noise_rejection(store, task_id):
        return False
    state, revision = store._repo.load(CORRECTIONS, task_id)
    if problem['session_id'] != state['session_id'] or current_correction(store, task_id) is None:
        return False
    continue_planning(store, ids, task_id, now, supersede_corrections=False,
        reason='The recorded wire rejection is resolved by the current compatibility rules.')
    if blocked_problem(store, task_id):
        return False  # A running Lead still owns the next planning decision.
    store._repo.save(CORRECTIONS, task_id, {**state, 'state': 'superseded',
        'superseded_by': WIRE_RECOVERED}, revision)
    store.append_event(ids.mint('evt'), {'kind': WIRE_RECOVERED, 'task_id': task_id,
        'source_session_id': state['session_id'], 'original_attempts': state['attempts'],
        'diagnostics': state['diagnostics'], 'recorded_at': now, 'simulation': True})
    return True


def correction_pending(store, task_id):
    state = current_correction(store, task_id)
    return bool(state and state['state'] in ('pending', 'running') and _corrections_available(state))


def _corrections_available(state):
    if 'units' in state:
        return any(state['units'][key]['attempts'] < MAX_PLAN_CORRECTIONS for key in state['active_units'])
    return state['attempts'] < MAX_PLAN_CORRECTIONS


def correction_block_reason(store, task_id):
    state = current_correction(store, task_id)
    if state and (state['state'] == 'exhausted' or not _corrections_available(state)):
        return (state['reason'] if state['state'] == 'exhausted' else
                'planning_protocol_blocked: planning correction limit reached. ' + state['reason'])
    return ''


def claim_correction(store, task_id, session_id):
    state = current_correction(store, task_id)
    if not state or state['state'] == 'exhausted':
        return
    current, revision = store._repo.load(CORRECTIONS, task_id)
    if 'units' in current:
        from plumb.workflow.conductor.correction_basis import claim_units

        current = claim_units(current, MAX_PLAN_CORRECTIONS)
    else:
        current = {**current, 'attempts': current['attempts'] + 1}
    # Count before execution so a restart cannot grant another two model calls.
    store._repo.save(CORRECTIONS, task_id, {**current, 'state': 'running',
        'session_id': session_id}, revision)


def release_running_correction(store, task_id, session_id=None, *, only_dead_session=False):
    """Revert an orphaned ``running`` planning correction when its Lead attempt stops without a plan.

    Idempotent: calling this both on rejection and on execution-retry rearm will never
    double-decrement ``attempts`` because the state is already ``pending``.
    """
    loaded = store._repo.load(CORRECTIONS, task_id)
    if not loaded or not isinstance(loaded[0], dict):
        return False
    current, revision = loaded
    if current.get('state') != 'running':
        return False
    owner_session_id = current.get('session_id')
    if session_id is not None and owner_session_id != session_id:
        return False
    if only_dead_session and owner_session_id:
        stored_sess = store.load_session(owner_session_id)
        if stored_sess is not None and stored_sess.record.status == 'running':
            return False
    if 'units' in current:
        from plumb.workflow.conductor.correction_basis import release_units

        current = release_units(current)
    else:
        current = {**current, 'attempts': max(0, int(current.get('attempts', 1)) - 1)}
    store._repo.save(CORRECTIONS, task_id, {
        **current,
        'state': 'pending',
    }, revision)
    return True


def _input_snapshot(store, task_id, input_ids=None):
    queued = {row['input_id'] for row in list_leader_inputs(store, task_id) if row['status'] == 'queued'}
    if input_ids is not None:
        queued.intersection_update(input_ids)
    return {'user_inputs': observed_user_inputs(store, task_id), 'planning_input_ids': sorted(queued)}


def _input_basis(state):
    # Assessing an already observed suggestion changes its status, not the repair allowance.
    return {tuple(row) for row in state.get('user_inputs', ())} | {
        ('advice', identifier) for identifier in state.get('planning_input_ids', ())}


def record_correction(store, task_id, session_id, verdicts, results, note_count, *, input_ids=(),
                      review_only=False, errors=None):
    if errors is None:
        errors = [_proposal_error(index, verdict) for index, verdict in enumerate(verdicts)
                  if verdict.disposition == 'rejected']
    return _record_errors(store, task_id, session_id, errors, results, note_count,
                          input_ids, review_only)


def _proposal_error(index, verdict):
    path = f'$.next_work_orders[{index}]' + ('.' + verdict.field if verdict.field else '')
    diagnostic = {'path': path, 'code': 'proposal_rejected', 'message': verdict.reason}
    return {'proposal': verdict.proposal.as_dict(), 'reason': verdict.reason,
            'path': path, 'diagnostics': [diagnostic]}


def record_plan_problem(store, task_id, session_id, reason, results, note_count, *, input_ids=(),
                        review_only=False, diagnostics=()):
    if isinstance(reason, Exception):
        diagnostics = getattr(reason, 'diagnostics', diagnostics)
        reason = f'Invalid plan: {reason}'
    path = diagnostics[0]['path'] if diagnostics else '$'
    errors = [{'reason': reason, 'path': path, 'diagnostics': list(diagnostics)}]
    return _record_errors(store, task_id, session_id, errors, results, note_count,
                          input_ids, review_only)


def _record_errors(store, task_id, session_id, errors, results, note_count, input_ids, review_only):
    from plumb.workflow.conductor.correction_basis import correction_units, result_basis

    loaded = store._repo.load(CORRECTIONS, task_id)
    previous, revision = loaded if loaded else ({}, 0)
    snapshot = result_basis(store, task_id, results)
    inputs = _input_snapshot(store, task_id, input_ids)
    reset = (previous.get('note_count') != note_count or _input_basis(previous) != _input_basis(inputs)
             or previous.get('state') == 'superseded')
    control = correction_units(store, task_id, errors, results, previous,
                               reset=reset, limit=MAX_PLAN_CORRECTIONS)
    reason = '\n'.join(error['reason'] for error in errors)
    if control['state'] == 'exhausted':
        reason = 'planning_protocol_blocked: planning correction limit reached. ' + reason
    if errors or loaded:
        store._repo.save(CORRECTIONS, task_id, {'task_id': task_id, 'session_id': session_id,
            **control, 'errors': errors,
            'results': snapshot, 'note_count': note_count, **inputs, 'review_only': review_only,
            'diagnostics': [row for error in errors for row in error.get('diagnostics', ())],
            'reason': reason}, revision)
    return reason


def _compact_feedback_payload(state):
    from plumb.workflow.conductor.lead_format import compact_plan_diagnostics

    diagnostics = compact_plan_diagnostics(list(state.get('diagnostics', ())))
    errors = []
    for err in state.get('errors', ()):
        if not isinstance(err, dict):
            continue
        entry = {}
        if err.get('path'):
            entry['path'] = err['path']
        err_diags = compact_plan_diagnostics(list(err.get('diagnostics', ())))
        reason = err.get('reason', '')
        if err_diags and reason.startswith('Planning protocol rejected:'):
            entry['reason'] = 'Planning protocol rejected: ' + json.dumps(err_diags, ensure_ascii=False)
        elif reason:
            entry['reason'] = reason
        if err.get('proposal'):
            entry['proposal'] = err['proposal']
        if 'raw' in err:
            entry['raw'] = err['raw']
        if entry:
            errors.append(entry)
    payload = {'attempts': state.get('attempts', 0), 'failed_units': [
        {'identity': key, 'attempts': state['units'][key]['attempts']}
        for key in state.get('active_units', ())]}
    if errors:
        payload['errors'] = errors
    if diagnostics:
        payload['diagnostics'] = diagnostics
    elif state.get('reason') and not errors:
        payload['reason'] = state['reason']
    return payload, diagnostics


def correction_brief(store, task_id, evidence=None, *, version=4):
    state = current_correction(store, task_id)
    if not state:
        return ''
    payload, diagnostics = _compact_feedback_payload(state)
    brief = ('\nHost proposal rejection feedback: ' + json.dumps(payload, ensure_ascii=False)
             + '\nThis is a new planning reply, not a syntax-only repair. Correct the named plan or '
               'proposal fields, including invalid external-input resolutions, or explain why no valid next action '
               'exists. Already accepted work stays queued; do not recreate it. If a rejected '
               'material requirement is referenced by an environment responsibility, correct that '
               'same proposal; do not evade rejection by dropping the responsibility or changing '
               'its work_order_index. Repair instructions belong in replacement_reason only for an '
               'actual replacement proposal whose original acceptance is inherited from '
               'replacement_of; do not create a replacement merely to evade a rejected new '
               'proposal. Consult the last plan event for applied work and failed actions; '
               'only a whole-plan rejection applied nothing. Every new candidate must pass the original authorization, input and '
               'acceptance gates.\n')
    if any(row.get('code') == 'unknown_field' for row in diagnostics):
        brief += ('Remove every unknown_field key (top-level keys must strictly match plan/v1; '
                  'put status notes in progress_narrative).\n')
    if any('.material_requirements' in str(candidate)
           for row in diagnostics
           for candidate in (row.get('path', ''), row.get('upstream_path', ''))):
        binding_instruction = ('select zero-based criterion_indexes from this proposal acceptance.'
                               if version >= 5 else 'copy exact acceptance strings into criterion_ids.')
        brief += ('Omit material_requirements (or use []) unless explicitly binding a target or '
                  'prerequisite material; when declared, set request_id="" with source_refs '
                  '(or source_refs=[] with request_id) and ' + binding_instruction + '\n')
    if any(str(candidate).endswith('.source_scope')
           for row in diagnostics
           for candidate in (row.get('path', ''), row.get('upstream_path', ''))):
        from plumb.kernel.product_material_index import accepted_material_scope_candidates

        candidates = accepted_material_scope_candidates(store, task_id, evidence=evidence)
        brief += ('\nPlanning source_scope candidates: ' + json.dumps(
                    candidates, ensure_ascii=False)
                  + '\nSelect only the candidates that are semantically required by the correction. '
                    'Copy absolute_path character-for-character into source_scope. Do not infer '
                    'another route, broaden a directory, or use host:path. Archive-relative '
                    'member selectors are fixed prerequisite parameters: move them into the '
                    'corresponding request parameters and do not convert them to absolute '
                    'material paths. The candidate list is planning context, not an '
                    'authorization expansion.\n')
    return brief
