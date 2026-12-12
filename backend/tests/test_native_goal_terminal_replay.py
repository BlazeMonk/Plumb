"""A terminal answer must survive an already-cancelled app-server shutdown."""

import json
import unittest

from plumb.contracts.executor import SessionRequest
from plumb.executor.native_goal_runtime import replay_terminal_content
from plumb.executor.native_goal_state import NativeGoalState


class NativeGoalTerminalReplayTest(unittest.TestCase):
    def test_terminal_replay_observes_last_completed_answer_without_inventing_content(self):
        request = SessionRequest(
            task_id='task',
            session_dir='.',
            taskpack_path='.',
            prompt='',
            output_schema={'type': 'object', 'required': ('work_order_id', 'status')},
            thread_id='thread',
            role='expert',
            tool_profile='structured',
        )
        state = NativeGoalState(request)
        state.thread_id = 'thread'

        completed = {
            'method': 'turn/completed',
            'params': {
                'threadId': 'thread',
                'turnId': 'turn',
                'turn': {
                    'id': 'turn',
                    'status': 'completed',
                    'error': None,
                    'items': [{
                        'type': 'agentMessage',
                        'id': 'final',
                        'phase': None,
                        'text': json.dumps({'work_order_id': 'wo-1', 'status': 'partial'}),
                        'startedAtMs': 1,
                        'completedAtMs': 2,
                    }],
                },
            },
        }

        replay_terminal_content((completed,), state)

        terminal = state.turns['turn']
        self.assertEqual(terminal.select_answer(), json.dumps({'work_order_id': 'wo-1', 'status': 'partial'}))
        result = state.result('', stopped='cancelled')
        self.assertIsNone(result.stop_reason)
        self.assertEqual(result.output, {'work_order_id': 'wo-1', 'status': 'partial'})


if __name__ == '__main__':
    unittest.main()
