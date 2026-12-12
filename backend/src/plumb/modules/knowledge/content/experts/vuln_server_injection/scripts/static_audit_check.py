"""Expert-local machine check for the shared ``vuln-static-audit/v1`` gate."""

from __future__ import annotations

EXPECTED_STATES = (
    'ldap',
    'xpath',
    'template_el',
    'jndi',
    'crlf',
    'mail_header',
    'log_injection',
    'config_injection',
    'other',
)
STATE_RESULTS = {
    'ldap': ['candidate', 'refuted', 'unresolved'],
    'xpath': ['candidate', 'refuted', 'unresolved'],
    'template_el': ['candidate', 'refuted', 'unresolved'],
    'jndi': ['candidate', 'refuted', 'unresolved'],
    'crlf': ['candidate', 'refuted', 'unresolved'],
    'mail_header': ['candidate', 'refuted', 'unresolved'],
    'log_injection': ['candidate', 'refuted', 'unresolved'],
    'config_injection': ['candidate', 'refuted', 'unresolved'],
    'other': ['candidate', 'not_applicable', 'refuted', 'unresolved'],
}
ALL_RESULTS = {'candidate', 'refuted', 'not_applicable', 'unresolved'}


def problem(code, location, message, pointer='class_state', repair_kind='content'):
    return {'code': code, 'artifact': location, 'pointer': pointer,
            'message': message, 'repair_kind': repair_kind}


def check(snapshot):
    rows = snapshot.get('rows') or []
    points = snapshot.get('points') or {}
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
