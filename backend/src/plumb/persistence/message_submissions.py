"""A client retry refers to the original input, including its frozen task owner."""

import json

from plumb.persistence.conversation_messages import MESSAGES

SUBMISSIONS = 'message_submissions'


class MessageSubmissionConflict(ValueError):
    """A submission identity cannot be reused for a different input."""


def validate_submission_id(identifier):
    if identifier is not None and (not isinstance(identifier, str) or not identifier.strip()
                                   or len(identifier) > 128):
        raise ValueError('Submission ID must be non-empty text of at most 128 characters.')


def submitted_message(store, conversation_id, submission_id, text, agent_id):
    if submission_id is None:
        return None
    row = store._repo.load(SUBMISSIONS, _key(conversation_id, submission_id))
    if row is None:
        return None
    message = store._repo.load(MESSAGES, row[0]['message_id'])[0]
    if message['text'] != text or message['agent_id'] != agent_id:
        raise MessageSubmissionConflict('Submission ID already belongs to a different message.')
    return message


def record_submission(store, message, submission_id):
    if submission_id is None:
        return
    store._repo.save(SUBMISSIONS, _key(message['conversation_id'], submission_id), {
        'submission_id': submission_id, 'conversation_id': message['conversation_id'],
        'message_id': message['message_id'],
    }, 0)


def _key(conversation_id, submission_id):
    return json.dumps([conversation_id, submission_id], ensure_ascii=False)
