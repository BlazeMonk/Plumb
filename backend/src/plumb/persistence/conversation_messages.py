"""Read and acknowledge user input at the execution boundary without service imports."""

MESSAGES = 'conversation_messages'


def pending_messages(store, task_id, agent_id=None):
    """An addressed message never becomes another agent's implicit shared context."""
    rows = [body for _identifier, body, _revision in store._repo.list_collection(
                MESSAGES, task_id=task_id, status='queued')
            if body['role'] == 'user' and body['agent_id'] in (None, agent_id)
            and body.get('audience') != 'lead']
    return sorted(rows, key=lambda row: int(row['message_id'].rsplit('-', 1)[1]))


def deliver_messages(store, message_ids, session_id):
    """Call after dispatching the input, never merely after saving a message."""
    with store.transaction() as transaction:
        for identifier in message_ids:
            body, revision = transaction._repo.load(MESSAGES, identifier)
            if body['status'] == 'queued':
                transaction._repo.save(MESSAGES, identifier, {
                    **body, 'status': 'delivered', 'session_id': session_id,
                }, revision)


def cancel_messages(store, task_id):
    """Use the caller's stop transaction so revoked input cannot remain deliverable."""
    for identifier, body, revision in store._repo.list_collection(
            MESSAGES, task_id=task_id, status='queued'):
        if body['role'] == 'user':
            # Stop revokes research advice, not the user's independent pending question.
            store._repo.save(MESSAGES, identifier, {
                **body, 'status': 'cancelled',
                'reason': 'Task authorization was explicitly stopped before this input was delivered.',
            }, revision)
