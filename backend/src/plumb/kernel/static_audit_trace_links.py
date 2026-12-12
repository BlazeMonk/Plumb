"""Keep unresolved trace terminals and coverage gaps consistent in both directions."""

from plumb.kernel.static_audit_shared import _is_list, _problem


def validate_trace_links(state):
    problems = []
    for trace_id, trace in state.traces.items():
        refs = trace.get('gap_ids')
        pointer = f'/traces/{trace_id}/gap_ids'
        if not _is_list(refs) or any(not isinstance(ref, str) for ref in refs):
            problems.append(_problem('trace.gap_type', 'coverage_reconciliation.json', pointer,
                                     'Trace gap_ids must be an array of gap ID strings.', 'format'))
            continue
        missing = [ref for ref in refs if ref not in state.gaps]
        if missing:
            problems.append(_problem('trace.gap_ref', 'coverage_reconciliation.json', pointer,
                                     'Trace gap_ids must reference actual gaps.', related_ids=missing))
        if trace.get('stop_state') == 'static_unknown':
            _unknown_trace(state, trace_id, refs, problems)
    for gap_id, gap in state.gaps.items():
        _gap_members(state, gap_id, gap, problems)
    return problems


def _unknown_trace(state, trace_id, refs, problems):
    blocking = {ref for ref in refs if state.gaps.get(ref, {}).get('blocks_closure') is True}
    if not blocking:
        problems.append(_problem('trace.unknown_gap', 'coverage_reconciliation.json',
            f'/traces/{trace_id}/gap_ids', 'A static_unknown terminal needs a real closure-blocking gap.'))
    for row in state.matrix:
        value = row.values
        if value['trace_ref'] != trace_id:
            continue
        if value['analysis_state'] != 'static_unknown' or value['result'] != 'unresolved':
            problems.append(_problem('matrix.unknown_terminal', 'coverage_matrix.csv',
                f"/{value['coverage_id']}/trace_ref",
                'A static_unknown trace cannot support a closed result; use static_unknown/unresolved.'))
        if not blocking.intersection(value['gap_ids']):
            problems.append(_problem('matrix.trace_gap_mismatch', 'coverage_matrix.csv',
                f"/{value['coverage_id']}/gap_ids", 'The row must cite its unknown trace closure gap.'))


def _gap_members(state, gap_id, gap, problems):
    affected = gap.get('affected_coverage_ids')
    pointer = f'/gaps/{gap_id}/affected_coverage_ids'
    if not _is_list(affected) or any(not isinstance(value, str) for value in affected):
        problems.append(_problem('gap.affected_type', 'coverage_reconciliation.json', pointer,
                                 'Affected coverage IDs must be an array of strings.', 'format'))
        return
    expected = {row.values['coverage_id'] for row in state.matrix if gap_id in row.values['gap_ids']}
    if set(affected) != expected:
        problems.append(_problem('gap.affected_mismatch', 'coverage_reconciliation.json', pointer,
            'Gap membership must match the matrix rows citing this gap.',
            declared_ids=affected, expected_ids=sorted(expected)))
