"""Read executor reasons only for the caller's settled, incomplete usage records."""

from collections import OrderedDict
import json
import threading


_REASON_CODES = frozenset({
    'missing_total', 'missing_baseline', 'baseline_unknown', 'child_usage_uncovered',
    'stopped', 'counter_below_baseline', 'observed_counter_decrease', 'missing_turn_usage',
    'forced_shutdown_invalidation', 'unattributed_incomplete',
    'no_completed_turn_usage', 'incomplete_turn_usage_categories', 'executor_error_invalidation',
})
_CACHE_LOCK = threading.Lock()
_DIAGNOSTIC_CACHE: OrderedDict[tuple[str, str, str, str], dict | None] = OrderedDict()
_MAX_DIAGNOSTIC_CACHE = 8192


def _cache_get(key):
    with _CACHE_LOCK:
        if key in _DIAGNOSTIC_CACHE:
            _DIAGNOSTIC_CACHE.move_to_end(key)
            return True, _DIAGNOSTIC_CACHE[key]
    return False, None


def _cache_put(key, value):
    with _CACHE_LOCK:
        _DIAGNOSTIC_CACHE[key] = value
        _DIAGNOSTIC_CACHE.move_to_end(key)
        while len(_DIAGNOSTIC_CACHE) > _MAX_DIAGNOSTIC_CACHE:
            _DIAGNOSTIC_CACHE.popitem(last=False)


def diagnostic_summary(store, evidence, task_id, usage_by_session, *, sessions=None):
    """Summarize persisted observations without changing final metering or opening live runs."""
    return summarize_diagnostics(
        usage_by_session,
        lambda identifier: _read_diagnostic(
            store, evidence, task_id, identifier,
            session=sessions.get(identifier) if sessions is not None else None,
        ),
    )


def summarize_diagnostics(usage_by_id, read_diagnostic):
    """Share reason counting while each ledger reader verifies its own receipt ownership."""
    summary = {'incomplete_sessions': 0, 'diagnostic_sessions': 0,
               'unknown_reason_sessions': 0, 'reason_counts': {},
               'executor_settlement_mismatch_sessions': 0}
    for identifier, usage in usage_by_id.items():
        if usage.complete:
            continue
        summary['incomplete_sessions'] += 1
        diagnostic = _validated_diagnostic(read_diagnostic(identifier))
        if diagnostic is None:
            summary['unknown_reason_sessions'] += 1
            continue
        summary['diagnostic_sessions'] += 1
        if diagnostic['complete']:
            # Settlement can invalidate usage after the executor returns. Its reasons
            # cannot explain a later host decision, whose cause is not recorded here.
            summary['executor_settlement_mismatch_sessions'] += 1
            summary['unknown_reason_sessions'] += 1
            continue
        codes = set(diagnostic['reason_codes'])
        for code in sorted(codes & _REASON_CODES):
            summary['reason_counts'][code] = summary['reason_counts'].get(code, 0) + 1
        if not codes or codes - _REASON_CODES or 'unattributed_incomplete' in codes:
            summary['unknown_reason_sessions'] += 1
    return summary


def _session_fields(session):
    if isinstance(session, dict):
        return session.get('task_id'), session.get('session_id'), session.get('status')
    return session.task_id, session.session_id, session.status


def _read_diagnostic(store, evidence, task_id, session_id, *, session=None):
    if evidence is None:
        return None
    evidence_root = getattr(evidence, 'root', None)
    repo_path = getattr(getattr(store, '_repo', None), 'path', None)
    cache_key = (str(evidence_root), str(repo_path), task_id, session_id) if evidence_root is not None else None
    if cache_key is not None:
        hit, cached = _cache_get(cache_key)
        if hit:
            return cached
    if session is not None:
        s_task_id, s_session_id, s_status = _session_fields(session)
    else:
        stored = store.load_session(session_id)
        if stored is None:
            return None
        s_task_id, s_session_id, s_status = _session_fields(stored.record)
    if (s_task_id, s_session_id) != (task_id, session_id):
        return None
    settled = s_status != 'running'
    try:
        receipt = json.loads(evidence.read_bytes(task_id, f'{session_id}-process-result'))
    except (FileNotFoundError, json.JSONDecodeError, UnicodeDecodeError):
        if cache_key is not None and settled:
            _cache_put(cache_key, None)
        return None
    if not isinstance(receipt, dict):
        if cache_key is not None and settled:
            _cache_put(cache_key, None)
        return None
    if (receipt.get('task_id'), receipt.get('session_id'), receipt.get('phase')) != (
            task_id, session_id, 'result'):
        if cache_key is not None and settled:
            _cache_put(cache_key, None)
        return None
    diagnostic = receipt.get('usage_diagnostics')
    # Once process-result.blob is written (append-only) or the session is settled, this
    # diagnostic payload is immutable.
    if cache_key is not None:
        _cache_put(cache_key, diagnostic)
    return diagnostic


def _validated_diagnostic(body):
    if not isinstance(body, dict):
        return None
    if body.get('schema') != 'usage-diagnostics/v1' or body.get('scope') != 'executor_result':
        return None
    if type(body.get('complete')) is not bool:
        return None
    codes = body.get('reason_codes')
    if not isinstance(codes, list) or any(not isinstance(code, str) for code in codes):
        return None
    # Unused metadata and raw receipt fields never enter this display projection.
    return {'complete': body['complete'], 'reason_codes': codes}
