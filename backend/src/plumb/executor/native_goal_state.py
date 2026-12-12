"""Attempt-local turn routing for a fresh native goal thread.

The provider's thread totals meter the entire attempt. Individual turns retain their
own output so a late research completion cannot replace the explicit Delivery turn.
"""

from dataclasses import replace

from plumb.contracts import SessionResult
from plumb.executor.app_server_protocol import Notification, TOKEN_FIELDS, token_counts
from plumb.executor.app_server_state import TurnState
from plumb.executor.codex import CodexOutputError, _event_lines, _parse_output_text
from plumb.executor.usage_diagnostics import usage_diagnostics


NON_TOOL_ITEMS = {'agentMessage', 'userMessage', 'reasoning', 'plan', 'contextCompaction'}


class NativeGoalState(TurnState):
    def __init__(self, request):
        super().__init__(request)
        self.turns = {}
        self.tools = {}
        self.completed_turns = []
        self.final_turn_id = None
        self.goal = None
        self.goal_observed = False
        self.usage_turns = set()
        self.counters_consistent = True
        self.automatic = {}
        self.explicit_starting = False
        self.stage = 'research'
        resume = request.native_goal_resume or {}
        baseline = token_counts(resume.get('usage_total'))
        if resume.get('usage_complete') is True and baseline is not None:
            self.baseline, self.usage_complete = baseline, True
            self.baseline_source = 'native_resume_receipt'

    def notification(self, message):
        event = Notification(message)
        if event.thread_id != self.thread_id:
            return
        method = event.method
        if method in ('thread/goal/updated', 'thread/goal/cleared'):
            self.goal = event.params.get('goal')
            self.goal_observed = True
            self.publisher.emit('status', 'Native goal: ' + (
                self.goal['status'] if self.goal else 'cleared'), native_goal=True)
            return
        if method == 'thread/tokenUsage/updated':
            self._usage(event)
            return
        if method == 'error':
            # Connection notices belong to the thread, not to a newly inferred turn.
            self.publisher.app_server(message)
            return
        turn_id = event.turn_id
        if not turn_id or not method.startswith(('turn/', 'item/')):
            if method == 'thread/compacted':
                self.publisher.app_server(message)
            return
        turn = self.ensure_turn(turn_id)
        turn.notification(message)
        for item in event.items:
            if item.get('type') not in NON_TOOL_ITEMS:
                self.tools[turn_id].add(item['id'])
        if method == 'turn/completed' and turn_id not in self.completed_turns:
            self.completed_turns.append(turn_id)
            self._publish_turn(turn_id, 'completed')
        if turn_id == self.turn_id:
            self._select(turn_id)

    def ensure_turn(self, turn_id):
        if turn_id not in self.turns:
            turn = TurnState(self.request)
            turn.thread_id, turn.turn_id, turn.starting = self.thread_id, turn_id, True
            turn.publisher = self.publisher
            self.turns[turn_id], self.tools[turn_id] = turn, set()
            self.automatic[turn_id] = not self.explicit_starting
            self._select(turn_id)
            self._publish_turn(turn_id, 'started')
        return self.turns[turn_id]

    def _publish_turn(self, identifier, event):
        if self.request.publish_runtime is None:
            return
        turn = self.turns[identifier]
        self.request.publish_runtime({'phase': 'native-goal-turn', 'event': event,
            'thread_id': self.thread_id, 'turn_id': identifier, 'stage': self.stage,
            'automatic': self.automatic[identifier], 'tool_count': len(self.tools[identifier]),
            'status': turn.completed['status'] if turn.completed else 'inProgress'})

    def _select(self, turn_id):
        turn = self.turns[turn_id]
        self.turn_id, self.starting = turn_id, True
        self.completed = turn.completed
        self.final_text, self.fallback_text = turn.final_text, turn.fallback_text

    def _usage(self, event, *, restored=False):
        usage = event.params.get('tokenUsage', {})
        total = token_counts(usage.get('total'))
        turn_id = event.usage_turn_id
        if not turn_id or total is None:
            return
        if turn_id not in self.turns:
            if self.request.thread_id and not self.turns and not self.explicit_starting:
                self.baseline, self.total, self.usage_complete = total, total, True
                self.baseline_source = 'restored_thread_total'
            # Current-turn usage can precede turn/start's acknowledgement. Once its
            # identity is known, final raw replay counts it against the existing baseline.
            return
        if self.total is not None and any(total[key] < self.total[key] for key in TOKEN_FIELDS):
            self.usage_complete = False
            self.counters_consistent = False
            return
        self.total = total
        self.usage_turns.add(turn_id)
        if self.baseline is None:
            last = token_counts(usage.get('last'))
            if last is not None:
                self.baseline = {key: total[key] - last[key] for key in TOKEN_FIELDS}
                self.baseline_source = 'last_usage_derived'

    def active_turns(self):
        return [identifier for identifier, turn in self.turns.items() if turn.completed is None]

    def delivery_candidate(self, turn_id):
        turn = self.turns[turn_id]
        text = turn.select_answer()
        if text is None:
            return False
        try:
            body = _parse_output_text(text)
        except CodexOutputError:
            return False
        # This only notices an intended submission. The Kernel still owns validation.
        required = self.request.output_schema.get('required', ())
        return bool(required and all(name in body for name in required))

    def result(self, raw, stopped=None):
        identifier = self.final_turn_id or self.turn_id
        if identifier is None:
            usage = self.usage(bool(stopped))
            return SessionResult(self.request.task_id, None, usage,
                                 raw_events=_event_lines(raw), stop_reason=stopped,
                                 thread_id=self.thread_id,
                                 usage_diagnostics=usage_diagnostics(self, usage, stopped, native_goal=True))
        turn = self.turns[identifier]
        result = turn.result(raw, stopped)
        if (stopped is not None and stopped != 'timeout'
                and turn.completed and turn.completed.get('status') == 'completed'):
            # A shutdown/cancel race can happen after the model has already completed and
            # returned a full structured object. Recover only that confirmed object; late
            # timeouts, drafts, partial replies and invalid JSON remain interrupted results.
            text = turn.select_answer()
            try:
                output = _parse_output_text(text)
            except CodexOutputError:
                output = None
            if output is not None:
                result = replace(result, stop_reason=None, output=output,
                                  output_error=None, final_text=text)
        usage = self.usage(bool(stopped))
        complete = usage.complete and set(self.turns) <= self.usage_turns
        usage = replace(usage, complete=complete)
        return replace(result, usage=usage,
                       usage_diagnostics=usage_diagnostics(self, usage, stopped, native_goal=True))
