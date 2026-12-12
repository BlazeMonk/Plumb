"""A model proposal cannot execute after newer user input changes its conversation basis."""

from plumb.persistence.conversation_messages import MESSAGES
from plumb.persistence.dialogue_state import conversation_messages


def proposal_source(store, message):
    proposal = message['action_proposal']
    turn_id = message['dialogue_turn_id']
    turn = store._repo.load('conversation_turns', turn_id)[0] if turn_id else None
    return {'message_id': message['message_id'], 'text': message['text'],
            'goal_criteria': proposal['acceptance'], 'proposal': proposal,
            'task_id': message['frozen_task_id'], 'task_revision': message['frozen_task_revision'],
            'goal_epoch': message['frozen_goal_epoch'], 'proposal_turn_id': turn_id,
            # This ID is reserved atomically with the input claim, before any later messages.
            'proposal_input_frontier': turn['reply_id'] if turn else None}


def latest_action(prior, message_id, proposal_turn_id):
    candidates = [row for row in prior if message_id and row['message_id'] == message_id
                  and row.get('proposal_turn_id') == proposal_turn_id]
    return max(candidates, key=lambda row: _sequence(row['action_id'])) if candidates else None


def fence_proposal(service, store, conversation_id, source, prior):
    if not source.get('proposal_turn_id'):
        return None
    messages = [row for _, row, _ in conversation_messages(store, conversation_id)]
    frontier = _sequence(source['proposal_input_frontier'])
    later = [row['message_id'] for row in messages if row['role'] == 'user'
             and row.get('audience') == 'lead' and _sequence(row['message_id']) > frontier]
    peers = [row for row in messages if row.get('dialogue_turn_id') == source['proposal_turn_id']
             and row.get('routing_state') == 'action_proposal'
             and row.get('action_status') in ('proposed', 'needs_authorization')]
    if not later and len(peers) < 2:
        return None
    reason = ('收到较新的输入，旧动作未执行；Lead 将结合最新消息重新判断原请求。' if later else
              '本轮包含多个研究动作，尚未执行；请明确要先执行哪一项，其余请求仍保留。')
    state = 'superseded' if later else 'needs_clarification'
    results = [_record_fence(service, store, conversation_id, row, prior, state, reason, later)
               for row in peers]
    return next(row for row in results if row['message_id'] == source['message_id'])


def _record_fence(service, store, conversation_id, message, prior, state, reason, later):
    existing = latest_action(prior, message['message_id'], message['dialogue_turn_id'])
    identifier = existing['action_id'] if existing else service._ids.mint('action')
    saved = store._repo.load('conversation_actions', identifier)
    source = proposal_source(store, message)
    body = {**(saved[0] if saved else {}), **source, 'action_id': identifier,
            'conversation_id': conversation_id, 'action': source['proposal']['action'],
            'status': state, 'reason': reason, 'run_required': False,
            'source_task_id': source['task_id'], 'fenced_by_message_ids': later,
            'created_at': existing['created_at'] if existing else service._kernel._clock.now(),
            'finished_at': service._kernel._clock.now()}
    store._repo.save('conversation_actions', identifier, body, saved[1] if saved else 0)
    original, revision = store._repo.load(MESSAGES, message['message_id'])
    requeue = state == 'superseded'
    store._repo.save(MESSAGES, message['message_id'], {**original,
        'routing_state': 'received' if requeue else 'needs_clarification',
        'reply_status': 'queued' if requeue else 'needs_clarification', 'reason': reason,
        'action_status': state, 'action_reason': reason, 'action_id': identifier,
        'action_run_required': False}, revision)
    return body


def _sequence(identifier):
    return int(identifier.rsplit('-', 1)[1])
