"""Detach copied conversation ownership without claiming the original process was cleaned up."""

from plumb.persistence.dialogue_state import turn_owns_execution

RESTORE_REASON = '离线恢复仅保留历史，本条输入不会自动重放；请发送新消息明确下一步。'


def restored_dialogue_row(database, collection, body, products):
    if collection == 'conversation_turns' and turn_owns_execution(body):
        return _historical(body, status='restored', owner_id=None,
                           cancel_requested=True, error=RESTORE_REASON)
    if collection == 'dialogue_runtimes' and body['status'] != 'restored' and (
            body['status'] in ('running', 'cleanup_pending') or body.get('cleanup_confirmed') is False):
        return _historical(body, status='restored')
    if collection == 'conversation_agents' or collection == 'agents' and body.get('role') == 'lead':
        return _restored_agent(database, body, products)
    if collection == 'conversation_messages':
        return _restored_message(body)
    if collection == 'conversation_actions':
        return _restored_action(body)
    return body


def _historical(body, **changes):
    if all(body.get(key) == value for key, value in changes.items()):
        return body
    prior = {key: body.get(key) for key in changes}
    if body.get('offline_restore'):
        prior['offline_restore'] = body['offline_restore']
    return {**body, **changes, 'offline_restore': {'reason': RESTORE_REASON, 'previous': prior}}


def _restored_agent(database, body, products):
    owner = body.get('task_id') or body['conversation_id']
    directory = database.with_suffix('.agents') / products[owner] / owner / body['agent_id']
    # A copied thread belongs to the original workspace; restored input needs a fresh context.
    return _historical(body, thread_id=None, active_session_id=None, active_dialogue_turn_id=None,
                       agent_dir=str(directory.resolve()), status='idle', tool_contract=None)


def _restored_message(body):
    if body['role'] != 'user':
        return body
    pending = (body.get('reply_status') in ('queued', 'answering', 'waiting', 'failed', 'needs_clarification')
               or body.get('routing_state') in ('received', 'classifying', 'needs_clarification', 'reply_failed')
               or body.get('action_status') in ('proposed', 'needs_authorization', 'applying', 'uncertain'))
    changes = {}
    if pending:
        changes.update(routing_state='dismissed', reply_status='dismissed', reason=RESTORE_REASON)
    if body['status'] == 'queued':
        changes.update(status='cancelled', reason=RESTORE_REASON)
    if body.get('action_status') in ('proposed', 'needs_authorization'):
        changes.update(action_status='dismissed', action_reason=RESTORE_REASON)
    elif body.get('action_status') == 'applying':
        changes.update(action_status='uncertain', action_reason=RESTORE_REASON)
    if body.get('action_run_required'):
        changes['action_run_required'] = False
    return _historical(body, **changes) if changes else body


def _restored_action(body):
    changes = {'run_required': False}
    if body['status'] == 'applying':
        changes.update(status='uncertain', reason=RESTORE_REASON)
    elif body['status'] in ('proposed', 'needs_authorization'):
        changes.update(status='dismissed', reason=RESTORE_REASON)
    return _historical(body, **changes)
