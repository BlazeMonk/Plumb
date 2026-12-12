"""Lossless UI frames shared by the exec and app-server transports.

Completed item text is authoritative: a renderer replaces its accumulated deltas rather
than printing a second copy. Raw protocol events remain the evidence archive's input.
"""

import json
import re
import threading
import time
import weakref
from copy import deepcopy

from plumb.executor.app_server_protocol import Notification

_PUBLISHERS_LOCK = threading.Lock()
_ACTIVE_PUBLISHERS: weakref.WeakSet['EventPublisher'] = weakref.WeakSet()


def _same_publisher(left, right) -> bool:
    if left is right:
        return True
    try:
        return bool(left == right)
    except Exception:
        return False


def flush_publishers(publish_runtime, *, only_if_due: bool = False) -> None:
    """Flush active EventPublisher buffers bound to ``publish_runtime``."""
    if publish_runtime is None:
        return
    with _PUBLISHERS_LOCK:
        targets = [pub for pub in _ACTIVE_PUBLISHERS if _same_publisher(pub._publish, publish_runtime)]
    for pub in targets:
        if only_if_due:
            pub.flush_if_due()
        else:
            pub.flush()


def _message_body(text: str):
    try:
        body = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r'```json\s*(.*?)```', text, re.DOTALL | re.IGNORECASE)
        if match is None:
            return None
        try:
            body = json.loads(match.group(1))
        except json.JSONDecodeError:
            return None
    return body if isinstance(body, dict) else None


def _narrate_message(text: str) -> str:
    body = _message_body(text)
    if body is None:
        return text
    parts = []
    narrative = body.get('progress_narrative')
    if isinstance(narrative, str) and narrative.strip():
        parts.append(narrative.strip())
    orders = body.get('next_work_orders')
    if isinstance(orders, list):
        parts.extend(f'{index}. {item.get("goal", "")}'
                     for index, item in enumerate(orders, 1) if isinstance(item, dict))
    if isinstance(body.get('work_order_id'), str):
        findings = body.get('findings') if isinstance(body.get('findings'), list) else []
        lead = str(findings[0]) if findings else ''
        parts.append(f"[{body['work_order_id']} · {body.get('status', '')}] {lead}".rstrip())
    return '\n\n'.join(part for part in parts if part.strip()) or text


def _stream_increment(covered: dict, output, stream: str) -> bytes:
    if output is None:
        return b''
    chunk = output[covered.get(stream, 0):]
    covered[stream] = len(output)
    return chunk


class EventPublisher:
    DELTA_FLUSH_INTERVAL_S = 0.05
    DELTA_FLUSH_BYTES = 4096

    def __init__(self, request):
        self._publish = request.publish_runtime
        self._seq = 0
        self._stdin = {}
        self._connection_warning = False
        self._message_phases = {}
        self._completed_items = {}
        self._pending_delta = None
        self._seen_delta_items = set()
        self._lock = threading.RLock()
        if self._publish is not None:
            with _PUBLISHERS_LOCK:
                _ACTIVE_PUBLISHERS.add(self)

    def _emit_now(self, kind, text, *, event='completed', **fields):
        with self._lock:
            self._seq += 1
            seq = self._seq
            self._publish({'phase': f'stream-{seq}', 'wall': time.time(),
                           'kind': kind, 'text': text, 'event': event, **fields})

    def flush(self):
        with self._lock:
            pending = self._pending_delta
            if pending is None:
                return
            self._pending_delta = None
            if self._publish is None:
                return
            _key, kind, fields, parts, _byte_len, _started = pending
            self._emit_now(kind, ''.join(parts), event='delta', **fields)

    def flush_if_due(self):
        with self._lock:
            pending = self._pending_delta
            if pending is None:
                return
            if (time.monotonic() - pending[5]) < self.DELTA_FLUSH_INTERVAL_S:
                return
            self.flush()

    def emit(self, kind, text, *, event='completed', **fields):
        if self._publish is None:
            return
        with self._lock:
            if event == 'delta' and isinstance(text, str):
                try:
                    key = (kind, tuple(sorted(fields.items())))
                except TypeError:
                    self.flush()
                    self._emit_now(kind, text, event=event, **fields)
                    return
                item_key = (kind, fields.get('thread_id'), fields.get('turn_id'), fields.get('item_id'))
                if item_key not in self._seen_delta_items:
                    self.flush()
                    self._seen_delta_items.add(item_key)
                    self._emit_now(kind, text, event=event, **fields)
                    return
                now = time.monotonic()
                text_bytes = len(text.encode('utf-8'))
                if self._pending_delta is not None:
                    if self._pending_delta[0] != key:
                        self.flush()
                    else:
                        p_key, p_kind, p_fields, parts, byte_len, started = self._pending_delta
                        parts.append(text)
                        byte_len += text_bytes
                        self._pending_delta = (p_key, p_kind, p_fields, parts, byte_len, started)
                        if byte_len >= self.DELTA_FLUSH_BYTES or (now - started) >= self.DELTA_FLUSH_INTERVAL_S:
                            self.flush()
                        return
                if text_bytes >= self.DELTA_FLUSH_BYTES:
                    self._emit_now(kind, text, event=event, **fields)
                    return
                self._pending_delta = (key, kind, fields, [text], text_bytes, now)
                return
            self.flush()
            self._emit_now(kind, text, event=event, **fields)

    def app_server(self, message):
        notification = Notification(message)
        method, params = notification.method, notification.params
        fields = {key: value for key, value in (
            ('thread_id', notification.thread_id), ('turn_id', notification.turn_id),
            ('item_id', notification.item_id)) if value is not None}
        deltas = {'item/agentMessage/delta': 'message',
                  'item/commandExecution/outputDelta': 'output',
                  'item/fileChange/outputDelta': 'output', 'item/plan/delta': 'plan'}
        if method in deltas:
            kind = deltas[method]
            if kind == 'message':
                fields['message_phase'] = self._message_phases.get(params.get('itemId'))
            self.emit(kind, params['delta'], event='delta', **fields)
        elif method in ('item/started', 'item/completed'):
            self.flush()
            for item in notification.items:
                self._app_item(item, method.rsplit('/', 1)[1], fields)
        elif method == 'turn/plan/updated':
            self.emit('plan', params.get('explanation') or '', plan=params.get('plan', []), **fields)
        elif method == 'item/commandExecution/terminalInteraction':
            item_id = params['itemId'] + ':stdin'
            self._stdin[item_id] = self._stdin.get(item_id, '') + params.get('stdin', '')
            self.emit('output', self._stdin[item_id], command='stdin',
                      **{**fields, 'item_id': item_id})
        elif method == 'item/mcpToolCall/progress':
            self.emit('status', params.get('message', ''), event='delta', **fields)
        elif method == 'turn/diff/updated':
            self.emit('output', params.get('diff', ''), **fields)
        elif method == 'error':
            self._app_error(params, fields)
        elif method in ('turn/started', 'turn/completed', 'thread/compacted'):
            self.flush()
            turn = notification.turn
            if method == 'turn/completed':
                for item in notification.items:
                    self._app_item(item, 'completed', fields)
            self.emit('status', turn.get('status', method), status=turn.get('status'), **fields)
            if method == 'turn/completed':
                self._connection_finished(turn, fields)

    def _app_error(self, params, fields):
        error = params.get('error', {})
        parts = [error.get('message'), error.get('additionalDetails')]
        text = '\n'.join(part for part in parts if isinstance(part, str) and part)
        retrying = params.get('willRetry') is True
        self._connection_warning = retrying
        # A retry notice is not a failed turn. Preserve the provider's reason and replace
        # one connection entry instead of filling the conversation with repeated warnings.
        self.emit('status' if retrying else 'error', text or 'Codex connection error',
                  status='retrying' if retrying else 'failed',
                  **{**fields, 'item_id': 'connection'})

    def _connection_finished(self, turn, fields):
        if not self._connection_warning:
            return
        self._connection_warning = False
        status = turn['status']
        if status == 'failed':
            self._app_error({'error': turn.get('error') or {'message': '本轮失败，重连已停止。'}}, fields)
            return
        text = ('连接已恢复，已收到本轮完成回执。' if status == 'completed'
                else '本轮已中断，重连已停止。')
        self.emit('status', text, status=status,
                  **{**fields, 'item_id': 'connection'})

    def _app_item(self, item, event, fields):
        kind = item['type']
        if kind in ('reasoning', 'userMessage'):
            return  # Internal model/input items stay in the raw archive, outside the chat projection.
        if event == 'completed':
            key = fields.get('thread_id'), fields.get('turn_id'), item['id']
            if self._completed_items.get(key) == item:
                return
            # A turn snapshot may be the only completion, or contain a later final text.
            self._completed_items[key] = deepcopy(item)
        fields = {**fields, 'item_id': item['id'], 'status': item.get('status')}
        if kind == 'agentMessage':
            self._message_phases[item['id']] = item.get('phase')
            self.emit('message', item.get('text', ''), event=event,
                      message_phase=item.get('phase'), **fields)
        elif kind == 'dynamicToolCall':
            # Codex 0.161 derives request.callId from this item's id. Preserve an explicit
            # callId when available, so clients need no tool-name/argument heuristics.
            item = {**item, 'callId': item.get('callId', item['id']), 'origin': 'codex'}
            fields['item_id'] = item['callId']
            self.emit('command', item['tool'], command=item['tool'], event=event, item=item, **fields)
        elif kind == 'commandExecution':
            self.emit('command', item['command'], event=event, command=item['command'], **fields)
            if event == 'completed':
                self.emit('output', item.get('aggregatedOutput') or '', event=event,
                          exit_code=item.get('exitCode'), **fields)
        elif kind == 'webSearch':
            self._web_search(item, event, fields)
        elif kind in ('contextCompaction', 'plan'):
            self.emit('plan' if kind == 'plan' else 'status', item.get('text', kind),
                      event=event, **fields)
        else:
            # Tool types can grow between CLI versions. Retain their lifecycle and payload.
            self.emit('status', kind, event=event, item=item, **fields)

    def _web_search(self, item, event, fields):
        action = item.get('action') or {}
        operation = action.get('type', 'search')
        if operation in ('openPage', 'open_page'):
            label, detail = '打开资料', action.get('url') or item.get('query', '')
        elif operation in ('findInPage', 'find_in_page'):
            label = '查找资料'
            detail = ' · '.join(value for value in (action.get('url'), action.get('pattern')) if value)
        else:
            label = '检索资料' if operation == 'search' else '网页工具'
            queries = action.get('queries') or [action.get('query') or item.get('query', '')]
            detail = ' · '.join(queries)
        text = f'{label}：{detail}' if detail else label
        # A lifecycle receipt records the requested action, not retrieved page content.
        self.emit('command', text, command=text, event=event, item=item,
                  search_action=action, **fields)


class _StreamPublisher(EventPublisher):
    def __init__(self, request):
        super().__init__(request)
        self._covered = {}
        self._buffer = b''
        self._submitted = False

    def drain(self, output) -> None:
        if self._publish is None or output is None:
            return
        self._buffer += _stream_increment(self._covered, output, stream='stdout')
        while b'\n' in self._buffer:
            line, _, self._buffer = self._buffer.partition(b'\n')
            self._emit_line(line)

    def _emit_line(self, line):
        try:
            event = json.loads(line)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return  # Only the final strict parser decides whether a broken stream is usable.
        if not isinstance(event, dict):
            return
        self._connection_event(event)
        if event.get('type') in ('turn.started', 'turn.completed') and not self._submitted:
            self.flush()
            self._publish({'phase': 'input_submitted'})
            self._submitted = True
        if not isinstance(event.get('item'), dict):
            return
        item, lifecycle = event['item'], event.get('type', '').split('.')[-1]
        fields = {'item_id': item.get('id'), 'status': item.get('status')}
        if item.get('type') == 'command_execution' and lifecycle == 'started':
            self.emit('command', item.get('command', ''), event=lifecycle, **fields)
        elif item.get('type') == 'command_execution' and lifecycle == 'completed':
            self.emit('output', item.get('aggregated_output', ''), event=lifecycle,
                      exit_code=item.get('exit_code'), **fields)
        elif item.get('type') == 'agent_message' and lifecycle == 'completed':
            self.emit('message', item.get('text', ''), event=lifecycle, **fields)
        elif item.get('type') == 'web_search':
            self._web_search(item, lifecycle, fields)

    def _connection_event(self, event):
        kind = event.get('type')
        if kind == 'error':
            self._connection_warning = True
            self.emit('status', event.get('message', 'Codex connection warning'),
                      item_id='connection', status='retrying')
        elif kind == 'turn.completed' and self._connection_warning:
            self.emit('status', '连接已恢复，已收到本轮完成回执。',
                      item_id='connection', status='completed')
        elif kind == 'turn.failed':
            detail = event.get('error') or {}
            text = detail.get('message') if isinstance(detail, dict) else str(detail)
            self.emit('error', text or event.get('message') or 'Codex turn failed',
                      item_id='connection', status='failed')
