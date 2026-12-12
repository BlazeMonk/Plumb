"""Unread conversation intent fences new research without cancelling healthy experts."""

from plumb.persistence.dialogue_state import pending_dialogue_inputs


def active_dialogues(store):
    return [body for _, body, _ in store._repo.list_collection('dialogue_runtimes')
            if body['status'] in ('running', 'cleanup_pending')]


def input_wait_reason(store, task_id):
    if pending_dialogue_inputs(store, task_id):
        return '等待 Lead 处理新消息；现有专家继续，未解决的输入可重试或忽略。'
    return None


def input_snapshot(store, task_id):
    # Include resolved arrivals too: classification may finish while an older plan is still running.
    return tuple((identifier, revision) for identifier, body, revision
                 in store._repo.list_collection('conversation_messages', task_id=task_id)
                 if body.get('routing_state') is not None)


def lead_wait_reason(store, task_id):
    conversations = [body for _, body, _ in store._repo.list_collection('conversations')
                     if task_id in linked_tasks(body)]
    linked = {task_id}
    for conversation in conversations:
        linked.update(linked_tasks(conversation))
    owners = {row['conversation_id'] for row in conversations}
    # A question posted before the first task keeps its null task binding after that task starts.
    if any(row['task_id'] in linked or row['conversation_id'] in owners
           for row in active_dialogues(store)):
        return 'Waiting for this conversation\'s active Lead reply or confirmed cleanup.'
    if any(row.record.role == 'lead' and row.record.task_id in linked
           for row in store.list_inflight_sessions()):
        return 'Waiting for this conversation\'s active research Lead.'
    return None


def linked_tasks(conversation):
    return {row['task_id'] for row in conversation.get('linked_tasks', ())} | {conversation.get('task_id')}


def reserved_capacity_reason(store, task_id, policy, sessions, dialogues, provider_capacity):
    conversations = [body for _, body, _ in store._repo.list_collection('conversations')]
    if not conversations:
        return None
    lead_active = any(row.role == 'lead' for row in sessions) or bool(dialogues)
    if not lead_active and policy.max_inflight > 1 and len(sessions) >= policy.max_inflight - 1:
        return 'Waiting for expert capacity; one configured slot is reserved for Lead responses.'
    provider_sessions = [row for row in sessions if row.provider_id in (policy.provider_id, 'default', 'unknown')]
    provider_lead = any(row.role == 'lead' for row in provider_sessions) or any(
        row['provider_id'] in (policy.provider_id, 'default', 'unknown') for row in dialogues)
    if not provider_lead and provider_capacity > 1 and len(provider_sessions) >= provider_capacity - 1:
        return 'Waiting for provider expert capacity; one configured slot is reserved for Lead responses.'
    if not any(task_id in linked_tasks(row) for row in conversations):
        return None
    owned = [row for row in sessions if row.task_id == task_id]
    if (policy.max_inflight_per_task > 1 and len(owned) >= policy.max_inflight_per_task - 1
            and not any(row.role == 'lead' for row in owned)
            and not any(row['task_id'] == task_id for row in dialogues)):
        return 'Waiting for task expert capacity; one configured slot is reserved for its Lead.'
    return None
