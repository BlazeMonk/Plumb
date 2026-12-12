"""Validate trace, group and gap relationships in a submitted reconciliation."""

from plumb.kernel.static_audit_shared import (
    STATIC_AUDIT_SCHEMA, TRACE_KINDS, TRACE_STOP_STATES, _problem,
    _is_list, _ref_in_baseline, _identity_counts, _BASELINE_JOIN,
    _semantic_coverage, _coverage_unit_label,
)
from plumb.kernel.static_audit_trace_links import validate_trace_links
from collections import Counter
def _validate_reconciliation(state):
    document = state.reconciliation
    if document is None:
        return []
    problems = []
    if document.get('schema') != STATIC_AUDIT_SCHEMA:
        problems.append(_problem('reconciliation.schema', 'coverage_reconciliation.json', '/schema',
                                 f'Must equal {STATIC_AUDIT_SCHEMA!r}.', 'format'))
    traces = document.get('traces')
    gaps = document.get('gaps')
    groups = document.get('groups')
    summary = document.get('declared_summary')
    if not _is_list(traces):
        traces = []
        problems.append(_problem('reconciliation.traces', 'coverage_reconciliation.json',
                                 '/traces', 'traces must be an array.', 'format'))
    if not _is_list(gaps):
        gaps = []
        problems.append(_problem('reconciliation.gaps', 'coverage_reconciliation.json',
                                 '/gaps', 'gaps must be an array.', 'format'))
    if not _is_list(groups):
        groups = []
        problems.append(_problem('reconciliation.groups', 'coverage_reconciliation.json',
                                 '/groups', 'groups must be an array.', 'format'))
    if not isinstance(summary, dict):
        summary = {}
        problems.append(_problem('reconciliation.summary', 'coverage_reconciliation.json',
                                 '/declared_summary', 'declared_summary must be an object.',
                                 'format'))

    state.traces = _trace_map(traces, state, problems)
    state.groups = _group_map(groups, state, problems)
    state.gaps = _gap_map(gaps, state, problems)
    problems.extend(validate_trace_links(state))
    _reconciliation_counts(state, summary, problems)
    return problems


def _reconciliation_counts(state, summary, problems):
    rows_by_identity, rows_by_coverage, closed, analyzed, unresolved = _identity_counts(state)
    candidate_points = sorted({point for row in state.matrix
                               for point in row.values['point_ids']
                               if row.values['result'] == 'candidate'})
    actual = {
        'baseline_identity_count': len(state.coverage_baseline),
        'matrix_identity_count': len(rows_by_identity),
        'missing_identity_count': len(set(state.coverage_baseline) - set(rows_by_identity)),
        'synthetic_identity_count': len(set(rows_by_identity) - set(state.baseline)),
        'analyzed_identity_count': len(analyzed),
        'closed_identity_count': len(closed),
        'unresolved_row_count': len(unresolved),
        'candidate_point_count': len(candidate_points),
    }
    state.counts = actual
    for key, value in actual.items():
        if key not in summary:
            problems.append(_problem('reconciliation.summary_missing', 'coverage_reconciliation.json',
                                     f'/declared_summary/{key}', 'Required count is missing.',
                                     'content'))
        elif type(summary[key]) is not int or summary[key] != value:
            problems.append(_problem('reconciliation.summary_mismatch',
                                     'coverage_reconciliation.json', f'/declared_summary/{key}',
                                     f'Declared {summary[key]!r}; recomputed {value!r}.',
                                     'content', related_ids=[key]))

    missing = sorted(set(state.coverage_baseline) - set(rows_by_identity))
    for identity in missing[:20]:
        problems.append(_problem('baseline.missing_identity', 'coverage_matrix.csv', '$',
                                 f'Host baseline identity {identity!r} has no matrix row.',
                                 'content', identity=identity))
    if len(missing) > 20:
        problems.append(_problem('baseline.missing_identity_count', 'coverage_matrix.csv', '$',
                                 f'{len(missing) - 20} additional missing identities not listed.',
                                 'content', related_ids=sorted(missing)[20:]))


def _trace_map(traces, state, problems):
    result = {}
    for index, trace in enumerate(traces, 1):
        prefix = f'/traces/{index}'
        if not isinstance(trace, dict):
            problems.append(_problem('trace.type', 'coverage_reconciliation.json', prefix,
                                     'A trace must be an object.', 'format'))
            continue
        trace_id = trace.get('trace_id')
        if not isinstance(trace_id, str) or not trace_id:
            problems.append(_problem('trace.id', 'coverage_reconciliation.json', f'{prefix}/trace_id',
                                     'trace_id must be nonempty.', 'format'))
            continue
        if trace_id in result:
            problems.append(_problem('trace.duplicate', 'coverage_reconciliation.json', prefix,
                                     f'Duplicate trace_id {trace_id!r}.', 'format'))
            continue
        _trace_content(trace, prefix, state, problems)
        result[trace_id] = trace
    return result


def _trace_content(trace, prefix, state, problems):
    kind, stop = trace.get('kind'), trace.get('stop_state')
    if kind not in TRACE_KINDS:
        problems.append(_problem('trace.kind', 'coverage_reconciliation.json', f'{prefix}/kind',
                                 'kind must be reverse_trace or applicability_trace.',
                                 'format'))
    if stop not in TRACE_STOP_STATES:
        problems.append(_problem('trace.stop_state', 'coverage_reconciliation.json',
                                 f'{prefix}/stop_state', 'Invalid reverse-trace terminal state.',
                                 'format'))
    hops = trace.get('hops')
    if not _is_list(hops) or not hops:
        problems.append(_problem('trace.hops', 'coverage_reconciliation.json',
                                 f'{prefix}/hops', 'A trace needs at least one real hop.',
                                 'content'))
        hops = []
    for hop_index, hop in enumerate(hops, 1):
        if not isinstance(hop, dict) or not isinstance(hop.get('location'), str) or not hop.get('location') \
                or not isinstance(hop.get('action'), str) or not hop.get('action'):
            problems.append(_problem('trace.hop_contract', 'coverage_reconciliation.json',
                                     f'{prefix}/hops/{hop_index}',
                                     'Each hop needs a concrete location and action.', 'content'))
    _trace_entries(trace, prefix, state, problems)


def _trace_entries(trace, prefix, state, problems):
    stop = trace.get('stop_state')
    entries = trace.get('entry_refs')
    if not _is_list(entries):
        entries = []
        problems.append(_problem('trace.entries', 'coverage_reconciliation.json',
                                 f'{prefix}/entry_refs', 'entry_refs must be an array.',
                                 'format'))
    for entry in entries:
        if not _ref_in_baseline(entry, state.baseline):
            problems.append(_problem('trace.entry_identity', 'coverage_reconciliation.json',
                                     f'{prefix}/entry_refs',
                                     f'Trace termination is not an accepted baseline identity: {entry!r}.',
                                     'content'))
    if stop == 'entry' and not entries:
        problems.append(_problem('trace.entry_refs', 'coverage_reconciliation.json',
                                 f'{prefix}/entry_refs',
                                 'An entry trace must terminate in a baseline identity.',
                                 'content'))


def _group_map(groups, state, problems):
    result = {}
    rows_by_coverage = {row.values['coverage_id']: row for row in state.matrix}
    for index, group in enumerate(groups, 1):
        prefix = f'/groups/{index}'
        if not isinstance(group, dict):
            problems.append(_problem('group.type', 'coverage_reconciliation.json', prefix,
                                     'A group must be an object.', 'format'))
            continue
        group_id = group.get('group_id')
        if not isinstance(group_id, str) or not group_id:
            problems.append(_problem('group.id', 'coverage_reconciliation.json', f'{prefix}/group_id',
                                     'group_id must be nonempty.', 'format'))
            continue
        if group_id in result:
            problems.append(_problem('group.duplicate', 'coverage_reconciliation.json', prefix,
                                     f'Duplicate group_id {group_id!r}.', 'format'))
            continue
        members = _group_members(group, group_id, prefix, rows_by_coverage, state, problems)
        _group_bindings(group, group_id, members, prefix, problems)
        result[group_id] = group
    _group_rows(state, result, problems)
    return result


def _group_members(group, group_id, prefix, rows_by_coverage, state, problems):
    members = group.get('member_coverage_ids')
    if (not _is_list(members) or not members
            or any(not isinstance(value, str) for value in members)
            or any(value not in rows_by_coverage for value in members)):
        problems.append(_problem('group.members', 'coverage_reconciliation.json',
                                 f'{prefix}/member_coverage_ids',
                                 'Every group member must be a real matrix coverage_id string.',
                                 'content'))
        members = []
    expected = sorted(row.values['coverage_id'] for row in state.matrix
                      if row.values['group_id'] == group_id)
    if sorted(members) != expected:
        problems.append(_problem('group.member_mismatch', 'coverage_reconciliation.json',
                                 f'{prefix}/member_coverage_ids',
                                 f'Group membership is {sorted(members)!r}; declared matrix rows are {expected!r}.',
                                 'content', related_ids=[group_id]))
    trace_ref = group.get('trace_ref')
    if not isinstance(trace_ref, str) or trace_ref not in state.traces:
        problems.append(_problem('group.trace', 'coverage_reconciliation.json',
                                 f'{prefix}/trace_ref', 'Group trace_ref does not exist.',
                                 'content'))
    if not _is_list(group.get('equivalence_conditions')) or not group.get('equivalence_conditions'):
        problems.append(_problem('group.conditions', 'coverage_reconciliation.json',
                                 f'{prefix}/equivalence_conditions',
                                 'Shared conclusions need explicit equivalence conditions.',
                                 'content'))
    return members


def _group_bindings(group, group_id, members, prefix, problems):
    bindings = group.get('member_bindings')
    binding_ids = ()
    if isinstance(bindings, dict):
        binding_ids = tuple(bindings)
    elif _is_list(bindings):
        binding_ids = tuple(item.get('coverage_id') for item in bindings
                            if isinstance(item, dict) and isinstance(item.get('coverage_id'), str))
    else:
        problems.append(_problem('group.bindings', 'coverage_reconciliation.json',
                                 f'{prefix}/member_bindings',
                                 'Groups need one binding per member.', 'content'))
    if tuple(sorted(binding_ids)) != tuple(sorted(set(members))):
        # A singleton has no other row from which its result can be inherited. Multi-member
        # defects stay blocking because silent member propagation can falsify member results.
        severity = 'advisory' if len(set(members)) <= 1 else 'blocking'
        problems.append(_problem('group.binding_mismatch', 'coverage_reconciliation.json',
                                 f'{prefix}/member_bindings',
                                 'Member bindings must cover exactly the declared members.',
                                 'content', related_ids=[group_id],
                                 problem_severity=severity))


def _group_rows(state, result, problems):
    for row in state.matrix:
        if row.values['group_id'] and row.values['group_id'] not in result:
            problems.append(_problem('group.row_group_missing', 'coverage_matrix.csv',
                                     f"/{row.values['coverage_id']}/group_id",
                                     'Matrix group_id has no group object.', 'content'))
        if row.values['group_id'] and not row.values['trace_ref']:
            problems.append(_problem('group.trace_ref_missing', 'coverage_matrix.csv',
                                     f"/{row.values['coverage_id']}/trace_ref",
                                     'Grouped matrix rows must reference the group trace.',
                                     'content'))
        if row.values['group_id'] in result:
            group_trace = result[row.values['group_id']].get('trace_ref')
            if row.values['trace_ref'] != group_trace:
                problems.append(_problem('group.row_trace_mismatch', 'coverage_matrix.csv',
                                         f"/{row.values['coverage_id']}/trace_ref",
                                         f'Matrix row must use its group trace {group_trace!r}.',
                                         'content'))


def _gap_map(gaps, state, problems):
    result = {}
    for index, gap in enumerate(gaps, 1):
        prefix = f'/gaps/{index}'
        if not isinstance(gap, dict):
            problems.append(_problem('gap.type', 'coverage_reconciliation.json', prefix,
                                     'A gap must be an object.', 'format'))
            continue
        gap_id = gap.get('gap_id')
        if not isinstance(gap_id, str) or not gap_id:
            problems.append(_problem('gap.id', 'coverage_reconciliation.json', f'{prefix}/gap_id',
                                     'gap_id must be nonempty.', 'format'))
            continue
        if gap_id in result:
            problems.append(_problem('gap.duplicate', 'coverage_reconciliation.json', prefix,
                                     f'Duplicate gap_id {gap_id!r}.', 'format'))
            continue
        for key in ('kind', 'reason', 'next_action', 'owner'):
            if not isinstance(gap.get(key), str) or not gap.get(key):
                problems.append(_problem('gap.field', 'coverage_reconciliation.json',
                                         f'{prefix}/{key}', f'{key} must be nonempty.', 'content'))
        affected = gap.get('affected_coverage_ids')
        if not _is_list(affected):
            affected = []
            problems.append(_problem('gap.affected', 'coverage_reconciliation.json',
                                     f'{prefix}/affected_coverage_ids',
                                     'affected_coverage_ids must be an array.', 'format'))
        result[gap_id] = gap
    _gap_rows(state, result, problems)
    return result


def _gap_rows(state, result, problems):
    for row in state.matrix:
        if row.values['result'] == 'unresolved' and not row.values['gap_ids']:
            problems.append(_problem('gap.row_missing', 'coverage_matrix.csv',
                                     f"/{row.values['coverage_id']}/gap_ids",
                                     'Unresolved rows need a concrete gap_id.', 'content'))
        for gap_id in row.values['gap_ids']:
            if gap_id not in result:
                problems.append(_problem('gap.row_ref', 'coverage_matrix.csv',
                                         f"/{row.values['coverage_id']}/gap_ids",
                                         f'Referenced gap {gap_id!r} does not exist.', 'content'))
                continue
            if row.values['result'] == 'unresolved' and result[gap_id].get('blocks_closure') is not True:
                problems.append(_problem('gap.not_blocking', 'coverage_matrix.csv',
                                         f"/{row.values['coverage_id']}/gap_ids",
                                         'An unresolved row cannot reference a non-blocking gap.',
                                         'content'))


def _semantic_unit_problems(state, config):
    policy = config.get('coverage_policy', {})
    if not _semantic_coverage(policy):
        return []
    unit = policy.get('unit')
    code = 'method_family' if unit == 'method_family' else 'semantic_unit'
    label = _coverage_unit_label(unit)
    expected = list(policy.get('required_sub_item_ids', ()))
    observed = Counter(row.values.get('sub_item_id', '') for row in state.matrix)
    problems = []
    if len(state.matrix) != len(expected):
        problems.append(_problem(f'matrix.{code}_row_count', 'coverage_matrix.csv', '$',
                                  f'{label} coverage requires exactly {len(expected)} rows; '
                                  f'the matrix contains {len(state.matrix)}.',
                                  'content'))
    for identifier in expected:
        if observed.get(identifier, 0) == 0:
            problems.append(_problem(f'matrix.{code}_missing', 'coverage_matrix.csv', '$',
                                      f'Required {label.lower()} {identifier!r} has no matrix row.',
                                      'content', identifier=identifier))
        elif observed[identifier] > 1:
            problems.append(_problem(f'matrix.{code}_duplicate', 'coverage_matrix.csv', '$',
                                      f'Required {label.lower()} {identifier!r} is delivered more than once.',
                                      'content', identifier=identifier))
    for identifier in sorted(set(observed) - set(expected)):
        unknown_code = 'blank' if not identifier else 'unknown'
        problems.append(_problem(f'matrix.{code}_{unknown_code}', 'coverage_matrix.csv', '$',
                                  f'Unknown {label.lower()} {identifier!r} cannot replace a required unit.',
                                  'content', identifier=identifier))
    if config.get('provenance_anchor_role') != 'provenance_only':
        problems.append(_problem('matrix.provenance_role_missing', 'analysis_report.md', '$',
                                 f'{label} coverage must declare a provenance-only anchor.',
                                 'content'))
    if not config.get('assigned_baseline_identities'):
        problems.append(_problem('matrix.provenance_anchor_missing', 'analysis_report.md', '$',
                                 f'{label} coverage must bind one accepted provenance anchor.',
                                 'content'))
    anchors = config.get('assigned_baseline_identities') or ()
    if len(anchors) == 1:
        anchor = _BASELINE_JOIN.format(
            key=anchors[0].get('key'), identifier=anchors[0].get('identifier'))
        for index, row in enumerate(state.matrix, 1):
            identity = _BASELINE_JOIN.format(
                key=row.values['baseline_key'], identifier=row.values['baseline_identifier'])
            if identity != anchor and row.values.get('sub_item_id') in expected:
                problems.append(_problem(
                    f'matrix.{code}_anchor_mismatch', 'coverage_matrix.csv',
                    f"/{row.values['coverage_id']}/baseline_identifier",
                    f'{label} matrix rows must use the frozen provenance-only anchor; '
                    'real witness identities belong to trace/point evidence.',
                    'content', identity=identity))
    return problems


def _method_family_problems(state, config):
    return _semantic_unit_problems(state, config)
