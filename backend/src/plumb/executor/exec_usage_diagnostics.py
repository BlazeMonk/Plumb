"""Describe exec JSONL metering observations without changing its accounting rules."""


_TOKEN_FIELDS = ('input_tokens', 'cached_input_tokens', 'output_tokens')


def exec_usage_diagnostics(events, usage, *, stopped=False, executor_error=False):
    completions = [event for event in events if event.get('type') == 'turn.completed']
    incomplete = sum(_incomplete_receipt(event) for event in completions)
    observations = (
        ('no_completed_turn_usage', not completions),
        ('incomplete_turn_usage_categories', incomplete > 0),
        ('stopped', bool(stopped)),
        ('executor_error_invalidation', bool(executor_error)),
    )
    reasons = [code for code, observed in observations if observed] if not usage.complete else []
    if not usage.complete and not reasons:
        reasons = ['unattributed_incomplete']
    # A completion receipt is not a unique turn: retain the same event unit as exec accounting.
    return {'schema': 'usage-diagnostics/v1', 'scope': 'executor_result', 'mode': 'exec_jsonl',
            'complete': usage.complete, 'completion_receipt_count': len(completions),
            'incomplete_usage_receipt_count': incomplete, 'stopped': bool(stopped),
            'executor_error_observed': bool(executor_error), 'reason_codes': reasons}


def _incomplete_receipt(event):
    usage = event.get('usage')
    return not isinstance(usage, dict) or any(type(usage.get(field)) is not int
                                           for field in _TOKEN_FIELDS)
