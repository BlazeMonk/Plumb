"""Lead requests source-author classification; it cannot classify away an external fact."""

from dataclasses import replace
import json

from plumb.kernel.external_input import pending_requests
from plumb.kernel.research_contract import enabled
from plumb.kernel.wait_classification import (
    REQUESTED, current_request_source, request_classification,
)
from plumb.service.tool_arguments import validate_arguments
from plumb.workflow.conductor.impact import turn_for
from plumb.workflow.conductor.impact_tools import _check_submission

TOOL_NAME = 'plumb_request_wait_classification'


def tool_spec():
    return {'name': TOOL_NAME,
        'description': 'Request a bounded tool-free reply from the original author to classify '
            'an exact current external wait also citing a typed HostWait. This only asks the author; '
            'it does not remove a wait, resolve a host condition, grant authority or pass a criterion. '
            'Use only a listed candidate in this frozen planning turn, including a host condition '
            'already cleared. Real external or uncertain conditions must remain external.',
        'inputSchema': {'type': 'object', 'additionalProperties': False,
            'required': ['planning_turn_id', 'work_order_id', 'request_id', 'reason'],
            'properties': {name: {'type': 'string'} for name in
                ('planning_turn_id', 'work_order_id', 'request_id', 'reason')}}}


def candidates(store, task_id, turn):
    rows = []
    for work_id, request in pending_requests(store, task_id).items():
        if work_id not in turn['candidates'] or not _observed(turn, work_id, request['request_id']):
            continue
        work = store.load_work_order(work_id).record
        try:
            _request, _session, _output, choices = current_request_source(store, work, request['request_id'])
        except ValueError:
            continue  # A stale/unavailable correction is not an executable candidate.
        rows.append({'work_order_id': work_id, 'request_id': request['request_id'],
                     'items': choices})
    return rows


def _observed(turn, work_id, delivery_id):
    return any(row[0] == 'result' and row[1] == work_id and row[-1] == delivery_id
               for row in turn['inputs'])


def attach(request, kernel, session_id):
    session = kernel._store.load_session(session_id).record
    if (request.role != 'lead' or session.work_order_id != session_id or session.repair_of_session_id
            or not enabled(kernel._store, request.task_id)):
        return request
    turn = turn_for(kernel._store, request.task_id, session_id)
    if turn is None:
        return request
    context = {'planning_turn_id': turn['id'],
               'candidates': candidates(kernel._store, request.task_id, turn)}
    return replace(request, prompt=request.prompt + '\nwait_classification_context: '
        + json.dumps(context, ensure_ascii=False), tool_profile='lead',
        dynamic_tools=(*request.dynamic_tools, tool_spec()),
        call_tool=lambda name, args, call_id: _call(request, kernel, session_id, name, args, call_id))


def _call(request, kernel, session_id, name, args, call_id):
    if name != TOOL_NAME:
        return request.call_tool(name, args, call_id) if request.call_tool else {
            'status': 'blocked', 'reason': 'Tool is not assigned to this planning Session.'}
    validate_arguments(tool_spec()['inputSchema'], args)
    try:
        with kernel._store.transaction() as store:
            receipt = commit(store, kernel._evidence, kernel._ids, session_id, args, call_id,
                             kernel._clock.now())
        if wake := kernel._lead_wakes.get(request.task_id):
            wake.set()
        return receipt
    except ValueError as error:
        return {'status': 'blocked', 'reason': str(error)}


def commit(store, evidence, ids, session_id, args, call_id, now):
    session = store.load_session(session_id).record
    previous = next((row for row in store.list_events(session.task_id, kinds=(REQUESTED,))
                     if row['lead_session_id'] == session_id and row['call_id'] == call_id), None)
    if previous:
        if any(previous[key] != args[key] for key in
               ('planning_turn_id', 'work_order_id', 'request_id', 'reason')):
            raise ValueError('A classification request call ID cannot identify different arguments.')
        return {'status': 'requested', 'request_id': previous['request_id'], 'replayed': True}
    turn = turn_for(store, session.task_id, session_id)
    _check_submission(store, session, turn, {'planning_turn_id': args['planning_turn_id'],
        'classifications': [{'work_order_id': args['work_order_id']}]}, now)
    if not args['reason'].strip() or not _observed(turn, args['work_order_id'], args['request_id']):
        raise ValueError('Classification requires a reason and the exact source delivery observed in this turn.')
    state = request_classification(store, evidence, ids, args['work_order_id'], args['request_id'],
        session_id, args['reason'], call_id=call_id, planning_turn_id=args['planning_turn_id'])
    return {'status': 'requested', 'request_id': args['request_id'],
            'logical_delivery_id': state['logical_delivery_id'],
            'reason': 'Original author classification queued; all waits and original checks remain unresolved.'}
