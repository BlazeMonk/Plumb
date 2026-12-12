"""Only new user input and settled work can change a failed planner's retry basis."""

from plumb.persistence.leader_inputs import list_leader_inputs
from plumb.workflow.conductor.lead_context import operator_notes
from plumb.workflow.conductor.plan_results import result_inputs, work_results


def retry_inputs(store, task_id):
    notes = {('note', index) for index in range(len(operator_notes(store, task_id)))}
    advice = {('lead', row['input_id']) for row in list_leader_inputs(store, task_id)}
    messages = {('message', row['message_id']) for _, row, _ in store._repo.list_collection(
        'conversation_messages', task_id=task_id) if row['role'] == 'user' and row['agent_id'] is None}
    return frozenset(notes | advice | messages) | result_inputs(work_results(store, task_id))


def remember_inputs(store, session, *, review_only=False):
    if session.repair_of_session_id:
        return
    store.append_event('planning-inputs-' + session.session_id, {
        'kind': 'planning_input_snapshot', 'task_id': session.task_id,
        'session_id': session.session_id, 'simulation': True, 'review_only': review_only,
        'inputs': [list(row) for row in sorted(retry_inputs(store, session.task_id), key=repr)]})


def observed_inputs(store, task_id, session_id):
    snapshot = input_snapshot(store, session_id)
    return (frozenset(tuple(row) for row in snapshot['inputs']) if snapshot
            else retry_inputs(store, task_id))


def input_snapshot(store, session_id):
    session = store.load_session(session_id) if session_id else None
    source = (session.record.repair_of_session_id or session_id) if session else ''
    snapshot = store._repo.load('events', 'planning-inputs-' + source) if source else None
    return snapshot[0] if snapshot else None
