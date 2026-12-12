"""Expert-local machine check for the shared ``vuln-static-audit/v1`` gate."""

from __future__ import annotations

import re

EXPECTED_STATES = (
    'same_role_cross_object',
    'platform_shared_resource',
    'no_object_boundary',
    'derived_owner',
    'other',
)
STATE_RESULTS = {
    'same_role_cross_object': ['candidate', 'refuted', 'unresolved'],
    'platform_shared_resource': ['not_applicable', 'refuted', 'unresolved'],
    'no_object_boundary': ['not_applicable', 'refuted'],
    'derived_owner': ['candidate', 'refuted', 'unresolved'],
    'other': ['candidate', 'not_applicable', 'refuted', 'unresolved'],
}
ALL_RESULTS = {'candidate', 'refuted', 'not_applicable', 'unresolved'}
GENERIC_UNRESOLVED_REASONS = {
    '', 'unknown', 'not analyzed', 'not analyzed yet', 'not_traced',
    'unresolved', 'implementation ownership check and rejection state not traced',
}

def reason_is_generic(value):
    reason = str(value).strip().strip('.;，,；').lower()
    return (reason in GENERIC_UNRESOLVED_REASONS
            or 'implementation ownership check and rejection state not traced' in reason)



def problem(code, location, message, pointer='class_state', repair_kind='content'):
    return {'code': code, 'artifact': location, 'pointer': pointer,
            'message': message, 'repair_kind': repair_kind}


def _sink_values(sink):
    if isinstance(sink, dict):
        values = [sink.get('location'), *[
            item.get('location') if isinstance(item, dict) else item
            for item in (sink.get('locations') or [])
        ]]
    elif isinstance(sink, list):
        values = [item.get('location') if isinstance(item, dict) else item
                  for item in sink]
    else:
        values = [sink]
    expanded = []
    for value in values:
        if isinstance(value, str):
            expanded.extend(part.strip() for part in re.split(r'[;\n]', value)
                            if part.strip())
        else:
            expanded.append(value)
    return expanded


def _location_anchor(value):
    text = str(value or '').strip()
    if not text:
        return None
    match = re.search(
        r'(?P<name>[^/\:;]+):(?P<line>\d+)(?:-(?P<end>\d+))?\s*$',
        text)
    if not match:
        return None
    line = int(match.group('line'))
    end = int(match.group('end') or line)
    return match.group('name').strip().lower(), line, end


def _anchored_hop_index(trace, point):
    sink_values = [value for value in _sink_values(point.get('sink'))
                   if isinstance(value, str) and value.strip()]
    anchors = {anchor for anchor in map(_location_anchor, sink_values) if anchor}
    exact_sinks = {str(value).strip().lower() for value in sink_values}
    hops = trace.get('hops')
    if not isinstance(hops, list):
        return None
    # A composed sink may first show the property/input consumed before the sink
    # operation itself, or list several sink locations in point.json.
    for index, hop in enumerate(hops[:max(2, len(sink_values))]):
        if not isinstance(hop, dict):
            continue
        location = hop.get('location')
        hop_anchor = _location_anchor(location)
        if hop_anchor and any(
                hop_anchor[0] == anchor[0]
                and hop_anchor[1] >= anchor[1]
                and hop_anchor[2] <= anchor[2]
                for anchor in anchors):
            return index
        if str(location or '').strip().lower() in exact_sinks:
            return index
    return None


def _object_boundary_trace_problems(row, points, traces):
    if row.get('class_state') not in {'same_role_cross_object', 'derived_owner'}:
        return []
    if row.get('result') not in {'candidate', 'refuted'}:
        return []
    point_ids = row.get('point_ids') or []
    if row.get('result') == 'refuted' and not point_ids:
        return [problem(
            'expert.authz_refuted_point_missing', 'coverage_matrix.csv',
            f"Row {row.get('coverage_id', 'unknown')} declares result=refuted for an object boundary "
            'but has no point_id with a sink-anchored point contract.',
            pointer='/point_ids')]
    problems = []
    trace = traces.get(row.get('trace_ref'))
    for point_id in point_ids:
        point = points.get(point_id)
        if not point:
            if row.get('result') == 'refuted':
                problems.append(problem(
                    'expert.authz_refuted_point_missing', f'points/{point_id}/point.json',
                    f'Refuted object-boundary point {point_id!r} is missing or not parseable.',
                    pointer='/sink'))
            continue
        sink_values = _sink_values(point.get('sink'))
        if not [value for value in sink_values if isinstance(value, str) and value.strip()]:
            problems.append(problem(
                'expert.authz_sink_location_missing', f'points/{point_id}/point.json',
                f'Point {point_id!r} does not declare a concrete sink.location.',
                pointer='/sink'))
            continue
        if not isinstance(trace, dict) or trace.get('kind') != 'reverse_trace':
            problems.append(problem(
                'expert.authz_trace_kind', f'points/{point_id}/point.json',
                f'Point {point_id!r} requires a reverse_trace, not a generic applicability trace.',
                pointer='/trace_ref'))
            continue
        if row.get('result') == 'refuted' and trace.get('stop_state') != 'blocked':
            problems.append(problem(
                'expert.authz_refuted_stop_state', f'points/{point_id}/point.json',
                f'Point {point_id!r} is refuted by an ownership control and needs stop_state=blocked.',
                pointer='/trace_ref'))
        elif row.get('result') == 'candidate' and trace.get('stop_state') != 'entry':
            problems.append(problem(
                'expert.authz_candidate_stop_state', f'points/{point_id}/point.json',
                f'Point {point_id!r} needs stop_state=entry.',
                pointer='/trace_ref'))
        hops = trace.get('hops')
        if not isinstance(hops, list) or not hops:
            continue
        if _anchored_hop_index(trace, point) is None:
            problems.append(problem(
                'expert.authz_trace_sink_anchor', f'points/{point_id}/point.json',
                f'Point {point_id!r} reverse_trace does not start at its declared sink. '
                'Add the sink consumption hop, then the ownership identity/rejection path; '
                'a generic filter, annotation, or identity gate alone is not a refutation trace.',
                pointer='/trace_ref'))
        if row.get('result') == 'refuted' and len(hops) < 2:
            problems.append(problem(
                'expert.authz_refuted_trace_depth', f'points/{point_id}/point.json',
                f'Point {point_id!r} needs at least a sink hop and the concrete ownership/rejection hop.',
                pointer='/trace_ref'))
    return problems


def check(snapshot):
    rows = snapshot.get('rows') or []
    points = snapshot.get('points') or {}
    traces = {trace.get('trace_id'): trace for trace in snapshot.get('traces') or []
              if isinstance(trace, dict)}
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
        if row.get('result') == 'unresolved':
            unresolved_reason = row.get('unresolved_reason')
            # Unstarted work needs an actionable backlog, not invented evidence of reading.
            if row.get('analysis_state') == 'static_unknown' and reason_is_generic(unresolved_reason):
                problems.append(problem(
                    'expert.generic_unresolved_reason', 'coverage_matrix.csv',
                    f'Row {index} reuses a generic horizontal-authorization blocker; '
                    'state the already-read location, concrete missing implementation/config, '
                    'and exact stopping point.', pointer='unresolved_reason'))
            if not str(row.get('next_step') or '').strip():
                problems.append(problem(
                    'expert.unresolved_next_step', 'coverage_matrix.csv',
                    f'Row {index} must carry an executable next step for a rework owner.',
                    pointer='next_step'))
        if row.get('analysis_state') == 'analyzed':
            problems.extend(_object_boundary_trace_problems(row, points, traces))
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
        if point_state in {'same_role_cross_object', 'derived_owner'} \
                and point.get('auth_precondition') == 'anonymous':
            problems.append(problem(
                'expert.horizontal_candidate_requires_authenticated_role',
                f'points/{point_id}/point.json',
                f'Candidate {point_id!r} uses a same-role/derived-owner boundary and cannot '
                'declare auth_precondition=anonymous.', pointer='/auth_precondition'))
    return problems
