"""Conversation transport stays available independently of research execution."""

import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, StrictBool

from plumb.api.responses import success


class ConversationBody(BaseModel):
    model_config = ConfigDict(extra='forbid')
    title: str = ''


class MessageBody(BaseModel):
    model_config = ConfigDict(extra='forbid')
    text: str
    submission_id: str | None = None
    agent_id: str | None = None


class ResponseBody(BaseModel):
    model_config = ConfigDict(extra='forbid')
    owner_id: str


class CancelResponseBody(ResponseBody):
    turn_id: str


class ConversationActionBody(BaseModel):
    model_config = ConfigDict(extra='forbid')
    action: Literal['start', 'continue', 'pause', 'stop']
    text: str = ''
    settings: dict | None = None
    goal_criteria: tuple[str, ...] = ()
    goal_mode: StrictBool = False
    message_id: str | None = None
    proposal_turn_id: str | None = None


def add_conversation_routes(app, service):
    @app.get('/conversations')
    def conversations():
        return success(service.list_conversations())

    @app.post('/conversations')
    def create(body: ConversationBody):
        return success(service.new_conversation(title=body.title))

    @app.get('/conversations/{conversation_id}')
    def open_conversation(conversation_id: str):
        return success(service.open_conversation(conversation_id))

    @app.post('/conversations/{conversation_id}/messages')
    def message(conversation_id: str, body: MessageBody):
        return success(service.post_message(
            conversation_id, body.text, agent_id=body.agent_id, submission_id=body.submission_id))

    @app.post('/conversations/{conversation_id}/respond')
    def respond(conversation_id: str, body: ResponseBody):
        return success(service.respond_conversation(conversation_id, owner_id=body.owner_id))

    @app.get('/conversations/{conversation_id}/stream')
    def stream(conversation_id: str, cursor: str | None = None):
        return success(service.conversation_stream(
            conversation_id, cursors=json.loads(cursor) if cursor else None))

    _add_message_controls(app, service)
    _add_actions(app, service)


def _add_message_controls(app, service):
    @app.post('/conversations/{conversation_id}/messages/{message_id}/retry')
    def retry(conversation_id: str, message_id: str):
        return success(service.retry_message(conversation_id, message_id))

    @app.post('/conversations/{conversation_id}/messages/{message_id}/dismiss')
    def dismiss(conversation_id: str, message_id: str):
        return success(service.dismiss_message(conversation_id, message_id))

    @app.post('/conversations/{conversation_id}/response/cancel')
    def cancel(conversation_id: str, body: CancelResponseBody):
        return success(service.cancel_conversation_response(
            conversation_id, body.turn_id, owner_id=body.owner_id))


def _add_actions(app, service):
    @app.post('/conversations/{conversation_id}/actions')
    def action(conversation_id: str, body: ConversationActionBody):
        result = service.request_conversation_action(conversation_id, **body.model_dump())
        if result.get('run_required'):
            result = {**result, 'scheduling': service.enqueue_conversation_action(result['action_id'])}
        return success(result)
