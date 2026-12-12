"""A superseded plan is neither a failed protocol repair nor an accepted plan."""


def supersede_repairs(store, session, reason):
    if session.repair_of_session_id:
        state, revision = store._repo.load('delivery_formats', session.logical_delivery_id)
        if state.get('current_session_id') == session.session_id:
            store._repo.save('delivery_formats', session.logical_delivery_id, {
                **state, 'state': 'superseded', 'current_session_id': None,
                'superseded_by': 'conversation_input', 'reason': reason}, revision)
    row = store._repo.load('planning_corrections', session.task_id)
    if row and row[0].get('session_id') == session.session_id and row[0]['state'] == 'running':
        state, revision = row
        # Keep actual correction calls visible; this result cannot judge the new input basis.
        store._repo.save('planning_corrections', session.task_id, {
            **state, 'state': 'superseded', 'superseded_by': 'conversation_input', 'reason': reason}, revision)
