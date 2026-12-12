"""One live input awaiting ACK while the owning runtime continues its normal FIFO pump."""

import time

from plumb.executor.app_server_transport import RpcError
from plumb.executor.codex import CodexError


class Steering:
    def __init__(self, runtime):
        self.runtime = runtime
        self.pending = None
        self.attempted = set()
        self.retired = set()

    def start(self, message):
        runtime = self.runtime
        self.attempted.add(message['id'])
        fields = {'message_id': message['id'], 'thread_id': runtime.state.thread_id,
                  'turn_id': runtime.state.turn_id}
        receipt = runtime.transport.publish({'phase': 'input_steer', 'event': 'sending', **fields})
        fields['attempt_id'] = getattr(receipt, 'id', None)
        started, timeout = time.monotonic(), runtime.policy.rpc_timeout_s
        self.pending = {'fields': fields, 'started': started, 'deadline': started + timeout,
                        'rpc': {'method': 'turn/steer', 'request_id': None, 'timeout_s': timeout,
                                'sent_at': time.time(), 'first_receive_s': None,
                                'messages_received': 0, 'acknowledged': False}}
        try:
            identifier = runtime.transport.send('turn/steer', {
                'threadId': fields['thread_id'], 'expectedTurnId': fields['turn_id'],
                'input': [{'type': 'text', 'text': message['text']}]}, watch_response=True)
            self.pending['rpc']['request_id'] = identifier
        except Exception as error:
            self._failure_context()
            self.abort('send_failed', cause=error)
            raise

    def check(self):
        if self.pending is None:
            return
        pending = self.pending
        received_at, expired = self.runtime.transport.response_deadline(
            pending['rpc']['request_id'], pending['deadline'])
        if received_at is not None:
            pending['rpc']['response_received_s'] = received_at - pending['started']
        if expired:
            from plumb.executor.app_server import ProtocolTimeout

            error = ProtocolTimeout('turn/steer', pending['rpc']['timeout_s'])
            previous = self.runtime.phase, self.runtime.rpc, self.runtime.rpc_started
            self._failure_context()
            self.abort('protocol_timeout', cause=error)
            self.runtime.phase, self.runtime.rpc, self.runtime.rpc_started = previous
            self.runtime.state.publisher.emit(
                'status', f'Ignored timed-out turn/steer ({pending["rpc"]["timeout_s"]:g}s); continuing turn.')
            return

    def observe(self):
        if self.pending is None:
            return
        rpc = self.pending['rpc']
        if rpc['first_receive_s'] is None:
            rpc['first_receive_s'] = time.monotonic() - self.pending['started']
        rpc['messages_received'] += 1

    def receive(self, message):
        identifier = message['id']
        if identifier in self.retired:
            return True  # A late/duplicate ACK cannot confirm an abandoned input.
        if self.pending is None or identifier != self.pending['rpc']['request_id']:
            return False
        if self.runtime._cancelled():
            from plumb.executor.app_server import _Cancelled

            error = _Cancelled()
            self._failure_context()
            self.abort('cancelled', cause=error)
            raise error
        if self.runtime._timed_out():
            from plumb.executor.app_server import _TimedOut

            error = _TimedOut()
            self._failure_context()
            self.abort('timeout', cause=error)
            raise error
        self.check()
        if self.pending is None:
            return True
        self.pending['rpc']['acknowledged'] = True
        try:
            if 'error' in message:
                raise RpcError('turn/steer', message['error'])
            if 'result' not in message:
                raise CodexError('Codex app-server turn/steer response has no result')
            if not isinstance(message['result'], dict):
                raise CodexError('Codex app-server turn/steer response result is not an object')
        except Exception as error:
            previous = self.runtime.phase, self.runtime.rpc, self.runtime.rpc_started
            self._failure_context()
            self.abort('rejected' if isinstance(error, RpcError) else 'invalid_response', cause=error)
            if isinstance(error, RpcError):
                self.runtime.phase, self.runtime.rpc, self.runtime.rpc_started = previous
                return True  # The input owner, not the transport, decides any retry.
            raise
        pending = self._retire()
        self.runtime.transport.publish({'phase': 'input_steer', 'event': 'acknowledged',
            **pending['fields'], 'ack_turn_id': message['result'].get('turnId'),
            'rpc': pending['rpc']})
        if self.runtime.request.input_delivered is not None:
            self.runtime.request.input_delivered(pending['fields']['message_id'])
        return True

    def abort(self, reason, *, cause=None):
        if self.pending is None:
            return
        pending = self._retire()
        try:
            self.runtime.transport.publish({'phase': 'input_steer', 'event': 'failed',
                **pending['fields'], 'reason': reason, 'rpc': pending['rpc']})
        except Exception as publication_error:
            if cause is not None:
                raise cause from publication_error
            raise

    def _failure_context(self):
        self.runtime.phase = 'turn/steer'
        self.runtime.rpc = self.pending['rpc']
        self.runtime.rpc_started = self.pending['started']

    def _retire(self):
        pending, self.pending = self.pending, None
        pending['rpc']['elapsed_s'] = time.monotonic() - pending['started']
        identifier = pending['rpc']['request_id']
        if identifier is not None:
            self.retired.add(identifier)
            self.runtime.transport.forget_response(identifier)
        return pending
