"""Expert-local machine check for the shared ``vuln-static-audit/v1`` gate."""

from __future__ import annotations

EXPECTED_STATES = (
    'request_smuggling',
    'desync',
    'host_header',
    'cache_poisoning',
    'uri_confusion',
    'websocket_upgrade',
    'other',
)
STATE_RESULTS = {
    'request_smuggling': ['candidate', 'refuted', 'unresolved'],
    'desync': ['candidate', 'refuted', 'unresolved'],
    'host_header': ['candidate', 'refuted', 'unresolved'],
    'cache_poisoning': ['candidate', 'refuted', 'unresolved'],
    'uri_confusion': ['candidate', 'refuted', 'unresolved'],
    'websocket_upgrade': ['candidate', 'refuted', 'unresolved'],
    'other': ['candidate', 'not_applicable', 'refuted', 'unresolved'],
}
ALL_RESULTS = {'candidate', 'refuted', 'not_applicable', 'unresolved'}


def problem(code, location, message, pointer='class_state', repair_kind='content'):
    return {'code': code, 'artifact': location, 'pointer': pointer,
            'message': message, 'repair_kind': repair_kind}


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
    group_ids = set()
    for group in groups:
        if not isinstance(group, dict):
            continue
        group_id = group.get('group_id')
        if not isinstance(group_id, str) or not group_id:
            continue
        group_ids.add(group_id)
        members = group.get('member_coverage_ids') or []
        expected = sorted(row.get('coverage_id') for row in rows
                          if row.get('group_id') == group_id)
        if isinstance(members, (list, tuple)):
            members = list(members)
        else:
            members = []
        if members != expected:
            problems.append(problem(
                'expert.group_member_alignment', 'coverage_reconciliation.json',
                f'Group members {members!r} do not exactly match matrix rows {expected!r}.',
                pointer='member_coverage_ids'))
        bindings = group.get('member_bindings')
        if isinstance(bindings, dict):
            binding_ids = sorted(bindings)
        elif isinstance(bindings, (list, tuple)):
            binding_ids = sorted(item.get('coverage_id') for item in bindings
                                 if isinstance(item, dict)
                                 and isinstance(item.get('coverage_id'), str))
        else:
            binding_ids = []
        if binding_ids != expected:
            problems.append(problem(
                'expert.group_binding_alignment', 'coverage_reconciliation.json',
                f'Group bindings {binding_ids!r} must be keyed by the matrix rows {expected!r}.',
                pointer='member_bindings'))
        expected_traces = sorted({row.get('trace_ref') for row in rows
                                 if row.get('group_id') == group_id
                                 and isinstance(row.get('trace_ref'), str)})
        group_trace = group.get('trace_ref')
        if not expected_traces or not isinstance(group_trace, str) or group_trace not in expected_traces:
            problems.append(problem(
                'expert.group_trace_alignment', 'coverage_reconciliation.json',
                f'Group trace {group_trace!r} must match grouped matrix traces {expected_traces!r}.',
                pointer='trace_ref'))
    for row in rows:
        group_id = row.get('group_id')
        if group_id and group_id not in group_ids:
            problems.append(problem(
                'expert.group_id_alignment', 'coverage_matrix.csv',
                f'Matrix group_id {group_id!r} has no matching reconciliation group.',
                pointer='group_id'))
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
