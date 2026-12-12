"""Invalid-tool-argument streak handling for app-server host calls."""

import unittest

from plumb.executor.base import ExecutorError
from plumb.executor.host_calls import (
    EMPTY_ARTIFACT_FAILURE_LIMIT,
    MAX_PROTOCOL_FAILURES,
    SAME_ARGUMENT_FAILURE_LIMIT,
    _check_repeated_failure,
)


class _State:
    def __init__(self):
        self.invalid_tool_calls = {}
        self.invalid_tool_call_counts = {}
        self.invalid_tool_call_ids = set()
        self.successful_tool_call_ids = set()
        self.successful_tool_calls = {}


class HostCallArgumentStreakTest(unittest.TestCase):
    @staticmethod
    def _params(call_id='call-1', tool='plumb_artifact_submit', arguments=None):
        return {'tool': tool, 'callId': call_id, 'arguments': arguments or {}}

    @staticmethod
    def _invalid_output():
        return {
            'code': 'invalid_tool_arguments',
            'deterministic': True,
            'error': "missing ['relative_path', 'media_type', 'evidence_refs']",
            'validation': {'missing': ['relative_path', 'media_type', 'evidence_refs']},
        }

    def test_identical_new_empty_artifact_calls_stop_at_limit(self):
        self.assertGreaterEqual(EMPTY_ARTIFACT_FAILURE_LIMIT, 10)
        self.assertGreaterEqual(MAX_PROTOCOL_FAILURES, 10)
        state = _State()
        for idx in range(1, EMPTY_ARTIFACT_FAILURE_LIMIT):
            _check_repeated_failure(state, self._params(f'call-{idx}'), self._invalid_output(), False)
        with self.assertRaisesRegex(ExecutorError, 'Repeated invalid arguments'):
            _check_repeated_failure(
                state,
                self._params(f'call-{EMPTY_ARTIFACT_FAILURE_LIMIT}'),
                self._invalid_output(),
                False,
            )

    def test_nonempty_invalid_calls_allow_ten_attempts_before_fail(self):
        self.assertGreaterEqual(SAME_ARGUMENT_FAILURE_LIMIT, 10)
        state = _State()
        invalid = self._invalid_output()
        for idx in range(1, SAME_ARGUMENT_FAILURE_LIMIT):
            _check_repeated_failure(
                state,
                self._params(f'call-{idx}', arguments={'source': {}}),
                invalid,
                False,
            )
        with self.assertRaisesRegex(ExecutorError, 'Repeated invalid arguments'):
            _check_repeated_failure(
                state,
                self._params(f'call-{SAME_ARGUMENT_FAILURE_LIMIT}', arguments={'source': {}}),
                invalid,
                False,
            )

    def test_new_same_tool_success_resets_only_that_tool(self):
        state = _State()
        invalid = self._invalid_output()
        _check_repeated_failure(state, self._params('call-1'), invalid, False, failure_limit=3)
        _check_repeated_failure(
            state,
            self._params('call-2', arguments={'relative_path': 'report.md', 'media_type': 'text/markdown'}),
            {'status': 'succeeded'},
            True,
            failure_limit=3,
        )
        _check_repeated_failure(state, self._params('call-3'), invalid, False, failure_limit=3)
        _check_repeated_failure(state, self._params('call-4'), invalid, False, failure_limit=3)
        with self.assertRaisesRegex(ExecutorError, 'Repeated invalid arguments'):
            _check_repeated_failure(state, self._params('call-5'), invalid, False, failure_limit=3)
        self.assertEqual(state.successful_tool_calls['plumb_artifact_submit'], 'call-2')

    def test_replayed_success_id_does_not_reset_new_failure(self):
        state = _State()
        invalid = self._invalid_output()
        _check_repeated_failure(state, self._params('call-1'), invalid, False, failure_limit=3)
        _check_repeated_failure(
            state,
            self._params('call-2', arguments={'relative_path': 'report.md'}),
            {'status': 'succeeded'},
            True,
            failure_limit=3,
        )
        _check_repeated_failure(state, self._params('call-3'), invalid, False, failure_limit=3)
        _check_repeated_failure(
            state,
            self._params('call-2', arguments={'relative_path': 'report.md'}),
            {'status': 'succeeded'},
            True,
            failure_limit=3,
        )
        _check_repeated_failure(state, self._params('call-4'), invalid, False, failure_limit=3)
        with self.assertRaisesRegex(ExecutorError, 'Repeated invalid arguments'):
            _check_repeated_failure(state, self._params('call-5'), invalid, False, failure_limit=3)

    def test_other_tool_success_does_not_reset_streak(self):
        state = _State()
        invalid = self._invalid_output()
        _check_repeated_failure(state, self._params('call-1'), invalid, False, failure_limit=3)
        _check_repeated_failure(
            state,
            self._params('call-2', tool='plumb_session_read', arguments={'path': 'taskpack.json'}),
            {'status': 'succeeded'},
            True,
            failure_limit=3,
        )
        _check_repeated_failure(state, self._params('call-3'), invalid, False, failure_limit=3)
        with self.assertRaisesRegex(ExecutorError, 'Repeated invalid arguments'):
            _check_repeated_failure(state, self._params('call-4'), invalid, False, failure_limit=3)

    def test_same_tool_non_success_does_not_reset_streak(self):
        state = _State()
        invalid = self._invalid_output()
        _check_repeated_failure(state, self._params('call-1'), invalid, False, failure_limit=3)
        _check_repeated_failure(
            state,
            self._params('call-2', arguments={'relative_path': 'report.md'}),
            {'status': 'blocked'},
            False,
            failure_limit=3,
        )
        _check_repeated_failure(state, self._params('call-3'), invalid, False, failure_limit=3)
        with self.assertRaisesRegex(ExecutorError, 'Repeated invalid arguments'):
            _check_repeated_failure(state, self._params('call-4'), invalid, False, failure_limit=3)

    def test_same_invalid_call_replay_is_harmless(self):
        state = _State()
        _check_repeated_failure(state, self._params('call-1'), self._invalid_output(), False)
        _check_repeated_failure(state, self._params('call-1'), self._invalid_output(), False)
        self.assertEqual(len(state.invalid_tool_calls), 1)

    def test_equivalent_json_arguments_share_one_streak(self):
        state = _State()
        invalid = self._invalid_output()
        first = {'a': 1, 'b': 2}
        second = {'b': 2, 'a': 1}
        for idx in range(1, SAME_ARGUMENT_FAILURE_LIMIT):
            args = first if idx % 2 else second
            _check_repeated_failure(
                state,
                self._params(f'call-{idx}', arguments=args),
                invalid,
                False,
            )
        with self.assertRaisesRegex(ExecutorError, 'Repeated invalid arguments'):
            _check_repeated_failure(
                state,
                self._params(f'call-{SAME_ARGUMENT_FAILURE_LIMIT}', arguments=second),
                invalid,
                False,
            )


if __name__ == '__main__':
    unittest.main()
