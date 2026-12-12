"""Expert-local machine check for the shared ``vuln-static-audit/v1`` gate."""

from __future__ import annotations

EXPECTED_STATES = (
    'routing_mismatch',
    'path_normalization',
    'method_dispatch',
    'middleware_scope',
    'catch_all',
    'other',
)
STATE_RESULTS = {
    'routing_mismatch': ['candidate', 'refuted', 'unresolved'],
    'path_normalization': ['candidate', 'refuted', 'unresolved'],
    'method_dispatch': ['candidate', 'refuted', 'unresolved'],
    'middleware_scope': ['candidate', 'refuted', 'unresolved'],
    'catch_all': ['candidate', 'refuted', 'unresolved'],
    'other': ['candidate', 'not_applicable', 'refuted', 'unresolved'],
}
ALL_RESULTS = {'candidate', 'refuted', 'not_applicable', 'unresolved'}
METHOD_CATALOG_STATUSES = {'complete', 'partial', 'blocked'}
METHOD_COUNT_FIELDS = (
    'method_family_count',
    'candidate_method_count',
    'refuted_method_count',
    'not_applicable_method_count',
    'unresolved_method_count',
    'representative_witness_count',
)
METHOD_POINT_REQUIRED_FIELDS = (
    'method_id',
    'method_family',
    'access_plane_semantics',
    'dispatch_plane_semantics',
    'request_transformation',
    'crossed_scope',
    'scope_crossing',
    'derivation_rule',
    'representative_witness',
    'negative_control',)
METHOD_POINT_EVIDENCE_FIELDS = (
    'access_plane_evidence_refs',
    'dispatch_plane_evidence_refs',
    'transformation_evidence_refs',
    'representative_witness_refs',
)
METHOD_SCOPE_CROSSING_FIELDS = (
    'access_plane_scope',
    'protected_dispatch_scope',
    'candidate_request_shape',
    'candidate_access_result_without_credentials',
    'direct_control_request_shape',
    'direct_control_access_result_without_credentials',
    'dispatch_target',
    'scope_delta',
)
EVIDENCE_SOURCE_STATUSES = {'complete', 'partial', 'blocked'}
EVIDENCE_SOURCE_TYPES = {
    'restored_or_extracted_material', 'configuration', 'runtime_read_only_observation',
    'profile', 'inventory',
}


def problem(code, location, message, pointer='class_state', repair_kind='content'):
    return {'code': code, 'artifact': location, 'pointer': pointer,
            'message': message, 'repair_kind': repair_kind}


def _nonempty(value):
    if isinstance(value, str):
        return bool(value.strip())
    return bool(value)


def _string_list(value):
    return isinstance(value, list) and all(isinstance(item, str) and item.strip() for item in value)


def _baseline_identity(value):
    if not isinstance(value, dict):
        return None
    key, identifier = value.get('key'), value.get('identifier')
    if not isinstance(key, str) or not key.strip() or not isinstance(identifier, str) or not identifier.strip():
        return None
    return (key, identifier)


def _documented_baselines(value):
    if isinstance(value, list):
        return value
    if not isinstance(value, dict):
        return []
    if {'key', 'identifier'} <= value.keys():
        return [value]
    return [item for name, item in value.items()
            if name != 'unmapped_reason' and _baseline_identity(item) is not None] + [
        item for name, item in value.items()
        if name != 'unmapped_reason' and isinstance(item, dict)
        and _baseline_identity(item) is None]


def _baseline_problems(point_id, point, rows, rows_by_point):
    problems = []
    matching = [row for row in rows_by_point.get(point_id, [])
                if row.get('result') == 'candidate']
    row_identities = {
        (row.get('baseline_key'), row.get('baseline_identifier'))
        for row in matching
    }
    if point.get('trace_ref') not in {row.get('trace_ref') for row in matching}:
        problems.append(problem(
            'expert.route_candidate_trace_binding', f'points/{point_id}/point.json',
            'Candidate route point trace_ref must exactly match its candidate matrix row.',
            pointer='/trace_ref', repair_kind='format'))
    baselines = _documented_baselines(point.get('baselines'))
    if not baselines:
        problems.append(problem(
            'expert.route_candidate_baseline_type', f'points/{point_id}/point.json',
            'Candidate route point baselines must be a nonempty array or named-object map of '
            '{key, identifier} refs.',
            pointer='/baselines', repair_kind='format'))
    else:
        declared = {_baseline_identity(value) for value in baselines}
        if any(value in {None} for value in declared):
            problems.append(problem(
                'expert.route_candidate_baseline_field', f'points/{point_id}/point.json',
                'Candidate baselines must use machine fields key and identifier; baseline_key or another alias cannot substitute.',
                pointer='/baselines', repair_kind='format'))
        clean_declared = {value for value in declared if value is not None}
        if clean_declared != row_identities:
            problems.append(problem(
                'expert.route_candidate_baseline_mismatch', f'points/{point_id}/point.json',
                f'Candidate baselines {sorted(map(str, clean_declared))!r} must match matrix identities {sorted(map(str, row_identities))!r}.',
                pointer='/baselines', repair_kind='content'))
    return problems


def _scope_crossing_problems(point_id, method):
    """Require a same-request access/dispatch scope delta, not a route toy.

    Two spellings of one protected route can normalize to the same servlet while
    remaining inside the same protected scope.  That is normalization evidence, not a
    route-bypass candidate.  A candidate needs one raw request admitted by the access
    plane whose post-transform dispatch target leaves that admitted scope.
    """
    artifact = f'points/{point_id}/point.json'
    crossing = method.get('scope_crossing')
    if not isinstance(crossing, dict):
        return [problem(
            'expert.route_candidate_scope_crossing', artifact,
            'route_bypass_method.scope_crossing must be an object proving the same request crosses from an access-admitted scope to a protected dispatch target.',
            pointer='/route_bypass_method/scope_crossing')]

    problems = []
    for field in METHOD_SCOPE_CROSSING_FIELDS:
        if not _nonempty(crossing.get(field)):
            problems.append(problem(
                'expert.route_candidate_scope_crossing_field', artifact,
                f'route_bypass_method.scope_crossing.{field} must be nonempty and concrete.',
                pointer=f'/route_bypass_method/scope_crossing/{field}'))

    access_scope = crossing.get('access_plane_scope')
    dispatch_scope = crossing.get('protected_dispatch_scope')
    if (isinstance(access_scope, str) and isinstance(dispatch_scope, str)
            and access_scope.strip() == dispatch_scope.strip()):
        problems.append(problem(
            'expert.route_candidate_same_scope_witness', artifact,
            'The admitted access scope and protected dispatch scope are identical; this is normalization evidence, not a crossed-scope bypass candidate.',
            pointer='/route_bypass_method/scope_crossing/access_plane_scope'))

    candidate_request = crossing.get('candidate_request_shape')
    direct_request = crossing.get('direct_control_request_shape')
    if (isinstance(candidate_request, str) and isinstance(direct_request, str)
            and candidate_request.strip() == direct_request.strip()):
        problems.append(problem(
            'expert.route_candidate_missing_direct_control', artifact,
            'The candidate request needs a distinct direct control request on the protected route without credentials.',
            pointer='/route_bypass_method/scope_crossing/candidate_request_shape'))

    candidate_access = crossing.get('candidate_access_result_without_credentials')
    direct_access = crossing.get('direct_control_access_result_without_credentials')
    if (isinstance(candidate_access, str) and isinstance(direct_access, str)
            and candidate_access.strip() == direct_access.strip()):
        problems.append(problem(
            'expert.route_candidate_identical_access_result', artifact,
            'Candidate and direct unauthenticated requests must show different access-plane outcomes; identical outcomes do not prove a gate bypass.',
            pointer='/route_bypass_method/scope_crossing/candidate_access_result_without_credentials'))
    return problems


def _group_problems(rows, groups):
    """Give route-specific feedback before the shared cross-artifact gate.

    Shared validation already rejects broken members; this local rule names the route-method
    mistake that occurs when a broad ``routes`` group hides per-family trace differences.
    A group is valid only when its exact members, bindings, and trace are machine-aligned.
    """

    problems = []
    group_by_id = {}
    for index, group in enumerate(groups or [], 1):
        if not isinstance(group, dict):
            continue
        group_id = group.get('group_id')
        if isinstance(group_id, str) and group_id:
            group_by_id[group_id] = group
        if group_id == 'routes':
            problems.append(problem(
                'expert.route_method.generic_group', 'coverage_reconciliation.json',
                'group_id "routes" is too generic; bind route method groups to exact coverage rows and traces.',
                pointer=f'/groups/{index}/group_id'))
    for index, row in enumerate(rows, 2):
        group_id = row.get('group_id')
        if not group_id:
            continue
        group = group_by_id.get(group_id)
        if not isinstance(group, dict):
            problems.append(problem(
                'expert.route_method.group_missing', 'coverage_matrix.csv',
                f'Row {index} group_id {group_id!r} has no exact group object.',
                pointer=f'line:{index}/group_id'))
            continue
        members = group.get('member_coverage_ids')
        if row.get('coverage_id') not in (members if isinstance(members, list) else []):
            problems.append(problem(
                'expert.route_method.group_member', 'coverage_matrix.csv',
                f'Row {index} is not present in its reconciliation group member_coverage_ids.',
                pointer=f'line:{index}/group_id'))
        if row.get('trace_ref') != group.get('trace_ref'):
            problems.append(problem(
                'expert.route_method.group_trace', 'coverage_matrix.csv',
                f'Row {index} trace_ref must equal its group trace_ref because grouped rows share a trace.',
                pointer=f'line:{index}/trace_ref'))
        bindings = group.get('member_bindings')
        binding_ids = tuple(bindings) if isinstance(bindings, dict) else ()
        if sorted(binding_ids) != sorted(set(members if isinstance(members, list) else [])):
            problems.append(problem(
                'expert.route_method.group_binding', 'coverage_reconciliation.json',
                f'Group {group_id!r} member_bindings keys must equal member_coverage_ids exactly.',
                pointer=f'/groups/{index}/member_bindings'))
    return problems


def check(snapshot):
    rows = snapshot.get('rows') or []
    points = snapshot.get('points') or {}
    problems = _group_problems(rows, snapshot.get('groups'))
    rows_by_point = {}
    for row in rows:
        for point_id in row.get('point_ids') or []:
            rows_by_point.setdefault(point_id, []).append(row)
    for index, row in enumerate(rows, 2):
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
        problems.extend(_baseline_problems(point.get('point_id', point_id), point, rows, rows_by_point))

    problems.extend(_method_catalog_problems(snapshot))
    candidate_point_ids = {
        point_id
        for row in rows
        if row.get('result') == 'candidate'
        for point_id in row.get('point_ids') or []
    }
    candidate_method_ids = set()
    report = snapshot.get('report') or {}
    catalog = report.get('route_bypass_method_catalog') if isinstance(report, dict) else None
    if isinstance(catalog, dict):
        candidate_method_ids = {
            value for value in catalog.get('candidate_method_ids') or []
            if isinstance(value, str)
        }
    for point_id in sorted(candidate_point_ids):
        point = points.get(point_id)
        if not isinstance(point, dict):
            problems.append(problem(
                'expert.route_candidate_point_missing', 'coverage_matrix.csv',
                f'Candidate row references point {point_id!r}, but no candidate package was delivered.',
                pointer='#point_ids', repair_kind='format'))
            continue
        if point_id not in candidate_method_ids:
            problems.append(problem(
                'expert.route_candidate_catalog_id', 'analysis_report.md',
                f'Candidate point {point_id!r} is not listed in route_bypass_method_catalog.candidate_method_ids.',
                pointer='/route_bypass_method_catalog/candidate_method_ids', repair_kind='format'))
        method = point.get('route_bypass_method')
        if not isinstance(method, dict):
            problems.append(problem(
                'expert.route_candidate_method_missing', f'points/{point_id}/point.json',
                'Each route candidate represents one reusable bypass method and needs route_bypass_method.',
                pointer='/route_bypass_method'))
            continue
        for field in METHOD_POINT_REQUIRED_FIELDS:
            if not _nonempty(method.get(field)):
                problems.append(problem(
                    'expert.route_candidate_method_field', f'points/{point_id}/point.json',
                    f'route_bypass_method.{field} must be nonempty and specific; no concrete API id is required.',
                    pointer=f'/route_bypass_method/{field}'))
        downstream_controls = method.get('downstream_controls')
        if not isinstance(downstream_controls, list):
            problems.append(problem(
                'expert.route_candidate_downstream_controls', f'points/{point_id}/point.json',
                'route_bypass_method.downstream_controls must be an array; use [] only when shared control evidence explains the absence.',
                pointer='/route_bypass_method/downstream_controls', repair_kind='format'))
        for field in METHOD_POINT_EVIDENCE_FIELDS:
            if not _string_list(method.get(field)):
                problems.append(problem(
                    'expert.route_candidate_method_evidence', f'points/{point_id}/point.json',
                    f'route_bypass_method.{field} must be a nonempty string array; route registration or framework type alone is not current-system dispatch semantics.',
                    pointer=f'/route_bypass_method/{field}', repair_kind='content'))
        problems.extend(_scope_crossing_problems(point_id, method))
    return problems


def _method_catalog_problems(snapshot):
    report = snapshot.get('report') or {}
    if not isinstance(report, dict):
        return [problem(
            'expert.route_method.report', 'analysis_report.md',
            'The static-audit summary must be a JSON object.',
            pointer='$', repair_kind='format')]
    catalog = report.get('route_bypass_method_catalog')
    if not isinstance(catalog, dict):
        return [problem(
            'expert.route_method.missing', 'analysis_report.md',
            'The static-audit summary must include route_bypass_method_catalog; interface inventory rows are not this expert denominator.',
            pointer='/route_bypass_method_catalog')]
    problems = []
    status = catalog.get('status')
    if status not in METHOD_CATALOG_STATUSES:
        problems.append(problem(
            'expert.route_method.status', 'analysis_report.md',
            f'route_bypass_method_catalog.status must be one of {sorted(METHOD_CATALOG_STATUSES)}.',
            pointer='/route_bypass_method_catalog/status', repair_kind='format'))
    for field in METHOD_COUNT_FIELDS:
        value = catalog.get(field)
        if type(value) is not int or value < 0:
            problems.append(problem(
                'expert.route_method.count', 'analysis_report.md',
                f'route_bypass_method_catalog.{field} must be a nonnegative method-family count, not an interface count.',
                pointer=f'/route_bypass_method_catalog/{field}', repair_kind='format'))
    candidate_ids = catalog.get('candidate_method_ids')
    if not _string_list(candidate_ids):
        problems.append(problem(
            'expert.route_method.candidate_ids', 'analysis_report.md',
            'route_bypass_method_catalog.candidate_method_ids must be an array of method-id strings.',
            pointer='/route_bypass_method_catalog/candidate_method_ids', repair_kind='format'))
        candidate_ids = []
    if type(catalog.get('candidate_method_count')) is int and catalog['candidate_method_count'] != len(set(candidate_ids)):
        problems.append(problem(
            'expert.route_method.candidate_count', 'analysis_report.md',
            'candidate_method_count must equal the unique candidate_method_ids length.',
            pointer='/route_bypass_method_catalog/candidate_method_count'))
    if (type(catalog.get('candidate_method_count')) is int
            and catalog['candidate_method_count'] > 0
            and catalog.get('representative_witness_count') < catalog['candidate_method_count']):
        problems.append(problem(
            'expert.route_method.witness_count', 'analysis_report.md',
            'Every candidate method needs at least one representative witness; witness_count cannot be smaller than candidate_method_count.',
            pointer='/route_bypass_method_catalog/representative_witness_count'))
    missing = catalog.get('missing_evidence_gap_ids')
    if not isinstance(missing, list) or not all(isinstance(item, str) and item for item in missing):
        problems.append(problem(
            'expert.route_method.missing_gaps', 'analysis_report.md',
            'route_bypass_method_catalog.missing_evidence_gap_ids must be an array of gap-id strings.',
            pointer='/route_bypass_method_catalog/missing_evidence_gap_ids', repair_kind='format'))
        missing = []
    gap_ids = {
        gap.get('gap_id')
        for gap in snapshot.get('gaps') or []
        if isinstance(gap, dict)
    }
    unknown = [gap_id for gap_id in missing if gap_id not in gap_ids]
    if unknown:
        problems.append(problem(
            'expert.route_method.gap_ref', 'analysis_report.md',
            f'missing_evidence_gap_ids are absent from coverage_reconciliation.gaps: {unknown!r}.',
            pointer='/route_bypass_method_catalog/missing_evidence_gap_ids', repair_kind='format'))
    if status in {'partial', 'blocked'} and not missing:
        problems.append(problem(
            'expert.route_method.incomplete_without_gap', 'analysis_report.md',
            'A partial/blocked method catalog must name concrete evidence gaps instead of silently treating a partial route sample as complete.',
            pointer='/route_bypass_method_catalog/missing_evidence_gap_ids'))
    candidate_point_ids = {
        point_id
        for row in snapshot.get('rows') or []
        if row.get('result') == 'candidate'
        for point_id in row.get('point_ids') or []
        if isinstance(point_id, str)
    }
    if isinstance(catalog.get('candidate_method_count'), int):
        if catalog['candidate_method_count'] != len(candidate_point_ids):
            problems.append(problem(
                'expert.route_method.candidate_row_count', 'analysis_report.md',
                f'candidate_method_count must equal unique candidate matrix point ids ({len(candidate_point_ids)}).',
                pointer='/route_bypass_method_catalog/candidate_method_count'))
    if not isinstance(candidate_ids, list):
        candidate_ids = []
    if set(candidate_ids) != candidate_point_ids:
        problems.append(problem(
            'expert.route_method.candidate_point_binding', 'analysis_report.md',
            f'candidate_method_ids must exactly equal candidate matrix point ids {sorted(candidate_point_ids)!r}.',
            pointer='/route_bypass_method_catalog/candidate_method_ids'))
    if status == 'complete' and missing:
        problems.append(problem(
            'expert.route_method.complete_with_gap', 'analysis_report.md',
            'A complete method-family catalog cannot still reference missing-evidence gaps.',
            pointer='/route_bypass_method_catalog/missing_evidence_gap_ids'))
    if status == 'complete' and type(catalog.get('method_family_count')) is int and catalog['method_family_count'] < 12:
        problems.append(problem(
            'expert.route_method.baseline_families', 'analysis_report.md',
            'A complete claim must close all twelve baseline method families with candidate/refuted/not_applicable/unresolved-supported evidence.',
            pointer='/route_bypass_method_catalog/method_family_count'))
    if report.get('full_analysis_status') == 'complete' and status != 'complete':
        problems.append(problem(
            'expert.route_method.complete_claim_mismatch', 'analysis_report.md',
            'full_analysis_status=complete requires route_bypass_method_catalog.status=complete.',
            pointer='/route_bypass_method_catalog/status'))
    problems.extend(_gate_and_self_check_problems(catalog, missing, gap_ids))
    problems.extend(_evidence_source_problems(catalog, status, missing, snapshot.get('gaps')))
    return problems



def _evidence_source_problems(catalog, catalog_status, missing, gaps=None):
    """Require this expert to close its own source union before delegation or completion.

    A missing method-family baseline is not an automatic handoff to another expert.  The route
    expert must search restored/extracted materials and configuration, and when TaskPack grants
    a live runtime environment and read-only tools it must attempt an authorized runtime
    observation.  Pure-static runs without a deployed runtime environment may legitimately
    deliver with ``runtime_read_only_collection_attempted=False``.
    """
    problems = []
    source = catalog.get('evidence_source_check') if isinstance(catalog, dict) else None
    if not isinstance(source, dict):
        return [problem(
            'expert.route_method.evidence_source_check', 'analysis_report.md',
            'route_bypass_method_catalog.evidence_source_check must record the source union and read-only collection attempt.',
            pointer='/route_bypass_method_catalog/evidence_source_check', repair_kind='content')]
    status = source.get('status')
    if status not in EVIDENCE_SOURCE_STATUSES:
        problems.append(problem(
            'expert.route_method.evidence_source_status', 'analysis_report.md',
            f'evidence_source_check.status must be one of {sorted(EVIDENCE_SOURCE_STATUSES)}.',
            pointer='/route_bypass_method_catalog/evidence_source_check/status', repair_kind='format'))
        status = None
    source_types = source.get('source_types')
    if not _string_list(source_types):
        problems.append(problem(
            'expert.route_method.evidence_source_types', 'analysis_report.md',
            'evidence_source_check.source_types must be an array of nonempty strings.',
            pointer='/route_bypass_method_catalog/evidence_source_check/source_types',
            repair_kind='format'))
        source_types = []
    invalid_source_types = [item for item in source_types if item not in EVIDENCE_SOURCE_TYPES]
    if invalid_source_types:
        problems.append(problem(
            'expert.route_method.evidence_source_type_value', 'analysis_report.md',
            f'evidence_source_check.source_types contains invalid values: {invalid_source_types!r}.',
            pointer='/route_bypass_method_catalog/evidence_source_check/source_types',
            repair_kind='format'))
    inventory = source.get('source_inventory')
    if not isinstance(inventory, list) or not inventory:
        problems.append(problem(
            'expert.route_method.source_inventory', 'analysis_report.md',
            'evidence_source_check.source_inventory must be a nonempty array.',
            pointer='/route_bypass_method_catalog/evidence_source_check/source_inventory',
            repair_kind='content'))
        inventory = []
    planes = set()
    for index, entry in enumerate(inventory):
        if not isinstance(entry, dict):
            problems.append(problem(
                'expert.route_method.source_entry', 'analysis_report.md',
                f'source_inventory[{index}] must be an object.',
                pointer=f'/route_bypass_method_catalog/evidence_source_check/source_inventory/{index}',
                repair_kind='format'))
            continue
        plane = entry.get('plane')
        if plane not in {'access', 'dispatch', 'both'}:
            problems.append(problem(
                'expert.route_method.source_plane', 'analysis_report.md',
                f'source_inventory[{index}].plane must be access, dispatch, or both.',
                pointer=f'/route_bypass_method_catalog/evidence_source_check/source_inventory/{index}/plane',
                repair_kind='format'))
        else:
            planes.update({'access'} if plane == 'access' else {'dispatch'} if plane == 'dispatch' else {'access', 'dispatch'})
        if not _nonempty(entry.get('source_ref')) or not _nonempty(entry.get('scope')):
            problems.append(problem(
                'expert.route_method.source_fields', 'analysis_report.md',
                f'source_inventory[{index}] needs source_ref and a concrete scope.',
                pointer=f'/route_bypass_method_catalog/evidence_source_check/source_inventory/{index}',
                repair_kind='content'))
        if entry.get('source_type') not in EVIDENCE_SOURCE_TYPES:
            problems.append(problem(
                'expert.route_method.source_type', 'analysis_report.md',
                f'source_inventory[{index}].source_type is invalid.',
                pointer=f'/route_bypass_method_catalog/evidence_source_check/source_inventory/{index}/source_type',
                repair_kind='format'))
    for boolean in ('source_union_complete', 'runtime_read_only_collection_attempted',
                    'unresolved_gap_reopened'):
        if type(source.get(boolean)) is not bool:
            problems.append(problem(
                'expert.route_method.evidence_source_boolean', 'analysis_report.md',
                f'evidence_source_check.{boolean} must be boolean.',
                pointer=f'/route_bypass_method_catalog/evidence_source_check/{boolean}',
                repair_kind='format'))
    inventory_types = {
        entry.get('source_type') for entry in inventory if isinstance(entry, dict)
    }
    has_source_unavailable_gap = any(
        isinstance(gap, dict) and gap.get('kind') in {'source_unavailable', 'runtime_unavailable'}
        for gap in (gaps or [])
    )
    explicit_static_only = (
        source.get('runtime_available') is False
        or source.get('runtime_environment_available') is False
    )
    runtime_present = (
        not explicit_static_only
        and not has_source_unavailable_gap
        and (
            'runtime_read_only_observation' in set(source_types)
            or 'runtime_read_only_observation' in inventory_types
        )
    )
    if catalog_status == 'complete':
        if status != 'complete':
            problems.append(problem(
                'expert.route_method.evidence_source_incomplete', 'analysis_report.md',
                'A complete route catalog requires evidence_source_check.status=complete.',
                pointer='/route_bypass_method_catalog/evidence_source_check/status'))
        if planes != {'access', 'dispatch'}:
            problems.append(problem(
                'expert.route_method.source_plane_union', 'analysis_report.md',
                'A complete route catalog must bind concrete access-plane and dispatch-plane sources.',
                pointer='/route_bypass_method_catalog/evidence_source_check/source_inventory',
                repair_kind='content'))
        required_types = (
            {'restored_or_extracted_material', 'configuration'}
            if explicit_static_only
            else {'restored_or_extracted_material', 'configuration', 'runtime_read_only_observation'}
        )
        if not required_types.issubset(set(source_types)):
            problems.append(problem(
                'expert.route_method.source_type_union', 'analysis_report.md',
                'A complete catalog must record restored/extracted material, configuration, and '
                '(when runtime exists) runtime read-only observation among source_types.',
                pointer='/route_bypass_method_catalog/evidence_source_check/source_types',
                repair_kind='content'))
        if not explicit_static_only and 'runtime_read_only_observation' not in inventory_types:
            problems.append(problem(
                'expert.route_method.runtime_source_inventory', 'analysis_report.md',
                'A complete catalog must bind a concrete runtime read-only observation in source_inventory.',
                pointer='/route_bypass_method_catalog/evidence_source_check/source_inventory',
                repair_kind='content'))
        if source.get('source_union_complete') is not True:
            problems.append(problem(
                'expert.route_method.source_union', 'analysis_report.md',
                'source_union_complete must be true before route catalog status can be complete.',
                pointer='/route_bypass_method_catalog/evidence_source_check/source_union_complete',
                repair_kind='content'))
        if not explicit_static_only and source.get('runtime_read_only_collection_attempted') is not True:
            problems.append(problem(
                'expert.route_method.runtime_collection', 'analysis_report.md',
                'A complete catalog with an available runtime must record an authorized read-only runtime collection attempt.',
                pointer='/route_bypass_method_catalog/evidence_source_check/runtime_read_only_collection_attempted',
                repair_kind='content'))
    if missing:
        if catalog_status != 'blocked' and status != 'blocked' and source.get('unresolved_gap_reopened') is not True:
            problems.append(problem(
                'expert.route_method.gap_not_reopened', 'analysis_report.md',
                'Every unresolved route gap must record that the expert reopened and searched the available source/config evidence union before retaining it.',
                pointer='/route_bypass_method_catalog/evidence_source_check/unresolved_gap_reopened',
                repair_kind='content'))
        if (runtime_present and catalog_status != 'blocked' and status != 'blocked'
                and source.get('runtime_read_only_collection_attempted') is not True):
            problems.append(problem(
                'expert.route_method.gap_runtime_not_attempted', 'analysis_report.md',
                'When a runtime environment is available, a retained unresolved gap must record an authorized read-only runtime collection attempt before it may remain open.',
                pointer='/route_bypass_method_catalog/evidence_source_check/runtime_read_only_collection_attempted',
                repair_kind='content'))
    if catalog_status == 'complete' and missing:
        # Kept adjacent to source checks to make machine rejection deterministic.
        pass
    return problems

def _gate_and_self_check_problems(catalog, missing, gap_ids):
    """Require explicit applicability decisions and a machine-checkable boundary self-check.

    The method catalog is reusable across languages and route planes.  A silent, unstated
    g6/g7 exclusion lets a candidate import hidden framework assumptions, so even a partial
    catalog must register the decision and its evidence/gap.
    """
    problems = []
    exclusions = catalog.get('gate_applicability_exclusions') if isinstance(catalog, dict) else None
    if not isinstance(exclusions, list) or not exclusions:
        problems.append(problem(
            'expert.route_method.gate_exclusions', 'analysis_report.md',
            'route_bypass_method_catalog.gate_applicability_exclusions must explicitly register g6 and g7 applicability/evidence.',
            pointer='/route_bypass_method_catalog/gate_applicability_exclusions', repair_kind='content'))
        exclusions = []
    by_gate = {}
    for index, entry in enumerate(exclusions):
        if not isinstance(entry, dict):
            problems.append(problem(
                'expert.route_method.gate_exclusion_type', 'analysis_report.md',
                f'gate_applicability_exclusions[{index}] must be an object.',
                pointer=f'/route_bypass_method_catalog/gate_applicability_exclusions/{index}',
                repair_kind='format'))
            continue
        gate_id = entry.get('gate_id')
        if gate_id not in {'g6', 'g7'}:
            problems.append(problem(
                'expert.route_method.gate_exclusion_id', 'analysis_report.md',
                f'gate_applicability_exclusions[{index}] has invalid gate_id {gate_id!r}.',
                pointer=f'/route_bypass_method_catalog/gate_applicability_exclusions/{index}/gate_id',
                repair_kind='format'))
            continue
        by_gate[gate_id] = entry
        state = entry.get('state')
        if state not in {'applicable', 'not_observed', 'not_applicable'}:
            problems.append(problem(
                'expert.route_method.gate_exclusion_state', 'analysis_report.md',
                f'g{gate_id[-1]} applicability state must be applicable, not_observed, or not_applicable.',
                pointer=f'/route_bypass_method_catalog/gate_applicability_exclusions/{index}/state',
                repair_kind='format'))
        if not _string_list(entry.get('evidence_refs')):
            problems.append(problem(
                'expert.route_method.gate_exclusion_evidence', 'analysis_report.md',
                f'{gate_id} needs current-system source/config evidence_refs for its applicability decision.',
                pointer=f'/route_bypass_method_catalog/gate_applicability_exclusions/{index}/evidence_refs',
                repair_kind='content'))
        gap_id = entry.get('gap_id')
        if state in {'not_observed'}:
            if gap_id not in gap_ids and gap_id not in missing:
                problems.append(problem(
                    'expert.route_method.gate_exclusion_gap', 'analysis_report.md',
                    f'{gate_id} is not closed by its evidence and must reference a reconciled gap.',
                    pointer=f'/route_bypass_method_catalog/gate_applicability_exclusions/{index}/gap_id',
                    repair_kind='content'))
    for gate_id in ('g6', 'g7'):
        if gate_id not in by_gate:
            problems.append(problem(
                'expert.route_method.gate_exclusion_missing', 'analysis_report.md',
                f'{gate_id} applicability is missing from gate_applicability_exclusions.',
                pointer='/route_bypass_method_catalog/gate_applicability_exclusions',
                repair_kind='content'))
    self_check = catalog.get('self_check') if isinstance(catalog, dict) else None
    required_booleans = (
        'no_request_sent', 'confirmed_claim_present', 'cross_class_verdict_present',
        'candidate_support_complete', 'gate_exclusions_registered', 'interface_denominator_used',
        'trace_paths_verified',
    )
    if not isinstance(self_check, dict):
        return problems + [problem(
            'expert.route_method.self_check', 'analysis_report.md',
            'route_bypass_method_catalog.self_check must record the boundary checks before delivery.',
            pointer='/route_bypass_method_catalog/self_check', repair_kind='content')]
    for field in required_booleans:
        if type(self_check.get(field)) is not bool:
            problems.append(problem(
                'expert.route_method.self_check_field', 'analysis_report.md',
                f'route_bypass_method_catalog.self_check.{field} must be boolean.',
                pointer=f'/route_bypass_method_catalog/self_check/{field}', repair_kind='format'))
    read_only_obs_only = (
        self_check.get('read_only_observation_only') is True
        or self_check.get('authorized_read_only_observation') is True
    )
    if self_check.get('no_request_sent') is not True and not read_only_obs_only:
        problems.append(problem(
            'expert.route_method.self_check_request', 'analysis_report.md',
            'vuln_route_bypass may not send active exploit or mutating requests '
            '(set no_request_sent=true for static/host-only inspection, or '
            'read_only_observation_only=true when TaskPack explicitly authorizes '
            'passive read-only observation); send dynamic verification to dynamic_prober.',
            pointer='/route_bypass_method_catalog/self_check/no_request_sent', repair_kind='content'))
    if self_check.get('confirmed_claim_present') or self_check.get('cross_class_verdict_present'):
        problems.append(problem(
            'expert.route_method.self_check_verdict', 'analysis_report.md',
            'a static route-method catalog may not contain confirmed or cross-class verdict claims.',
            pointer='/route_bypass_method_catalog/self_check', repair_kind='content'))
    if self_check.get('interface_denominator_used'):
        problems.append(problem(
            'expert.route_method.self_check_interface', 'analysis_report.md',
            'route-bypass coverage is method-family based; interface inventory may not be used as its denominator.',
            pointer='/route_bypass_method_catalog/self_check/interface_denominator_used',
            repair_kind='content'))
    if not self_check.get('gate_exclusions_registered'):
        problems.append(problem(
            'expert.route_method.self_check_gates', 'analysis_report.md',
            'self_check.gate_exclusions_registered must be true when g6/g7 decisions are delivered.',
            pointer='/route_bypass_method_catalog/self_check/gate_exclusions_registered',
            repair_kind='content'))
    if self_check.get('candidate_support_complete') is False and catalog.get('candidate_method_count'):
        problems.append(problem(
            'expert.route_method.self_check_candidate', 'analysis_report.md',
            'candidate_support_complete=false means the catalog must contain no candidate methods.',
            pointer='/route_bypass_method_catalog/self_check/candidate_support_complete',
            repair_kind='content'))
    return problems


def audit_breadth_warnings(snapshot):
    """Emit non-blocking breadth warnings for single-context tunnel vision or unresolved escape.

    These checks are completely language-, framework-, and product-agnostic and
    never reject a delivery on their own; they remind the auditor to verify
    whether Top active Route Contexts or runtime module activation were overlooked.
    """
    warnings = []
    rows = snapshot.get('rows') or []
    points = snapshot.get('points') or {}
    report = snapshot.get('report') or {}
    catalog = report.get('route_bypass_method_catalog') if isinstance(report, dict) else None

    if len(rows) >= 12:
        # Strip leading family title before first ':' to compare bound plane refs.
        locator_bodies = []
        for row in rows:
            loc = str(row.get('row_locator') or '').strip()
            body = loc.split(':', 1)[1].strip() if ':' in loc else loc
            if body:
                locator_bodies.append(body)
        if len(locator_bodies) >= 10 and len(set(locator_bodies)) == 1:
            warnings.append({
                'code': 'breadth.single_locator_across_all_families',
                'artifact': 'coverage_matrix.csv',
                'message': (
                    'All 12 method-family rows cite the exact same access/dispatch locator text. '
                    'Verify that Top active Route Contexts (by interface/route share) were audited '
                    'rather than closing or leaving unresolved global families from a single module.'
                ),
            })

        unresolved_count = sum(1 for row in rows if row.get('result') == 'unresolved')
        if unresolved_count >= 8:
            warnings.append({
                'code': 'breadth.excessive_unresolved_families',
                'artifact': 'coverage_matrix.csv',
                'message': (
                    f'{unresolved_count}/12 method families remain unresolved. Before delivering, '
                    'verify that the Top-2 highest-interface-share active Route Contexts have had '
                    'their access filters, path matchers, and declarative allowlists extracted and checked.'
                ),
            })

    # Detect speculative candidates built on modules whose active runtime mount was not verified.
    for point_id, pt in points.items():
        if not isinstance(pt, dict):
            continue
        blob = ' '.join(
            str(v) for v in (
                pt.get('summary') or '',
                (pt.get('route_bypass_method') or {}).get('dispatch_plane_semantics') or '',
                (pt.get('route_bypass_method') or {}).get('representative_witness') or '',
            )
        ).lower()
        if any(phrase in blob for phrase in ('whether ', 'likely active', 'may not be mounted', 'unverified mount')):
            warnings.append({
                'code': 'breadth.speculative_unverified_runtime_mount',
                'artifact': f'points/{point_id}/point.json',
                'message': (
                    f'Candidate {point_id!r} contains uncertain runtime-mount wording. Confirm from '
                    'read-only active runtime/deployment evidence that its owning module/context is '
                    'actually loaded and mounted on the running listener before submitting.'
                ),
            })

    if isinstance(catalog, dict):
        source = catalog.get('evidence_source_check')
        inventory = source.get('source_inventory') if isinstance(source, dict) else None
        if isinstance(inventory, list):
            access_code_sources = {
                str(entry.get('source_ref') or '').strip()
                for entry in inventory
                if isinstance(entry, dict)
                and entry.get('plane') in {'access', 'both'}
                and entry.get('source_type') == 'restored_or_extracted_material'
                and str(entry.get('source_ref') or '').strip()
            }
            if len(access_code_sources) <= 1 and len(rows) >= 12:
                warnings.append({
                    'code': 'breadth.single_access_guard_source',
                    'artifact': 'analysis_report.md',
                    'message': (
                        f'Only {len(access_code_sources)} access-plane source file(s) cited in source_inventory. '
                        'If the listener mounts both a root context (/) and sub-contexts (/sub), confirm both '
                        'Intra-Context guards and Cross-Context root delegated-prefix exemptions were audited.'
                    ),
                })
            elif len(access_code_sources) >= 2 and len(points) <= 1:
                mf02_mf03_candidates = sum(
                    1 for row in rows
                    if row.get('sub_item_id') in {'mf02', 'mf03'} and row.get('result') == 'candidate'
                )
                if mf02_mf03_candidates <= 1:
                    warnings.append({
                        'code': 'breadth.multi_guard_early_stop_after_single_candidate',
                        'artifact': 'analysis_report.md',
                        'message': (
                            f'{len(access_code_sources)} access-plane guard sources were inspected, '
                            f'yet only {len(points)} candidate point was delivered. Verify you did not '
                            'stop early after the first finding: check every audited context for '
                            'Intra-Context mf02, Cross-Context delegated-prefix mf02, mf03/mf10, '
                            'and filter-binding gaps (mf05/mf09) before submitting.'
                        ),
                    })
            config_scopes = {
                str(entry.get('source_ref') or '').strip()
                for entry in inventory
                if isinstance(entry, dict) and entry.get('source_type') == 'configuration'
                and str(entry.get('source_ref') or '').strip()
            }
            closed_negative = sum(
                1 for row in rows if row.get('result') in {'not_applicable', 'refuted'}
            )
            if len(config_scopes) <= 1 and closed_negative >= 10:
                warnings.append({
                    'code': 'breadth.single_config_source_with_broad_negatives',
                    'artifact': 'analysis_report.md',
                    'message': (
                        f'Only {len(config_scopes)} configuration source(s) recorded in source_inventory '
                        f'while {closed_negative}/12 method families are closed as refuted/not_applicable. '
                        'Confirm no additional active Route Context configuration was left unaudited.'
                    ),
                })

    # Universal anti-inversion & evidence-ID typo self-checks (strictly non-blocking).
    import re as _re
    rows_by_sub = {str(r.get('sub_item_id') or '').strip(): r for r in rows}

    # 1. Warn if mf02 is refuted when raw/unnormalized URI guards or prefix/wildcard exemptions exist
    #    without citing pre-match normalization or explicit container dot-segment rejection.
    mf02_row = rows_by_sub.get('mf02')
    if isinstance(mf02_row, dict) and mf02_row.get('result') == 'refuted':
        reason_l = str(mf02_row.get('class_reason') or '').lower()
        has_norm_proof = any(
            kw in reason_l
            for kw in (
                'normaliz', 'canonical', 'reject', 'disallow', 'block', 'decode before', 'pre-normalized',
                '规范化', '归一化', '拒绝', '拦截', '门前解码',
            )
        )
        raw_uri_signal = any(
            any(
                kw in str(val).lower()
                for kw in (
                    'getrequesturi', 'raw uri', 'raw request', 'unnormalized', 'requesturi',
                    'pathmatcher', 'antpathmatcher', '原始uri', '原始路径', '未规范化',
                )
            )
            for val in (
                [reason_l]
                + [str(entry.get('scope') or '') for entry in (
                    (catalog.get('evidence_source_check') or {}).get('source_inventory') or []
                ) if isinstance(catalog, dict) and isinstance(entry, dict)]
                + [
                    str((pt.get('route_bypass_method') or {}).get('access_plane_semantics') or '')
                    for pt in points.values() if isinstance(pt, dict)
                ]
            )
        )
        if raw_uri_signal and not has_norm_proof:
            warnings.append({
                'code': 'breadth.mf02_refuted_without_prematch_normalization_proof',
                'artifact': 'coverage_matrix.csv',
                'message': (
                    'mf02 is marked refuted while raw/unnormalized URI access guards appear in evidence, '
                    'and class_reason does not cite pre-match normalization or container rejection of dot segments. '
                    'Verify BOTH Intra-Context exempt prefixes and shared-parent-gate Cross-Context/delegated prefixes '
                    '(e.g. raw-URI prefix/wildcard + relative segments normalizing to a protected route).'
                ),
            })

    # 2. Warn if mf03 is refuted using the inverted reasoning "gate does not strip semicolon/matrix".
    mf03_row = rows_by_sub.get('mf03')
    if isinstance(mf03_row, dict) and mf03_row.get('result') == 'refuted':
        reason_l = str(mf03_row.get('class_reason') or '').lower()
        if any(
            kw in reason_l
            for kw in (
                'not strip', "doesn't strip", 'does not strip', 'do not strip', 'retains semicolon',
                '不剥离', '未剥离', '不去除', '未去除', '保留分号',
            )
        ):
            warnings.append({
                'code': 'breadth.mf03_refuted_by_non_stripping_gate_inversion',
                'artifact': 'coverage_matrix.csv',
                'message': (
                    'mf03 is marked refuted because the access gate does not strip semicolon/matrix parameters. '
                    'Remember mf03 is bidirectional: when the access gate retains raw parameters while the dispatch '
                    'container strips them, appending a parameter plus an exempt suffix/pattern to a protected route '
                    'still creates an access/dispatch view split.'
                ),
            })

    # 3. Warn on likely sequential evidence-ID digit typos (e.g. leading zero like host-observation-0484).
    all_refs = []
    for row in rows:
        all_refs.extend(row.get('evidence_refs') or [])
    for trace in snapshot.get('traces') or []:
        if isinstance(trace, dict):
            all_refs.extend(trace.get('evidence_refs') or [])
    for pt in points.values():
        if isinstance(pt, dict):
            all_refs.extend(pt.get('evidence_refs') or [])
            rbm = pt.get('route_bypass_method')
            if isinstance(rbm, dict):
                for fld in METHOD_POINT_EVIDENCE_FIELDS:
                    all_refs.extend(rbm.get(fld) or [])
    suspicious_refs = sorted({
        ref for ref in all_refs
        if isinstance(ref, str) and _re.fullmatch(r'(?:host-observation|lab)-0\d+(?:-receipt)?', ref.strip())
    })
    if suspicious_refs:
        warnings.append({
            'code': 'breadth.suspicious_leading_zero_evidence_ref',
            'artifact': 'coverage_reconciliation.json',
            'message': (
                f'Found evidence_ref(s) with suspicious leading zero(s): {suspicious_refs!r}. '
                'Sequential Plumb observation/lab IDs do not start with 0; verify against actual tool receipts '
                'before staging to avoid nonexistent-evidence rejection.'
            ),
        })

    # 4. Warn if multiple candidate points reuse the exact same candidate_request_shape (1-payload shortcut).
    shape_to_points = {}
    for point_id, pt in points.items():
        if not isinstance(pt, dict):
            continue
        crossing = (pt.get('route_bypass_method') or {}).get('scope_crossing')
        if isinstance(crossing, dict):
            shape = ' '.join(str(crossing.get('candidate_request_shape') or '').split())
            if shape:
                shape_to_points.setdefault(shape, []).append(point_id)
    dup_shapes = {shape: sorted(pids) for shape, pids in shape_to_points.items() if len(pids) >= 2}
    if dup_shapes:
        warnings.append({
            'code': 'breadth.duplicate_candidate_request_shape_across_points',
            'artifact': 'analysis_report.md',
            'message': (
                f'Multiple candidate points reuse the exact same candidate_request_shape: {dup_shapes!r}. '
                'Do not stamp one composite payload across multiple method families while skipping other '
                'distinct allowlist classes in $PLUMB_SESSION_WORK/context_allowlist_ledger.md (e.g. standalone prefix-wildcard '
                'mf02 without semicolon truncation, suffix-wildcard mf03 parameter-stripping, or independent '
                'mounted sub-context guards).'
            ),
        })

    # 5. Warn if every mf02 candidate relies on semicolon/parameter truncation rather than checking pure prefix wildcards.
    mf02_row = rows_by_sub.get('mf02')
    if isinstance(mf02_row, dict) and mf02_row.get('result') == 'candidate':
        mf02_pids = [pid for pid in (mf02_row.get('point_ids') or []) if isinstance(pid, str)]
        mf02_shapes = []
        for pid in mf02_pids:
            pt = points.get(pid)
            if isinstance(pt, dict):
                crossing = (pt.get('route_bypass_method') or {}).get('scope_crossing')
                if isinstance(crossing, dict):
                    s = str(crossing.get('candidate_request_shape') or '').strip()
                    if s:
                        mf02_shapes.append(s)
        if mf02_shapes and all(';' in s for s in mf02_shapes):
            warnings.append({
                'code': 'breadth.mf02_depends_only_on_parameter_truncation',
                'artifact': 'coverage_matrix.csv',
                'message': (
                    'Every mf02 candidate currently depends on ";" parameter truncation. Verify whether '
                    '$PLUMB_SESSION_WORK/context_allowlist_ledger.md also contains pure prefix/recursive-wildcard exemptions '
                    '(on the root gate or any independently mounted sub-context) that allow standalone '
                    'relative-segment traversal without ";" truncation.'
                ),
            })
    return warnings


def load_snapshot_from_dir(out_dir):
    """Build a check(snapshot)-compatible dict from a delivery output directory."""
    import csv
    import json
    import re
    from pathlib import Path

    root = Path(out_dir)
    rows = []
    matrix_path = root / 'coverage_matrix.csv'
    if matrix_path.is_file():
        with matrix_path.open(newline='', encoding='utf-8') as handle:
            for raw in csv.DictReader(handle):
                row = dict(raw)
                for field in ('evidence_refs', 'point_ids', 'gap_ids'):
                    val = row.get(field) or ''
                    if isinstance(val, str) and val.strip():
                        try:
                            parsed = json.loads(val)
                            row[field] = parsed if isinstance(parsed, list) else [str(parsed)]
                        except json.JSONDecodeError:
                            row[field] = [val.strip()]
                    else:
                        row[field] = []
                rows.append(row)

    reconciliation = {}
    recon_path = root / 'coverage_reconciliation.json'
    if recon_path.is_file():
        reconciliation = json.loads(recon_path.read_text(encoding='utf-8'))

    report = {}
    report_path = root / 'analysis_report.md'
    if report_path.is_file():
        body = report_path.read_text(encoding='utf-8')
        match = re.search(
            r'```json[ \t]+static-audit-summary[ \t]*\n(.*?)\n```',
            body,
            re.IGNORECASE | re.DOTALL,
        )
        if match:
            report = json.loads(match.group(1))

    points = {}
    points_dir = root / 'points'
    if points_dir.is_dir():
        for point_json in sorted(points_dir.glob('*/point.json')):
            point_id = point_json.parent.name
            points[point_id] = json.loads(point_json.read_text(encoding='utf-8'))

    return {
        'expert_id': 'vuln_route_bypass',
        'rows': rows,
        'points': points,
        'groups': reconciliation.get('groups') or [],
        'gaps': reconciliation.get('gaps') or [],
        'traces': reconciliation.get('traces') or [],
        'report': report,
    }


def main(argv=None):
    import argparse
    import json
    import sys

    parser = argparse.ArgumentParser(
        description='Preflight a vuln_route_bypass output directory against static_audit_check rules.'
    )
    parser.add_argument(
        '--out-dir',
        required=True,
        help='Delivery directory containing analysis_report.md, coverage_matrix.csv, coverage_reconciliation.json, and points/.',
    )
    args = parser.parse_args(argv)
    try:
        snapshot = load_snapshot_from_dir(args.out_dir)
    except Exception as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    errors = check(snapshot)
    warnings = audit_breadth_warnings(snapshot)
    payload = {
        'ok': len(errors) == 0,
        'out_dir': str(args.out_dir),
        'error_count': len(errors),
        'warning_count': len(warnings),
        'errors': errors,
        'warnings': warnings,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if not errors else 2


if __name__ == '__main__':
    raise SystemExit(main())
