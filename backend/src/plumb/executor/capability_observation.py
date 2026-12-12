"""Target-free self-check timing and diagnostics; never a research-session budget."""

from datetime import datetime, timezone
import math
import time


def positive_seconds(value):
    seconds = float(value)
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError('Observation seconds must be positive and finite.')
    return seconds


class ObservationWindow:
    def __init__(self, seconds=90):
        self.seconds = seconds
        self.started_at = datetime.now(timezone.utc).isoformat()
        self.started = time.monotonic()
        self.cancel_requested = False

    def is_cancelled(self):
        # Elapsed time alone does not prove the executor observed a cancellation request.
        if time.monotonic() - self.started >= self.seconds:
            self.cancel_requested = True
        return self.cancel_requested

    def snapshot(self):
        return {'seconds': self.seconds, 'started_at': self.started_at,
                'elapsed_seconds': round(time.monotonic() - self.started, 3),
                'includes_startup': True, 'cancel_requested': self.cancel_requested}


def record_result(receipt, result, observation):
    if result is None:
        return
    receipt['executor_result'] = {
        'stop_reason': result.stop_reason, 'has_output_error': bool(result.output_error),
        'has_final_text': bool(result.final_text),
        **{key: getattr(result, key) for key in ('thread_id', 'turn_id') if getattr(result, key)}}
    if observation.cancel_requested and result.stop_reason == 'cancelled':
        receipt['failure_code'] = 'observation_window_elapsed'
        receipt['reason'] = ('The self-check observation window elapsed (including startup); '
                             'its cancellation request stopped the executor. '
                             'This does not establish a provider or tool refusal.')
