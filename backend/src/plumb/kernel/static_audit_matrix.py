"""Parse the submitted coverage CSV and validate its per-row claims."""

import csv
import io
import json
from collections import defaultdict

from plumb.kernel.static_audit_shared import (
    ANALYSIS_STATES, RESULT_STATES, MATRIX_COLUMNS, JSON_MATRIX_FIELDS,
    _BASELINE_JOIN, _Row, _problem,
)

def _read_matrix(content: str):
    reader = csv.DictReader(io.StringIO(content, newline=''), strict=True)
    if reader.fieldnames != list(MATRIX_COLUMNS):
        return [], [_problem('matrix.header', 'coverage_matrix.csv', '$',
                             f'CSV header is {reader.fieldnames!r}; expected {list(MATRIX_COLUMNS)!r}.',
                             'format')]
    rows, problems = [], []
    for number, raw in enumerate(reader, 2):
        if None in raw or None in raw.values():
            problems.append(_problem('matrix.width', 'coverage_matrix.csv', f'line:{number}',
                                     'CSV row width does not match the header.', 'format'))
            continue
        values, row_problems = _row_values(raw, number)
        problems.extend(row_problems)
        rows.append(_Row(raw, values))
    return rows, problems


def _row_values(raw: dict, number: int):
    values = {key: value.strip() for key, value in raw.items()}
    problems = []
    for key in ('coverage_id', 'baseline_key', 'baseline_identifier', 'sub_item_id',
                'analysis_state', 'result', 'class_state', 'class_reason'):
        if not values[key]:
            problems.append(_problem('matrix.empty_field', 'coverage_matrix.csv',
                                     f'line:{number}/{key}', f'{key} is empty.', 'format'))
    for key in JSON_MATRIX_FIELDS:
        try:
            parsed = json.loads(values[key] or '[]')
        except json.JSONDecodeError as error:
            problems.append(_problem(f'matrix.{key}.json', 'coverage_matrix.csv',
                                     f'line:{number}/{key}', f'Invalid JSON array: {error}', 'format'))
            parsed = []
        if not isinstance(parsed, list) or not all(isinstance(item, str) for item in parsed):
            problems.append(_problem(f'matrix.{key}.array', 'coverage_matrix.csv',
                                     f'line:{number}/{key}', 'Field must be a JSON array of strings.',
                                     'format'))
            parsed = []
        values[key] = parsed
    return values, problems


def _validate_matrix(state):
    problems, counts, identities = [], defaultdict(int), set()
    for number, row in enumerate(state.matrix, 2):
        value = row.values
        identities.add(_matrix_identity(state, value, number, counts, problems))
        _matrix_states(value, number, problems)
        _matrix_trace(state, value, number, problems)
        _matrix_result(value, number, problems)
    state.matrix_identities.update(identities)
    return problems


def _matrix_identity(state, value, number, counts, problems):
    coverage_id = value['coverage_id']
    if coverage_id:
        counts[coverage_id] += 1
        if counts[coverage_id] > 1:
            problems.append(_problem('matrix.duplicate_coverage_id', 'coverage_matrix.csv',
                                     f'line:{number}', f'Duplicate coverage_id {coverage_id!r}.',
                                     'format'))
    identity = _BASELINE_JOIN.format(key=value['baseline_key'],
                                     identifier=value['baseline_identifier'])
    if identity not in state.baseline:
        problems.append(_problem('baseline.synthetic_identity', 'coverage_matrix.csv',
                                 f'line:{number}',
                                 f'Baseline identity {identity!r} is not host-assigned.',
                                 'content', identity=identity))
    return identity


def _matrix_states(value, number, problems):
    if value['analysis_state'] not in ANALYSIS_STATES:
        problems.append(_problem('matrix.analysis_state_domain', 'coverage_matrix.csv',
                                 f'line:{number}/analysis_state',
                                 'Must be one of ' + '|'.join(ANALYSIS_STATES) + '.',
                                 'format'))
    if value['result'] not in RESULT_STATES:
        problems.append(_problem('matrix.result_domain', 'coverage_matrix.csv',
                                 f'line:{number}/result',
                                 'Must be one of ' + '|'.join(RESULT_STATES) + '.',
                                 'format'))
    if value['analysis_state'] == 'not_analyzed' and value['result'] != 'unresolved':
        problems.append(_problem('matrix.not_analyzed_result', 'coverage_matrix.csv',
                                 f'line:{number}',
                                 'not_analyzed can only yield result=unresolved.', 'content'))
    if value['analysis_state'] == 'static_unknown' and value['result'] != 'unresolved':
        problems.append(_problem('matrix.unknown_result', 'coverage_matrix.csv', f'line:{number}',
                                 'static_unknown can only yield result=unresolved.',
                                 'content'))
    if value['analysis_state'] == 'analyzed' and value['result'] == 'unresolved':
        problems.append(_problem('matrix.unresolved_state', 'coverage_matrix.csv',
                                 f'line:{number}',
                                 'An unresolved result needs not_analyzed or static_unknown.',
                                 'content'))


def _matrix_trace(state, value, number, problems):
    if value['analysis_state'] in ('analyzed', 'static_unknown') and not value['trace_ref']:
        problems.append(_problem('matrix.trace_missing', 'coverage_matrix.csv',
                                 f'line:{number}/trace_ref',
                                 'Analyzed and static_unknown units must reference a real trace.', 'content'))
    if value['trace_ref'] and value['trace_ref'] not in state.traces:
        problems.append(_problem('matrix.trace_ref', 'coverage_matrix.csv',
                                 f'line:{number}/trace_ref',
                                 f'Referenced trace {value["trace_ref"]!r} does not exist.',
                                 'content'))
    if value['trace_ref'] in state.traces:
        trace = state.traces[value['trace_ref']]
        if value['analysis_state'] == 'analyzed' and not value['evidence_refs']:
            problems.append(_problem('matrix.evidence_missing', 'coverage_matrix.csv',
                                     f'line:{number}/evidence_refs',
                                     'An analyzed unit needs at least one evidence ref.',
                                     'content'))
        if value['result'] == 'candidate' and not state.semantic_coverage and (
                trace.get('kind') != 'reverse_trace'
                or trace.get('stop_state') != 'entry'):
            problems.append(_problem('matrix.candidate_trace_state',
                                     'coverage_matrix.csv', f'line:{number}/trace_ref',
                                     'Candidate rows need a reverse_trace accepted entry.',
                                     'content'))
        if value['result'] == 'unresolved' and value['analysis_state'] == 'static_unknown' \
                and trace.get('stop_state') != 'static_unknown':
            problems.append(_problem('matrix.unknown_trace_state',
                                     'coverage_matrix.csv', f'line:{number}/trace_ref',
                                     'static_unknown rows must trace to a static_unknown stop.',
                                     'content'))


def _matrix_result(value, number, problems):
    if value['result'] == 'candidate':
        if not value['point_ids']:
            problems.append(_problem('matrix.candidate_point_missing', 'coverage_matrix.csv',
                                     f'line:{number}/point_ids',
                                     'Candidate rows must map to point_ids.', 'content'))
        if value['analysis_state'] != 'analyzed':
            problems.append(_problem('matrix.candidate_state', 'coverage_matrix.csv',
                                     f'line:{number}',
                                     'Candidate rows must have analysis_state=analyzed.',
                                     'content'))
    if value['result'] == 'not_applicable' and value['class_reason'].lower() in (
            '', 'not analyzed', 'unknown', 'n/a'):
        problems.append(_problem('matrix.not_applicable_reason', 'coverage_matrix.csv',
                                 f'line:{number}/class_reason',
                                 'not_applicable needs a concrete implementation reason.',
                                 'content'))
    if value['result'] == 'unresolved' and not value['gap_ids']:
        problems.append(_problem('matrix.unresolved_gap', 'coverage_matrix.csv',
                                 f'line:{number}/gap_ids',
                                 'Unresolved rows must map to a concrete gap.', 'content'))
    if value['result'] in ('refuted', 'not_applicable'):
        lowered_reason = str(value['class_reason'] or '').lower()
        # Reachability is a trigger/authorization precondition, not substantive evidence that
        # this vulnerability class is absent. Keep the term list language-agnostic enough for
        # expert writing while avoiding bare broad words such as "internal" or "network".
        reachability_precondition = any(term in lowered_reason for term in (
            'same-host-only', 'same host only', 'same-host', 'same host only',
            'loopback-only', 'local-only', 'only 127.0.0.1', '127.0.0.1 only',
            'localhost-only', 'unix-only', 'unix socket only', 'unix socket binding',
            'unix_socket',
            'no external ingress', 'no external gateway', 'no gateway mapping',
            'internal-only', 'intranet-only', 'unreachable-by-default',
            '同主机', '默认回环', '回环', '本地-only', '本地 only',
            '内网-only', '内网 only', '无网关',
        ))
        if reachability_precondition:
            problems.append(_problem('matrix.reachability_as_refutation', 'coverage_matrix.csv',
                                     f'line:{number}/class_reason',
                                     'Reachability (same-host, loopback, local-only, Unix socket, '
                                     'no gateway, intranet-only, or similar) is a trigger or '
                                     'authorization precondition, not a negative vuln-class '
                                     'result. Keep any real source-to-sink candidate and record '
                                     'the precondition for downstream experts.',
                                     'content'))
        # Authentication and authorization are likewise delivery preconditions. A negative
        # result may not use 401/login/admin/CSRF wording as its substantive basis; routing
        # or chain bypass belongs to shared access-control fields and downstream experts.
        auth_precondition = any(term in lowered_reason for term in (
            'auth precondition', 'requires authentication', 'requires login',
            'login required', 'authenticated user', 'authenticated access',
            'admin only', 'administrator only', 'session required',
            'authorization required', 'requires authorization', '授权', '需授权', '需要授权', '授权前置',
            'csrf blocked', '401 unauthorized', 'all interfaces return 401',
            'no unauthenticated entry', 'not accessible without authentication', 'unpublished',
            'not published', '未发布',
            '需认证', '需要认证', '需要登录', '登录前提', '仅管理员', '管理员前置',
        ))
        if auth_precondition:
            problems.append(_problem('matrix.auth_as_refutation', 'coverage_matrix.csv',
                                     f'line:{number}/class_reason',
                                     'Authentication, login, CSRF, admin role, 401, or similar '
                                     'access-control semantics are auth/trigger preconditions, '
                                     'not a negative vuln-class result. Keep any real '
                                     'source-to-sink candidate and record the precondition for '
                                     'downstream experts.',
                                     'content'))
