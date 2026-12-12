"""Classify provider faults without confusing failed research with unavailable service."""

from datetime import datetime
import json
import re

ERROR_KIND_RATE_LIMIT = 'provider_rate_limit'
ERROR_KIND_QUOTA_EXHAUSTED = 'provider_quota_exhausted'
QUOTA_MIN_PROBE_WINDOW_S = 1800.0

TRANSIENT_PROVIDER_TRANSPORT_STATUSES = frozenset({408, 500, 502, 503, 504})

_QUOTA_EXHAUSTED_MARKERS = (
    '已超过模型使用上限',
    'quota exceeded',
    'quota_exceeded',
    'exceeded your current quota',
    'insufficient_quota',
    'billing hard limit',
    'billing_not_active',
    'billing limit',
    'credit balance',
    'insufficient credit',
    'out of credits',
    '可等待20',
    'daily limit',
    'monthly limit',
)

_NON_PROVIDER_ERROR_KINDS = frozenset({
    'repeated_invalid_tool_arguments',
    'tool_budget_exceeded',
    'lab_op_budget_exceeded',
    'lab_cleanup_dependency',
    'repository_busy',
    'protocol_timeout',
    'command_timeout',
})

_RESET_CONTEXT_DATE_RE = re.compile(
    r'(?:可等待|reset[s]?\s*(?:at|on)?\s*|until\s*|after\s*)'
    r'(\d{4})[-/](\d{1,2})[-/](\d{1,2})'
    r'(?:[T\s]+(\d{1,2}):(\d{2})(?::(\d{2}))?)?',
    re.IGNORECASE,
)
_RESET_SUFFIX_DATE_RE = re.compile(
    r'(\d{4})[-/](\d{1,2})[-/](\d{1,2})'
    r'(?:[T\s]+(\d{1,2}):(\d{2})(?::(\d{2}))?)?'
    r'\s*重置',
    re.IGNORECASE,
)


def _flatten_error_text(value) -> str:
    if value is None:
        return ''
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        parts = []
        for key in ('reason', 'message', 'stderr', 'error', 'provider_error', 'prior_error', 'detail'):
            if key in value and value[key] is not None:
                parts.append(_flatten_error_text(value[key]))
        if not parts:
            try:
                return json.dumps(value, ensure_ascii=False)
            except (TypeError, ValueError):
                return str(value)
        return '\n'.join(part for part in parts if part)
    return str(value)


def is_quota_exhausted(message: str, diagnostics=None) -> bool:
    """Detect hard daily/account quota exhaustion distinct from transient RPM/TPM 429."""
    if isinstance(diagnostics, dict):
        error_kind = diagnostics.get('error_kind')
        if error_kind == ERROR_KIND_QUOTA_EXHAUSTED:
            return True
        if error_kind in _NON_PROVIDER_ERROR_KINDS:
            provider_error = diagnostics.get('provider_error')
            if not provider_error:
                return False
            if isinstance(provider_error, dict) and provider_error.get('error_kind') == ERROR_KIND_QUOTA_EXHAUSTED:
                return True
            provider_text = _flatten_error_text(provider_error).lower()
            return bool(provider_text) and any(marker in provider_text for marker in _QUOTA_EXHAUSTED_MARKERS)
    combined_parts = []
    if message:
        combined_parts.append(str(message))
    if diagnostics is not None:
        combined_parts.append(_flatten_error_text(diagnostics))
    combined = '\n'.join(part for part in combined_parts if part).lower()
    if not combined:
        return False
    return any(marker in combined for marker in _QUOTA_EXHAUSTED_MARKERS)


def quota_exhausted_failure(failure) -> bool:
    """Whether a persisted failure/diagnostic dict indicates hard provider quota exhaustion."""
    if not isinstance(failure, dict):
        return False
    if failure.get('error_kind') == ERROR_KIND_QUOTA_EXHAUSTED:
        return True
    reason = failure.get('reason', failure.get('message', ''))
    return is_quota_exhausted(reason if isinstance(reason, str) else str(reason or ''), failure)


def parse_quota_reset_timestamp(message: str, now: float) -> float | None:
    """Parse an explicit quota reset date (e.g. ``可等待2026-12-09重置``) into an epoch timestamp.

    Date-only resets default to local midnight + 5 minutes (00:05:00). If the parsed timestamp
    is already in the past relative to ``now``, clamp to ``now + 1800s`` minimum probe window.
    Returns ``None`` when no explicit reset timestamp can be parsed.
    """
    text = str(message or '')
    if not text:
        return None
    match = _RESET_CONTEXT_DATE_RE.search(text) or _RESET_SUFFIX_DATE_RE.search(text)
    if match is None:
        return None
    try:
        year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
        if match.group(4) is not None:
            hour = int(match.group(4))
            minute = int(match.group(5))
            second = int(match.group(6) or 0)
        else:
            hour, minute, second = 0, 5, 0
        ts = datetime(year, month, day, hour, minute, second).timestamp()
    except (TypeError, ValueError, OverflowError, OSError):
        return None
    now_f = float(now)
    if ts <= now_f:
        return now_f + QUOTA_MIN_PROBE_WINDOW_S
    return ts


def rate_limit_error(error):
    return (
        isinstance(error, dict)
        and error.get('codexErrorInfo') == 'rateLimitExceeded'
        and not is_quota_exhausted('', error)
    )


def provider_transport_status(error):
    """Decode a provider-owned transport HTTP status, or ``None`` for other faults."""
    if not isinstance(error, dict):
        return None
    details = error.get('codexErrorInfo')
    if not isinstance(details, dict):
        return None
    connection = details.get('httpConnectionFailed')
    if not isinstance(connection, dict):
        return None
    status = connection.get('httpStatusCode')
    return status if isinstance(status, int) else None


def provider_transport_failure(failure):
    """Whether an execution failure belongs to the model provider's transport plane.

    Target-product HTTP failures are not accepted here: ``provider_error`` originates from the
    model executor receipt, not from an expert's product investigation.
    """
    # Do not trust a caller-supplied error_kind. Automatic reviewer recovery is admitted
    # only when the model-executor receipt carries a structured provider transport status;
    # an unrelated target-product HTTP 502 or a DNS string cannot claim that transport class.
    return provider_transport_status(failure.get('provider_error')) in TRANSIENT_PROVIDER_TRANSPORT_STATUSES


def rate_limit_failure(failure):
    if not isinstance(failure, dict) or quota_exhausted_failure(failure):
        return False
    if failure.get('error_kind') == ERROR_KIND_RATE_LIMIT or rate_limit_error(failure.get('provider_error')):
        return True
    # Older app-server receipts flattened the structured provider error into this message.
    reason = failure.get('reason', failure.get('message', ''))
    if not isinstance(reason, str):
        reason = str(reason or '')
    return ("'codexErrorInfo': 'rateLimitExceeded'" in reason
            or '"codexErrorInfo": "rateLimitExceeded"' in reason or '[RPM LIMIT]' in reason)
