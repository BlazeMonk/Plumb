"""Expert-local machine check for the shared ``vuln-static-audit/v1`` gate."""

from __future__ import annotations

EXPECTED_STATES = (
    'weak_algorithm',
    'insecure_random',
    'tls_validation',
    'signature_validation',
    'key_management',
    'oracle',
    'other',
)
STATE_RESULTS = {
    'weak_algorithm': ['candidate', 'refuted', 'unresolved'],
    'insecure_random': ['candidate', 'refuted', 'unresolved'],
    'tls_validation': ['candidate', 'refuted', 'unresolved'],
    'signature_validation': ['candidate', 'refuted', 'unresolved'],
    'key_management': ['candidate', 'refuted', 'unresolved'],
    'oracle': ['candidate', 'refuted', 'unresolved'],
    'other': ['candidate', 'not_applicable', 'refuted', 'unresolved'],
}
ALL_RESULTS = {'candidate', 'refuted', 'not_applicable', 'unresolved'}
GENERIC_NEGATIVE_REASONS = {
    '', 'n/a', 'none', 'no crypto sink', 'no crypto consumption branch',
    'no attacker-selected crypto input', 'no attacker-selected crypto',
}

def negative_reason_is_generic(value):
    reason = str(value).strip().strip('.;，,；').lower()
    segments = [segment.strip() for segment in reason.split(';') if segment.strip()]
    return bool(segments) and all(segment in GENERIC_NEGATIVE_REASONS for segment in segments)



def problem(code, location, message, pointer='class_state', repair_kind='content'):
    return {'code': code, 'artifact': location, 'pointer': pointer,
            'message': message, 'repair_kind': repair_kind}


def _source_from_locator(locator):
    value = str(locator or '').strip()
    if ' | ' not in value:
        return ''
    return value.rsplit(' | ', 1)[-1].strip()


def _unresolved_source_group_problems(rows, groups):
    """Reject one-row-per-interface pseudo groups for crypto unresolved rows.

    Crypto closure requires a real source/config consumer group. When several unresolved
    singleton groups claim the same source/implementation/config, the group must either merge
    those rows or state the method/consumer/branch exception that justifies splitting.
    """
    unresolved = [row for row in rows if row.get('result') == 'unresolved']
    if len(unresolved) < 2:
        return []
    groups_by_id = {group.get('group_id'): group for group in groups if isinstance(group, dict)}
    sources = {}
    for row in unresolved:
        source = _source_from_locator(row.get('row_locator'))
        gid = row.get('group_id')
        group = groups_by_id.get(gid)
        if not source or not group:
            continue
        members = group.get('member_coverage_ids')
        if not isinstance(members, list) or len(members) == 1:
            sources.setdefault(source, {})[gid] = group

    examples = []
    for source, rows_by_group in sorted(sources.items()):
        if len(rows_by_group) <= 1:
            continue
        if not all(group.get('exceptions') for group in rows_by_group.values()):
            examples.append((source, sorted(rows_by_group)))
    if not examples:
        return []
    return [problem(
        'expert.crypto_unresolved_source_grouping', 'coverage_reconciliation.json',
        'Unresolved crypto singleton groups share the same source/implementation/config. '
        f'Merge these rows into a real source consumer group or add group.exceptions describing the method/config/branch split. Examples: {examples[:5]!r}.',
        pointer='/groups', repair_kind='content')]


def check(snapshot):
    rows = snapshot.get('rows') or []
    points = snapshot.get('points') or {}
    groups = snapshot.get('groups') or []
    rows_by_point = {}
    for row in rows:
        for point_id in row.get('point_ids') or []:
            rows_by_point.setdefault(point_id, []).append(row)
    problems = []
    for index, row in enumerate(rows, 1):
        state = row.get('class_state')
        if state not in EXPECTED_STATES:
            problems.append(problem(
                'expert.class_state_domain', 'coverage_matrix.csv',
                f'Row {index} uses invalid {snapshot.get("expert_id", "static expert")} '
                f'class_state {state!r}; expected one of {sorted(EXPECTED_STATES)}.'))
            continue
        allowed = STATE_RESULTS.get(state, ALL_RESULTS)
        result = row.get('result')
        if result not in allowed:
            problems.append(problem(
                'expert.class_state_result', 'coverage_matrix.csv',
                f'Row {index} class_state={state!r} cannot yield result={result!r}; allowed {sorted(allowed)}.')) 
        reason = row.get('class_reason')
        if row.get('result') in {'not_applicable', 'unresolved'} and (
                not reason or reason.strip().lower() in {'unknown', 'not analyzed'}):
            problems.append(problem(
                'expert.class_reason', 'coverage_matrix.csv',
                f'Row {index} needs a concrete class-specific reason.',
                pointer='class_reason'))
        if row.get('result') == 'not_applicable' and negative_reason_is_generic(reason):
            problems.append(problem(
                'expert.generic_negative_reason', 'coverage_matrix.csv',
                f'Row {index} labels a crypto negative without a real method/config consumer; '
                'name the inspected branch or configuration and the excluded crypto category.',
                pointer='class_reason'))
    # Same-file singleton groups are an optimization opportunity, not proof of equivalent
    # consumers. The shared gate checks claimed group bindings; honest unresolved units
    # must not be rejected merely for remaining separate.
    for point_id, point in points.items():
        point_state = point.get('expert_class_state')
        if point_state not in EXPECTED_STATES:
            problems.append(problem(
                'expert.point_class_state_domain', f'points/{point_id}/point.json',
                f'Candidate {point_id!r} uses invalid class_state {point_state!r}.'))
            continue
        row_states = {row.get('class_state') for row in rows_by_point.get(point.get('point_id', point_id), [])}
        if not row_states or not row_states.issubset({point_state}):
            problems.append(problem(
                'expert.point_class_state_mismatch', f'points/{point_id}/point.json',
                f'Candidate {point_id!r} class_state {point_state!r} does not match matrix rows {sorted(row_states)!r}.',
                pointer='/expert_class_state'))
    return problems
