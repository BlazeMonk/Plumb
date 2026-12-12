"""Compare submitted summary counts and completion claims with the actual matrix."""

import json

from plumb.kernel.static_audit_shared import (
    STATIC_AUDIT_SCHEMA, SUMMARY_FIELDS, REPORT_BLOCK, _problem,
    _is_list, _identity_counts, _matrix_identities, _semantic_coverage,
)


def _validate_report(state, config=None):
    report = state.report
    if report is None:
        return []
    problems = []
    for field in SUMMARY_FIELDS:
        if field not in report:
            problems.append(_problem('report.field_missing', 'analysis_report.md', f'/{field}',
                                     f'Top-level static-audit summary lacks {field}.', 'content'))
    if report.get('schema') != STATIC_AUDIT_SCHEMA:
        problems.append(_problem('report.schema', 'analysis_report.md', '/schema',
                                 f'Must equal {STATIC_AUDIT_SCHEMA!r}.', 'format'))
    if report.get('confirmed_vulnerability_count') != 0:
        problems.append(_problem('report.confirmed_count', 'analysis_report.md',
                                 '/confirmed_vulnerability_count',
                                 'A static analysis must report zero confirmed vulnerabilities.',
                                 'content'))
    _report_candidates(state, report, problems)
    if (config or {}).get('material_scope', {}).get('identity_set_complete') is False:
        _report_pointer_scope(config, report, problems)
    else:
        _report_interfaces(state, report, problems)
    _report_semantic_units(state, config or {}, report, problems)
    _report_completion(state, report, problems)
    return problems


def _report_pointer_scope(config, report, problems):
    scope = config['material_scope']
    expected = {'interface_denominator': None, 'interface_closed_count': None,
                'interface_analysis_status': 'unknown', 'provenance_anchor_count': scope['anchor_count'],
                'declared_interface_count': scope['declared_interface_count']}
    for field, value in expected.items():
        if field not in report or report[field] != value:
            problems.append(_problem('report.provenance_scope', 'analysis_report.md', '/' + field,
                f'Pointer-bound semantic coverage requires {field}={value!r}; the provenance anchor '
                'does not prove the full interface set or any covered-interface count.', 'content'))


def _report_candidates(state, report, problems):
    candidate_points = sorted({point for row in state.matrix
                              for point in row.values['point_ids']
                              if row.values['result'] == 'candidate'})
    declared_count = report.get('vulnerability_count')
    if type(declared_count) is not int or declared_count != len(candidate_points):
        problems.append(_problem('report.candidate_count', 'analysis_report.md',
                                 '/vulnerability_count',
                                 f'Declared {declared_count!r}; unique candidate points are '
                                 f'{len(candidate_points)}.', 'content',
                                 related_ids=candidate_points))
    find = report.get('vulnerability_found')
    if find not in ('yes', 'no', 'partial'):
        problems.append(_problem('report.vulnerability_found', 'analysis_report.md',
                                 '/vulnerability_found',
                                 'Must be yes, no, or partial.', 'format'))
    elif candidate_points and find == 'no':
        problems.append(_problem('report.vulnerability_found_mismatch',
                                 'analysis_report.md', '/vulnerability_found',
                                 'The submission contains candidate points.', 'content'))
    elif not candidate_points and find == 'yes':
        problems.append(_problem('report.vulnerability_found_mismatch',
                                 'analysis_report.md', '/vulnerability_found',
                                 'No candidate point exists.', 'content'))


def _report_interfaces(state, report, problems):
    rows_by_identity, rows_by_coverage, closed, analyzed, unresolved = _identity_counts(state)
    missing = sorted(set(state.baseline) - set(rows_by_identity))
    account_baseline = state.coverage_baseline
    interface_count = sum(1 for identity in account_baseline
                         if account_baseline[identity]['type'] == 'interface_inventory')
    interface_closed = sum(1 for identity in closed
                           if account_baseline.get(identity, {}).get('type') == 'interface_inventory')
    if report.get('interface_denominator') != interface_count:
        problems.append(_problem('report.interface_denominator', 'analysis_report.md',
                                 '/interface_denominator',
                                 f'Declared {report.get("interface_denominator")!r}; '
                                 f'accepted interfaces are {interface_count}.', 'content'))
    if report.get('interface_closed_count') != interface_closed:
        problems.append(_problem('report.interface_closed', 'analysis_report.md',
                                 '/interface_closed_count',
                                 f'Declared {report.get("interface_closed_count")!r}; '
                                 f'closed interfaces are {interface_closed}.', 'content'))
    interface_status = f'{interface_closed}/{interface_count}'
    if report.get('interface_analysis_status') != interface_status:
        problems.append(_problem('report.interface_status', 'analysis_report.md',
                                 '/interface_analysis_status',
                                 f'Declared {report.get("interface_analysis_status")!r}; '
                                 f'accepted status is {interface_status!r}.', 'content'))




def _report_semantic_units(state, config, report, problems):
    policy = config.get('coverage_policy', {})
    if not _semantic_coverage(policy):
        return
    expected = set(policy.get('required_sub_item_ids', ()))
    rows = {row.values.get('sub_item_id', ''): row for row in state.matrix}
    closed = sum(
        1 for identifier in expected
        if _semantic_row_closed(rows.get(identifier), state)
    )
    actual = {
        'semantic_unit_denominator': len(expected),
        'semantic_unit_closed_count': closed,
        'semantic_unit_analysis_status': f'{closed}/{len(expected)}',
    }
    for field, value in actual.items():
        if field not in report:
            problems.append(_problem('report.field_missing', 'analysis_report.md', f'/{field}',
                                     f'Top-level static-audit summary lacks {field}.', 'content'))
        elif report[field] != value:
            problems.append(_problem('report.semantic_unit_mismatch', 'analysis_report.md',
                                     f'/{field}',
                                     f'Declared {report[field]!r}; recomputed {value!r}.',
                                     'content', related_ids=[field]))


def _semantic_row_closed(row, state):
    if row is None:
        return False
    values = row.values
    trace = state.traces.get(values.get('trace_ref'), {})
    return (values.get('analysis_state') == 'analyzed'
            and values.get('result') in ('candidate', 'refuted', 'not_applicable')
            and bool(trace) and trace.get('stop_state') != 'static_unknown')


def _report_completion(state, report, problems):
    rows_by_identity, _, closed, _, unresolved = _identity_counts(state)
    missing = sorted(set(state.coverage_baseline) - set(rows_by_identity))
    blocking_gaps = sorted(gap_id for gap_id, gap in getattr(state, 'gaps', {}).items()
                           if gap.get('blocks_closure') is True)
    computed_complete = (not missing and not unresolved and set(state.coverage_baseline) <= closed
                         and not (_matrix_identities(state) - set(state.baseline))
                         and not blocking_gaps)
    if report.get('full_analysis_status') not in ('complete', 'partial', 'blocked'):
        problems.append(_problem('report.full_status_domain', 'analysis_report.md',
                                 '/full_analysis_status',
                                 'Must be complete, partial, or blocked.', 'format'))
    if report.get('full_analysis_status') == 'complete' and not computed_complete:
        problems.append(_problem('report.complete_mismatch', 'analysis_report.md',
                                 '/full_analysis_status',
                                 'complete is unsupported while identities, traces, or closure gaps remain open.',
                                 'content', related_ids=blocking_gaps))
    if not isinstance(report.get('non_interface_surface_analysis_status'), str) or not report.get(
            'non_interface_surface_analysis_status'):
        problems.append(_problem('report.non_interface_status', 'analysis_report.md',
                                 '/non_interface_surface_analysis_status',
                                 'A complete claim needs a concrete non-interface status.',
                                 'content'))
    _report_gaps(state, report, blocking_gaps, problems)


def _report_gaps(state, report, blocking_gaps, problems):
    top_gaps = report.get('top_gaps')
    if not _is_list(top_gaps) or not all(isinstance(value, str) for value in top_gaps):
        top_gaps = []
        problems.append(_problem('report.top_gaps', 'analysis_report.md', '/top_gaps',
                                 'top_gaps must be an array of gap_id strings.', 'format'))
    else:
        unknown = [value for value in top_gaps if value not in state.gaps]
        if unknown:
            problems.append(_problem('report.top_gaps_ref', 'analysis_report.md', '/top_gaps',
                                     'top_gaps must reference reconciliation gap ids.',
                                     'content', related_ids=unknown))
        missing = sorted(set(blocking_gaps) - set(top_gaps))
        if missing:
            problems.append(_problem('report.top_gaps_missing', 'analysis_report.md', '/top_gaps',
                                     'Every closure-blocking gap must be listed.', 'content',
                                     related_ids=missing))


def _read_report_summary(content: str):
    matches = REPORT_BLOCK.findall(content)
    if len(matches) != 1:
        return None
    try:
        return json.loads(matches[0])
    except json.JSONDecodeError:
        return None
