"""Link explicit conversation actions to durable dispatch without replaying their controls."""


def action_for_dispatch(store, action_id, task_id):
    action, _ = store._repo.load('conversation_actions', action_id)
    if action['task_id'] != task_id or action['status'] != 'applied' or action['action'] not in ('start', 'continue'):
        raise ValueError('This conversation action cannot schedule this task.')
    return action


def acknowledge_dispatch(store, action_id, *, dispatch_id):
    action, revision = store._repo.load('conversation_actions', action_id)
    if action.get('dispatch_id'):
        return
    state = 'scheduled'
    store._repo.save('conversation_actions', action_id, {
        **action, 'dispatch_status': state, 'dispatch_id': dispatch_id, 'run_required': False}, revision)
    message, message_revision = store._repo.load('conversation_messages', action['message_id'])
    store._repo.save('conversation_messages', action['message_id'], {
        **message, 'action_dispatch_status': state, 'action_run_required': False}, message_revision)
