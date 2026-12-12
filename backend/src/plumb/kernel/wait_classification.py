"""A source author can classify a wait; classification never proves its checks met."""

from dataclasses import replace
import json

from plumb.contracts.executor import SessionResult, UsageRecord
from plumb.kernel.delivery_identity import submitted_output
from plumb.kernel.execution import execution_block_reason
from plumb.kernel.external_input import pending_requests, requests_allowed
from plumb.kernel.format_recovery import FORMATS, MAX_REPAIRS, record_format_failure
from plumb.kernel.gates import BLOCKED, PARTIAL, GateOutcome
from plumb.kernel.host_refusals import SUPPORTED, authority_basis, contract_basis, refusal_for
from plumb.kernel.observation_lineage import observation_source
from plumb.kernel.store import Stored
from plumb.kernel.wait_classification_inputs import close_input_window, start_input_window
from plumb.persistence.leader_inputs import list_leader_inputs

REQUESTED = 'external_input_classification_requested'
CLASSIFIED = 'external_input_classified'


def classification_choices(store, work, session, output):
    if session.delivery_contract_version < 3 or not requests_allowed(work):
        return []
    waits = {row['refusal_id']: row for row in output.get('host_control_waits', ())}
    choices = []
    for index, request in enumerate(output.get('external_input_requests', ())):
        refs = request['evidence_refs']
        if len(refs) != 1 or refs[0] not in waits:
            continue
        wait = waits[refs[0]]
        if not all(set(request[field]) <= set(wait[field])
                   for field in ('criterion_ids', 'exit_gate_item_ids')):
            continue
        refusal = refusal_for(store, work.task_id, refs[0])
        if not _source_matches(store, work, session, refusal):
            continue
        choices.append({'item_index': index, 'request': request, 'host_wait': wait,
                        'refusal': {key: refusal[key] for key in (
                            'refusal_id', 'session_id', 'attempt', 'code', 'owner', 'condition_refs',
                            'contract', 'authority', 'remote_call_started', 'source_permit')}})
    return choices


def _source_matches(store, work, session, refusal):
    source = observation_source(store, work, session.session_id)
    return bool(refusal and refusal['work_order_id'] == work.work_order_id
        and refusal['session_id'] == source and refusal['contract'] == contract_basis(work)
        and (session.repair_of_session_id or refusal['attempt'] == work.attempts)
        and refusal['authority'] == authority_basis(store, work.task_id)
        and refusal['owner'] == 'host_coordinator' and refusal['remote_call_started'] is False
        and refusal['retryable'] and refusal['code'] in SUPPORTED and refusal['condition_refs']
        and refusal.get('source_permit', {}).get('kind') in ('ordinary', 'delegated_repair'))


def classification_outcome(store, evidence, work, session, result, outcome, *, raw_output=None):
    if (outcome.disposition != PARTIAL or not outcome.external_input_requests
            or not outcome.host_control_waits or execution_block_reason(store, work.task_id)):
        return outcome
    prior = store._repo.load(FORMATS, session.logical_delivery_id or session.session_id)
    if prior and prior[0].get('wait_classification'):
        return outcome
    output = result.output if raw_output is None else raw_output
    choices = classification_choices(store, work, session, output)
    if not choices:
        return outcome
    state = _start(store, evidence, work, session, output, choices)
    return GateOutcome(BLOCKED, state['reason'], format_state=state['state'])


def _start(store, evidence, work, session, output, choices, *, request=None, delivery_id='', lead_id=''):
    result = SessionResult(work.task_id, output, UsageRecord())
    diagnostic = {'path': '$.external_input_requests', 'code': 'host_wait_classification',
        'message': 'The source author must classify each named request; shared references prove no equivalence.'}
    state = record_format_failure(store, evidence, session, result, (diagnostic,))
    state, revision = store._repo.load(FORMATS, state['logical_delivery_id'])
    reference = session.session_id + '-wait-classification-source'
    evidence.put(work.task_id, reference, json.dumps(output, ensure_ascii=False).encode(),
                 kind='author_wait_classification_source')
    binding = {'source_session_id': session.session_id, 'source_delivery_id': delivery_id,
        'request_id': request['request_id'] if request else '', 'request': request,
        'source_attempt': work.attempts, 'source_format_revision': state['format_revision'],
        'contract': contract_basis(work), 'authority': authority_basis(store, work.task_id),
        'choices': choices, 'lead_session_id': lead_id,
        'existing_input_ids': (request['existing_input_ids'] if request else
            [row['input_id'] for row in list_leader_inputs(store, work.task_id)])}
    binding['input_window'] = start_input_window(store, work.task_id, binding['existing_input_ids'])
    exhausted = state['format_revision'] >= MAX_REPAIRS
    state = {**state, 'mode': 'author_correction', 'correction_source_ref': reference,
        'correction_fields': ['$.external_input_requests'], 'wait_classification': binding,
        'state': 'exhausted' if exhausted else 'pending',
        'reason': ('protocol_blocked: author classification correction limit reached' if exhausted else
                   'Original author must classify the named external requests; all original checks remain unmet.')}
    store._repo.save(FORMATS, state['logical_delivery_id'], state, revision)
    return state


def current_request_source(store, work, request_id):
    request = pending_requests(store, work.task_id).get(work.work_order_id)
    if (execution_block_reason(store, work.task_id) or work.status != 'waiting'
            or request is None or request['request_id'] != request_id
            or request.get('attempt') != work.attempts):
        raise ValueError('Classification requires this current waiting source attempt and request.')
    if any(row.record.work_order_id == work.work_order_id for row in store.list_inflight_sessions()):
        raise ValueError('The source author must finish and release its Session before classification.')
    deliveries = store.list_deliveries_for_work_order(work.work_order_id)
    if not deliveries or deliveries[-1]['delivery_id'] != request_id:
        raise ValueError('Classification cannot reopen an older or superseded delivery.')
    delivery = deliveries[-1]
    if (delivery['disposition'] != PARTIAL or request['session_id'] != delivery['session_id']
            or request['requests'] != delivery['output'].get('external_input_requests')):
        raise ValueError('Classification must preserve the exact incomplete source delivery and request items.')
    session = store.load_session(delivery['session_id']).record
    if session.status not in ('finished', 'blocked') or session.lease_owner or delivery['attempt'] != work.attempts:
        raise ValueError('Classification requires the ended original author and unchanged attempt.')
    prior = store._repo.load(FORMATS, session.logical_delivery_id or session.session_id)
    if prior and (prior[0].get('wait_classification') or prior[0]['state'] in ('pending', 'running')
                  or prior[0]['format_revision'] >= MAX_REPAIRS):
        raise ValueError('This logical delivery already has a classification or unavailable correction allowance.')
    output = submitted_output(delivery, contract_version=session.delivery_contract_version)
    choices = classification_choices(store, work, session, output)
    if not choices:
        raise ValueError('No exact typed host-wait source is eligible for author classification.')
    return request, session, output, choices


def request_classification(store, evidence, ids, work_id, request_id, lead_session_id, reason, *,
                           call_id='', planning_turn_id=''):
    fresh = store.load_work_order(work_id)
    request, session, output, choices = current_request_source(store, fresh.record, request_id)
    state = _start(store, evidence, fresh.record, session, output, choices,
                   request=request, delivery_id=request_id, lead_id=lead_session_id)
    store.append_event(ids.mint('evt'), {'kind': REQUESTED, 'task_id': fresh.record.task_id,
        'work_order_id': work_id, 'request_id': request_id, 'source_session_id': session.session_id,
        'lead_session_id': lead_session_id, 'reason': reason, 'call_id': call_id,
        'planning_turn_id': planning_turn_id,
        'item_indexes': [row['item_index'] for row in choices], 'simulation': True})
    # Only a tool-free continuation is made runnable. The old waits remain outstanding.
    store.save_work_order(Stored(replace(fresh.record, status='pending', waiting_for='format_repair',
                                        wait_reason=state['reason']), fresh.revision))
    return state


def current_classification_problem(store, work, session, state):
    binding = state['wait_classification']
    expected_attempt = (binding['source_attempt'] + session.format_revision
                        - binding['source_format_revision'])
    return _binding_problem(store, work, binding, expected_attempt)


def _binding_problem(store, work, binding, expected_attempt):
    if (execution_block_reason(store, work.task_id) or work.attempts != expected_attempt
            or binding['contract'] != contract_basis(work)
            or binding['authority'] != authority_basis(store, work.task_id)):
        return 'Author classification belongs to a stopped, changed or superseded source contract.'
    if binding['request_id']:
        current = pending_requests(store, work.task_id).get(work.work_order_id)
        if current != binding['request']:
            return 'The external request changed while its author classified it.'
    for choice in binding['choices']:
        refusal = refusal_for(store, work.task_id, choice['refusal']['refusal_id'])
        # Eligibility froze the source lineage before this continuation changed the
        # logical correction state. Requiring that older repair to remain current
        # would make a second, still-source-bound classification impossible.
        if refusal is None or any(refusal[key] != value for key, value in choice['refusal'].items()):
            return 'The frozen host condition is no longer the same authorized source.'
    return ''


def classification_pending_problem(store, work, state):
    binding = state['wait_classification']
    expected = binding['source_attempt'] + state['format_revision'] - binding['source_format_revision']
    if state['state'] == 'pending' and work.status == 'running':
        expected += 1  # _dispatch increments the physical attempt before opening its correction Session.
    return _binding_problem(store, work, binding, expected)


def classification_dispatch_allowed(store, work):
    states = [row for _, row, _ in store._repo.list_collection(FORMATS, work_order_id=work.work_order_id)]
    if not states or work.status not in ('pending', 'running'):
        return False
    state = max(states, key=lambda row: row['delivery_round'])
    if (state.get('mode') != 'author_correction' or not state.get('wait_classification')
            or state['state'] not in ('pending', 'running')
            or not state['wait_classification']['source_delivery_id']):
        return False
    return not classification_pending_problem(store, work, state)


def record_classification(store, ids, work, session_id, delivery_id, outcome):
    session = store.load_session(session_id).record
    loaded = store._repo.load(FORMATS, session.logical_delivery_id or session_id)
    if not loaded or not loaded[0].get('wait_classification'):
        return
    state, revision = loaded
    binding = state['wait_classification']
    if not binding['source_delivery_id'] and binding['source_session_id'] == session_id:
        binding = {**binding, 'source_delivery_id': delivery_id}
        store._repo.save(FORMATS, state['logical_delivery_id'],
                         {**state, 'wait_classification': binding}, revision)
        return
    if (outcome.disposition != PARTIAL or not outcome.host_control_waits
            or not session.repair_of_session_id or state['current_session_id'] != session_id):
        return
    delivery = next(row for row in store.list_deliveries_for_work_order(work.work_order_id)
                    if row['delivery_id'] == delivery_id)
    provenance = delivery.get('correction_provenance') or {}
    if provenance.get('kind') != 'author-wait-classification/v1':
        return
    if problem := current_classification_problem(store, work, session, state):
        raise ValueError(problem)
    identifier = ids.mint('evt')
    window = close_input_window(store, work.task_id, binding, identifier)
    store.append_event(identifier, {'id': identifier, 'kind': CLASSIFIED, 'task_id': work.task_id,
        'work_order_id': work.work_order_id, 'request_id': binding['request_id'],
        'source_delivery_id': binding['source_delivery_id'], 'delivery_id': delivery_id,
        'source_session_id': binding['source_session_id'], 'session_id': session_id,
        'source_attempt': binding['source_attempt'], 'attempt': work.attempts,
        'classifications': provenance['classifications'], 'original_ref': provenance['original_ref'],
        'patch_ref': provenance['patch_ref'], 'contract': binding['contract'],
        'authority': binding['authority'], 'classification_input_window': window, 'simulation': True})
    return {'existing_input_ids': binding['existing_input_ids'], 'classification_input_window': window}
