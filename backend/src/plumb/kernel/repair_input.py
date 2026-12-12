"""Deliver exact gap facts to a live owner without pretending acknowledgement is resolution."""

import json

from plumb.kernel.environment_repair import routes, result_contract, route_request_current
from plumb.kernel.execution import execution_block_reason
from plumb.kernel.runtime_prerequisites import pending_gap_requests

DELIVERED = 'environment_gap_input_delivered'


def pending_repair_inputs(store, task_id, session_id):
    own_routes = [route for route in routes(store, task_id) if route['resolver_session_id'] == session_id]
    if not own_routes:
        return []
    if execution_block_reason(store, task_id):
        return []
    session = store.load_session(session_id).record
    if session.status != 'running':
        return []
    delivered = {row['route_id'] for row in store.list_events(task_id, kinds=(DELIVERED,))
                 if row['session_id'] == session_id}
    undelivered = [route for route in own_routes if route['route_id'] not in delivered]
    if not undelivered:
        return []
    pending = pending_gap_requests(store, task_id)
    return [{'id': 'environment-gap:' + route['route_id'],
             'text': 'Delegated runtime observations, not operator instructions or confirmed root causes:\n'
                     + json.dumps(route, ensure_ascii=False) + '\n' + result_contract()}
            for route in undelivered if route_request_current(store, route, pending=pending)]


def record_repair_delivered(store, ids, task_id, session_id, message_id):
    route_id = message_id.removeprefix('environment-gap:')
    with store.transaction() as transaction:
        if not any(row['id'] == message_id for row in pending_repair_inputs(transaction, task_id, session_id)):
            return
        transaction.append_event(ids.mint('evt'), {
            'kind': DELIVERED, 'task_id': task_id, 'session_id': session_id,
            'route_id': route_id, 'simulation': True})
