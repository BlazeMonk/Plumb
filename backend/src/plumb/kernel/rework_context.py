"""Host-owned rework context: full archives on disk, bounded projections in prompts."""

import json
import re



MAX_REWORK_REASON_CHARS = 4096
REWORK_REASON_EXCERPT_CHARS = 240
REWORK_REASON_SAMPLES_PER_CODE = 1
MAX_REASON_CODE_COUNT = 32

MAX_COVERAGE_ROWS = 50
MAX_TEXT_CHARS = 200
MAX_OPEN_ITEMS = 20
MAX_OPEN_ITEM_CHARS = 300
MAX_ARTIFACT_ROWS = 50


def previous_delivery_for_rework(store, work):
    """Select the same unaccepted predecessor across the explicit replacement ancestry.

    Public attempt counters reset when work is replaced.  As with prior file handoffs, a legal
    successor may therefore be retrying its first public attempt while its nearest useful
    predecessor is recorded under an older work order.  ``parent_delivery`` is deliberately not
    followed: reviewers and challengers retry their own contracts rather than the source claim.
    """
    current, seen = work, set()
    while current and current.task_id == work.task_id and current.work_order_id not in seen:
        seen.add(current.work_order_id)
        for previous in reversed(store.list_deliveries_for_work_order(current.work_order_id)):
            if previous['disposition'] == 'accepted':
                continue
            if (current.work_order_id == work.work_order_id
                    and previous.get('attempt', 0) >= work.attempts):
                continue
            return previous
        if not current.replacement_of:
            return None
        stored = store.load_work_order(current.replacement_of)
        current = stored.record if stored and stored.record.task_id == work.task_id else None
    return None


def previous_rework_summary(previous):
    """Build a bounded projection for a new author turn; the source delivery stays immutable."""
    from plumb.kernel.session_prompt import compact_gate_checks
    output = previous.get('output') if isinstance(previous.get('output'), dict) else {}
    checks = previous.get('checks', [])
    return {
        'previous_delivery_id': previous.get('delivery_id'),
        'previous_session_id': previous.get('session_id'),
        'previous_attempt': previous.get('attempt', 0),
        'disposition': previous.get('disposition'),
        'reason': compact_rework_reason(previous.get('reason', '')),
        'goal_coverage': _coverage(output.get('goal_coverage')),
        'goal_coverage_projection': _coverage_projection(output.get('goal_coverage')),
        'open_items': _open_items(output.get('open_items')),
        'open_items_projection': _open_items_projection(output.get('open_items')),
        'checks': compact_gate_checks(checks),
        'check_summary': _check_summary(checks),
        'artifacts': _artifact_index(previous.get('artifacts', [])),
        'artifacts_projection': _artifacts_projection(previous.get('artifacts', [])),
        'projection_policy': 'This is a bounded rework projection; full rejected bytes remain archived.'
    }


def compact_rework_reason(reason):
    """Turn a diagnostic wall into code counts and representative excerpts.

    The original bytes remain immutable in the delivery record and rework archive.
    A prompt projection may contain counted excerpts, but never pretends to be complete.
    """
    if not reason:
        return ''
    if len(reason) <= MAX_REWORK_REASON_CHARS:
        return reason
    lines = reason.splitlines() or [reason]
    counts = {}
    for line in lines:
        code = _reason_code(line)
        counts[code] = counts.get(code, 0) + 1
    # Samples participate only for the same top issue codes that remain in the count
    # projection. Without this membership check, a reason spanning thousands of distinct
    # issue codes could expand the prompt even though issue_code_counts are capped.
    sampled_codes = set(_top_counts(counts, MAX_REASON_CODE_COUNT))
    samples = {code: [] for code in sampled_codes}
    for line in lines:
        code = _reason_code(line)
        representative = samples.get(code)
        if representative is not None and len(representative) < REWORK_REASON_SAMPLES_PER_CODE:
            representative.append(line[:REWORK_REASON_EXCERPT_CHARS])
    return {
        'projection_only': True,
        'original_reason_bytes': len(reason.encode('utf-8')),
        'original_line_count': len(lines),
        'issue_code_counts': _top_counts(counts, MAX_REASON_CODE_COUNT),
        'unlisted_issue_code_count': _unlisted_count(counts, MAX_REASON_CODE_COUNT),
        'representative_excerpts': samples,
        'full_reason_archive': 'context/rework/previous_delivery.json',
    }


def prepare_rework_context(store, work, directory):
    """Archive the predecessor once and hand the turn only a stable read index."""
    previous = previous_delivery_for_rework(store, work)
    if not previous:
        return ''
    root = directory / 'context' / 'rework'
    root.mkdir(parents=True, exist_ok=True)
    summary = previous_rework_summary(previous)
    _write_json(root / 'summary.json', summary)
    _write_json(root / 'previous_delivery.json', previous)
    _write_json(root / 'gate_checks.json', previous.get('checks', []))
    _write_json(root / 'artifacts.json', _artifact_index(previous.get('artifacts', [])))
    paths = {
        'summary_path': 'context/rework/summary.json',
        'previous_delivery_path': 'context/rework/previous_delivery.json',
        'gate_checks_path': 'context/rework/gate_checks.json',
        'artifacts_path': 'context/rework/artifacts.json',
    }
    return (
        '\nHost rework archive: ' + json.dumps(paths, ensure_ascii=False)
        + '\nA rejected predecessor is archived at context/rework/previous_delivery.json. '
          'Its bytes are immutable and large diagnostics remain in the archive; do not ask '
          'the host to dump that file. Read context/rework/summary.json first, then use '
          'plumb_session_read with the exact listed paths and small pointer ranges when a '
          'specific check, artifact, or prior conclusion is needed. The predecessor is a '
          'rejected submission and remains neither accepted evidence nor current staging. '
          'Prepare a complete new Delivery with references valid for this logical delivery.\n')


def _reason_code(line):
    match = re.search(r'([A-Za-z_][A-Za-z0-9_.-]+):', line)
    return match.group(1) if match else 'plain_text'


def _coverage(rows):
    if not isinstance(rows, list):
        return []
    fields = ('criterion_id', 'verdict', 'evidence_ref', 'reason')
    bounded = [{**{key: row.get(key) for key in fields[:3]},
                'reason': _bounded_value(row.get('reason'), MAX_TEXT_CHARS)}
               for row in rows if isinstance(row, dict)]
    return bounded[:MAX_COVERAGE_ROWS]


def _coverage_projection(rows):
    count = len(rows) if isinstance(rows, list) else 0
    included = min(count, MAX_COVERAGE_ROWS)
    return {'all_row_count': count, 'included_count': included,
            'omitted_row_count': count - included,
            'archive_policy': 'Read unshown rows by stable IDs from the archive when required.'}


def _open_items(rows):
    if not isinstance(rows, list):
        return []
    bounded = [_bounded_value(row, MAX_OPEN_ITEM_CHARS) for row in rows]
    return bounded[:MAX_OPEN_ITEMS]


def _open_items_projection(rows):
    count = len(rows) if isinstance(rows, list) else 0
    included = min(count, MAX_OPEN_ITEMS)
    return {'all_item_count': count, 'included_count': included,
            'omitted_item_count': count - included}


def _artifacts_projection(artifacts):
    count = len(artifacts) if isinstance(artifacts, list) else 0
    included = min(count, MAX_ARTIFACT_ROWS)
    return {'all_artifact_count': count, 'included_count': included,
            'omitted_artifact_count': count - included}


def _check_summary(checks):
    static_rows = [row for row in checks if row.get('gate_id') == 'static-audit']
    return {'all_check_count': len(checks), 'static_check_count': len(static_rows),
            'prompt_compaction': True,
            'storage_policy': 'The complete rejected check list is archived; this prompt '
                              'contains a bounded projection only.'}


def _artifact_index(artifacts):
    fields = ('artifact_ref', 'relative_path', 'media_type', 'bytes', 'sha256')
    return [{key: artifact.get(key) for key in fields if key in artifact}
            for artifact in artifacts if isinstance(artifact, dict)][:MAX_ARTIFACT_ROWS]


def _bounded_value(value, limit):
    if isinstance(value, str):
        return value if len(value) <= limit else value[:limit] + ' [bounded projection]'
    encoded = json.dumps(value, ensure_ascii=False, allow_nan=False)
    if len(encoded) <= limit:
        return value
    return {'bounded_projection': True, 'original_json_chars': len(encoded),
            'excerpt': encoded[:limit]}


def _top_counts(values, limit):
    rows = sorted(values.items(), key=lambda row: (-row[1], row[0]))
    return dict(rows[:limit])


def _unlisted_count(values, limit):
    rows = sorted(values.items(), key=lambda row: (-row[1], row[0]))[limit:]
    return sum(value for _code, value in rows)


def _write_json(path, body):
    path.write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding='utf-8')
