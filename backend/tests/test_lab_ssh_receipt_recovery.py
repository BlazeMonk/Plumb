"""Guard the final-receipt fallback for a stalled local SSH stream."""

import codecs
import io
import json
from contextlib import contextmanager
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from plumb.adapters import lab_ssh
from plumb.adapters.lab_ssh import SSHLab, RUNNER_PROTOCOL


def initial_state():
    return {'stdout': [], 'stderr': [], 'receipt': None, 'buffer': b'', 'pid': None,
            'decoders': {key: codecs.getincrementaldecoder('utf-8')('replace')
                         for key in ('stdout', 'stderr')}}


class StalledChannel:
    def recv_ready(self):
        return False

    def recv_stderr_ready(self):
        return False

    def exit_status_ready(self):
        return False

    def sendall(self, _data):
        raise AssertionError('No cancellation was requested in this test.')


class ExitAfterProbeChannel(StalledChannel):
    def __init__(self):
        self.calls = 0

    def exit_status_ready(self):
        self.calls += 1
        return self.calls > 1


class DelayedExitFramesChannel(StalledChannel):
    """Model Paramiko reporting exit before buffered frames become recv-ready."""

    def __init__(self, frame):
        self.frame = frame
        self.polls = 0

    def recv_ready(self):
        return self.polls >= 2

    def exit_status_ready(self):
        self.polls += 1
        return True

    def recv(self, _size):
        return json.dumps(self.frame).encode() + b'\n'


class ExitedChannelWithoutFrames(StalledChannel):
    def exit_status_ready(self):
        return True


class TimeoutCancellationChannel(StalledChannel):
    def __init__(self):
        self.sent = []

    def sendall(self, data):
        self.sent.append(data)


class ReceiptSFTP:
    def __init__(self, receipt):
        self.receipt = receipt

    def lstat(self, path):
        if path != '/tmp/lab-1.json':
            raise FileNotFoundError(path)
        data = json.dumps(self.receipt).encode()
        return SimpleNamespace(st_mode=0o100600, st_size=len(data))

    def open(self, path, mode):
        if path != '/tmp/lab-1.json' or mode != 'rb':
            raise FileNotFoundError(path)
        return io.BytesIO(json.dumps(self.receipt).encode())

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


class StalledRunnerReceiptTest(unittest.TestCase):
    def test_stalled_stream_recovers_matching_final_receipt(self):
        final = {'runner_protocol': RUNNER_PROTOCOL, 'operation_id': 'lab-1',
                 'event': 'finished', 'pid': 100, 'exit_code': 0,
                 'cleanup_confirmed': True, 'cancelled': False, 'error': None}
        state = initial_state()
        with patch.object(lab_ssh, 'RECEIPT_STALL_SECONDS', 0), \
                patch.object(lab_ssh, 'RECEIPT_PROBE_INTERVAL_SECONDS', 0):
            result = lab_ssh._read_frames(StalledChannel(), state, lambda: False, None,
                                           lambda: final)
        self.assertEqual(result['status'], 'succeeded')
        self.assertTrue(result['cleanup_confirmed'])
        self.assertEqual(result['runner_receipt'], final)
        self.assertFalse(result['output_complete'])
        self.assertTrue(result['receipt_recovered_after_stall'])

    def test_mismatched_receipt_is_not_accepted(self):
        wrong = {'runner_protocol': RUNNER_PROTOCOL, 'operation_id': 'lab-other',
                 'event': 'finished', 'exit_code': 0, 'cleanup_confirmed': True}
        state = initial_state()
        with patch.object(lab_ssh, 'RECEIPT_STALL_SECONDS', 0), \
                patch.object(lab_ssh, 'RECEIPT_DRAIN_AFTER_EXIT_SECONDS', 0), \
                patch.object(lab_ssh, 'RECEIPT_PROBE_INTERVAL_SECONDS', 0):
            result = lab_ssh._read_frames(ExitAfterProbeChannel(), state, lambda: False, None,
                                           lambda: None)
        self.assertEqual(result['status'], 'failed')
        self.assertFalse(result['cleanup_confirmed'])
        self.assertIn('missing', result['error'])

    def test_exit_race_consumes_delayed_final_receipt_frame(self):
        final = {'runner_protocol': RUNNER_PROTOCOL, 'operation_id': 'lab-1',
                 'event': 'finished', 'exit_code': 0, 'cleanup_confirmed': True}
        state = initial_state()
        with patch.object(lab_ssh, 'RECEIPT_DRAIN_AFTER_EXIT_SECONDS', 0.05):
            result = lab_ssh._read_frames(DelayedExitFramesChannel(final), state,
                                          lambda: False, None, None)
        self.assertEqual(result['status'], 'succeeded')
        self.assertTrue(result['cleanup_confirmed'])
        self.assertEqual(result['runner_receipt'], final)
        self.assertTrue(result['output_complete'])
        self.assertFalse(result['receipt_recovered_after_stall'])

    def test_exit_race_probes_final_receipt_after_drain(self):
        final = {'runner_protocol': RUNNER_PROTOCOL, 'operation_id': 'lab-1',
                 'event': 'finished', 'exit_code': 0, 'cleanup_confirmed': True}
        state = initial_state()
        with patch.object(lab_ssh, 'RECEIPT_DRAIN_AFTER_EXIT_SECONDS', 0):
            result = lab_ssh._read_frames(ExitedChannelWithoutFrames(), state,
                                          lambda: False, None, lambda: final)
        self.assertEqual(result['status'], 'succeeded')
        self.assertTrue(result['cleanup_confirmed'])
        self.assertEqual(result['runner_receipt'], final)
        self.assertFalse(result['output_complete'])
        self.assertFalse(result['receipt_recovered_after_stall'])
        self.assertTrue(result['receipt_recovered_after_exit'])

    def test_local_reader_cancels_after_a_deadline_and_reports_the_timeout(self):
        state = initial_state()
        channel = TimeoutCancellationChannel()
        with patch.object(lab_ssh, 'REMOTE_CANCELLATION_GRACE_SECONDS', 0.01):
            result = lab_ssh._read_frames(channel, state, lambda: False, None, None,
                                           execution_timeout_s=0.01)
        self.assertEqual(channel.sent, ['{"cancel":true}\n'])
        self.assertTrue(result['timed_out'])
        self.assertEqual(result['error_code'], 'command_timeout')
        self.assertEqual(result['effective_execution_timeout_s'], 0.01)
        self.assertFalse(result['cleanup_confirmed'])
        self.assertIn('execution deadline', result['error'])

    def test_reader_accepts_only_matching_final_runner_receipt(self):
        final = {'runner_protocol': RUNNER_PROTOCOL, 'operation_id': 'lab-1',
                 'event': 'finished', 'exit_code': 0, 'cleanup_confirmed': True}
        transport = SSHLab(SimpleNamespace(host='fixture'))
        sftp = ReceiptSFTP(final)

        @contextmanager
        def fake_sftp():
            yield sftp

        transport._sftp = fake_sftp
        envelope = {'runner_protocol': RUNNER_PROTOCOL, 'operation_id': 'lab-1',
                    'receipt_path': '/tmp/lab-1.json', 'runtime': None}
        self.assertEqual(transport._read_final_receipt(envelope), final)

        for receipt in (
            {'runner_protocol': 'legacy', 'operation_id': 'lab-1', 'event': 'finished'},
            {'runner_protocol': RUNNER_PROTOCOL, 'operation_id': 'lab-other', 'event': 'finished'},
            {'runner_protocol': RUNNER_PROTOCOL, 'operation_id': 'lab-1', 'event': 'started'},
        ):
            sftp.receipt = receipt
            self.assertIsNone(transport._read_final_receipt(envelope))


if __name__ == '__main__':
    unittest.main()
