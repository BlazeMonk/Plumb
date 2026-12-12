"""Check candidate point documents and their declared coverage/control relationships."""

import json
import re
from collections import defaultdict
from pathlib import PurePosixPath

from plumb.kernel.static_audit_shared import (
    POINT_FILES, POINT_SECTIONS, REQUIRED_CHAIN_LINES, REQUIRED_POINT_FIELDS,
    AUTH_PRECONDITIONS, CONTROL_COVERAGE, _BASELINE_JOIN, _problem,
    _is_list, _identity_from_ref, _ref_in_baseline, normalize_auth_precondition,
)

def _validate_point_file_contract(point_id: str, prefix: str, texts: dict[str, str], document: dict):
    """Validate every submitted point document, including incomplete promotion files.

    Historical non-candidate rows may supply only ``point.json`` so a semantic checker can see
    a known sink.  Once an expert also submits a shared point file, however, that file must meet
    the full contract rather than receiving a less-defined refuted format.  Presentation-only
    drift is advisory only when the concise structured core already identifies the candidate.
    """
    problems = []
    presentation_advisory = 'advisory' if _has_core_point(document) else 'blocking'
    audit_path = f'{prefix}/audit_report.md'
    if audit_path in texts:
        headings = set(re.findall(r'^##\s+(.+?)\s*#*$', texts[audit_path], re.MULTILINE))
        for section in POINT_SECTIONS:
            if section not in headings:
                problems.append(_problem('point.audit_section', audit_path, '$',
                                         f'Missing point section {section!r}.', 'content',
                                         related_ids=[point_id],
                                         problem_severity=presentation_advisory))
    chain_path = f'{prefix}/chain.md'
    if chain_path in texts:
        missing_chain_fields = [
            field for field in REQUIRED_CHAIN_LINES if field not in texts[chain_path]]
        if missing_chain_fields:
            problems.append(_problem('point.chain_field', chain_path, '$',
                                     f'chain.md is missing required fields: {missing_chain_fields}.',
                                     'content', related_ids=[point_id],
                                     problem_severity=presentation_advisory))
        if 'reverse_trace' not in texts[chain_path]:
            problems.append(_problem('point.chain_reverse', chain_path, '$',
                                     'chain.md must contain an explicit reverse_trace object.',
                                     'content', related_ids=[point_id]))
    trigger_path = f'{prefix}/trigger.md'
    if trigger_path in texts:
        for field in ('trigger_style:', 'trigger_preconditions:',
                      'environment_requirements:', 'authorization_requirements:'):
            if field not in texts[trigger_path]:
                problems.append(_problem('point.trigger_field', trigger_path, '$',
                                         f'Missing trigger field {field!r}.', 'content',
                                         related_ids=[point_id]))
    return problems


def _validate_points(state, texts, artifact_paths):
    candidate_points = sorted({point for row in state.matrix for point in row.values['point_ids']
                               if row.values['result'] == 'candidate'})
    point_documents, point_paths, problems = {}, defaultdict(list), []
    for relative_path in artifact_paths:
        parts = PurePosixPath(relative_path).parts
        if len(parts) >= 3 and parts[0] == 'points':
            point_paths[parts[1]].append(relative_path)
    for point_id in candidate_points:
        document = _candidate_document(point_id, texts, problems)
        if document is None:
            continue
        point_documents[point_id] = document
        _point_identity(point_id, document, problems)
        _point_files(point_id, point_paths, texts, problems)
        _point_coverage(state, point_id, document, problems)
        _point_baselines(state, point_id, document, problems)
        _point_trace(state, point_id, document, problems)
        _point_controls(state, point_id, document, problems)
        problems.extend(_validate_point_file_contract(point_id, f'points/{point_id}', texts, document))
    _referenced_points(state, texts, point_documents, problems)
    state.points = point_documents
    return problems


def _candidate_document(point_id, texts, problems):
    prefix = f'points/{point_id}'
    point_relative = f'{prefix}/point.json'
    if point_relative not in texts:
        problems.append(_problem('point.missing', point_relative, '$',
                                 f'Candidate point {point_id!r} has no point.json.',
                                 'content', related_ids=[point_id]))
        return None
    try:
        document = json.loads(texts[point_relative])
    except json.JSONDecodeError as error:
        problems.append(_problem('point.parse', point_relative, '$', f'Invalid JSON: {error}',
                                 'format', related_ids=[point_id]))
        return None
    if not isinstance(document, dict):
        problems.append(_problem('point.type', point_relative, '$',
                                 'point.json must be an object.', 'format',
                                 related_ids=[point_id]))
        return None
    return document


def _point_identity(point_id, document, problems):
    point_relative = f'points/{point_id}/point.json'
    for field in REQUIRED_POINT_FIELDS:
        if field not in document:
            problems.append(_problem('point.field_missing', point_relative, f'/{field}',
                                     f'point.json is missing {field}.', 'content',
                                     related_ids=[point_id]))
    if document.get('point_id') != point_id:
        problems.append(_problem('point.id', point_relative, '/point_id',
                                 'Directory name and point_id differ.', 'format',
                                 related_ids=[point_id]))
    if document.get('coverage_status') != 'candidate' or document.get('state') != 'included':
        problems.append(_problem('point.status', point_relative, '/state',
                                 'Candidate matrix rows must map to an included candidate point.',
                                 'content', related_ids=[point_id]))


def _point_files(point_id, point_paths, texts, problems):
    prefix = f'points/{point_id}'
    for relative_path in POINT_FILES:
        if f'{prefix}/{relative_path}' not in texts:
            problems.append(_problem('point.file_missing', f'{prefix}/{relative_path}', '$',
                                     'Candidate point file must be delivered as readable text.', 'content',
                                     related_ids=[point_id]))
    request_files = [path for path in point_paths[point_id]
                      if re.fullmatch(r'request(_\d+)?\.burp', PurePosixPath(path).name)]
    if not request_files:
        problems.append(_problem('point.request_missing', f'{prefix}/request.burp', '$',
                                 'A candidate needs request.burp or numbered request_*.burp files.',
                                 'content', related_ids=[point_id]))


def _point_coverage(state, point_id, document, problems):
    point_relative = f'points/{point_id}/point.json'
    row_ids = [row.values['coverage_id'] for row in state.matrix
               if point_id in row.values['point_ids'] and row.values['result'] == 'candidate']
    declared_coverage = document.get('coverage_ids')
    if not _is_list(declared_coverage) or not all(isinstance(value, str) for value in declared_coverage):
        declared_coverage = []
        problems.append(_problem('point.coverage_type', point_relative, '/coverage_ids',
                                 'coverage_ids must be an array of strings.', 'format',
                                 related_ids=[point_id]))
    if sorted(declared_coverage) != sorted(row_ids):
        problems.append(_problem('point.coverage_mismatch', point_relative, '/coverage_ids',
                                 f'Declared {declared_coverage!r}; candidate rows are {sorted(row_ids)!r}.',
                                 'content', related_ids=[point_id]))


def _documented_baselines(value):
    """Return host-created ``(ref, role)`` pairs, plus malformed named refs.

    The current array form and the earlier named-object form are both legal. The role is
    derived from the object's true host-supplied key and is never accepted from an author
    field. The object's optional ``unmapped_reason`` is metadata, not a baseline ref.
    """
    pairs, malformed = [], []

    def clean_ref(ref):
        if not isinstance(ref, dict):
            return None
        # Any author-supplied spelling of the internal role marker is untrusted input.
        return {key: item for key, item in ref.items()
                if key != '_baseline_ref_name'}

    def valid_ref(ref):
        return (isinstance(ref, dict) and isinstance(ref.get('key'), str)
                and isinstance(ref.get('identifier'), str))

    if _is_list(value):
        for ref in value:
            cleaned = clean_ref(ref)
            if valid_ref(cleaned):
                pairs.append((cleaned, ''))
            else:
                malformed.append(ref)
        return pairs, malformed
    if not isinstance(value, dict):
        return pairs, malformed
    if {'key', 'identifier'} <= value.keys():
        return [(clean_ref(value), '')], malformed
    for name, ref in value.items():
        if name == 'unmapped_reason':
            continue
        cleaned = clean_ref(ref)
        if valid_ref(cleaned):
            pairs.append((cleaned, name))
        else:
            malformed.append(ref)
    return pairs, malformed


def _nonempty_str(value):
    return isinstance(value, str) and value.strip()


def _has_core_point(document):
    """Whether the concise structured candidate already identifies the leading facts.

    When this is true, redundant presentation labels can be advisory. When it is false,
    prose/template files remain blocking because they may be the only place carrying those facts.
    Empty strings are not concrete identifiers or locations and therefore do not make a core.
    """
    interface = document.get('interface')
    inputs = document.get('controlled_inputs')
    sink = document.get('sink')
    interface_ok = (isinstance(interface, dict)
                    and _nonempty_str(interface.get('method'))
                    and _nonempty_str(interface.get('path_or_symbol'))
                    and _nonempty_str(interface.get('location')))
    inputs_ok = (_is_list(inputs) and inputs
                 and all(isinstance(item, dict) and _nonempty_str(item.get('name'))
                         for item in inputs))
    sink_ok = (isinstance(sink, dict) and _nonempty_str(sink.get('location'))
               and _nonempty_str(sink.get('type')))
    if interface_ok and inputs_ok and sink_ok:
        return True
    method = document.get('method')
    if not isinstance(method, dict):
        method = document.get('route_bypass_method')
    scope_crossing = method.get('scope_crossing') if isinstance(method, dict) else None
    return (isinstance(method, dict)
            and _nonempty_str(method.get('method_id'))
            and _nonempty_str(method.get('request_transformation'))
            and isinstance(scope_crossing, dict)
            and _nonempty_str(scope_crossing.get('access_plane_scope'))
            and _nonempty_str(scope_crossing.get('protected_dispatch_scope')))


def _point_baselines(state, point_id, document, problems):
    point_relative = f'points/{point_id}/point.json'
    raw_baselines = document.get('baselines')
    # Frozen legacy contracts keep the original array-only provenance contract.  The named-object
    # form and extra-ref advisory projection are intentionally opt-in with the core profile.
    if not state.core_acceptance_profile and not _is_list(raw_baselines):
        raw_baselines = []
    documented_baselines, malformed_baselines = _documented_baselines(raw_baselines)
    baselines = [baseline for baseline, _ in documented_baselines]
    if malformed_baselines:
        problems.append(_problem('point.baseline_malformed', point_relative, '/baselines',
                                 'Named point baseline refs must be {key, identifier} objects.',
                                 'format', related_ids=[point_id]))
    if not baselines:
        problems.append(_problem('point.baselines', point_relative, '/baselines',
                                 'A candidate point must map to at least one accepted baseline.',
                                 'content', related_ids=[point_id]))
    else:
        row_identities = {_BASELINE_JOIN.format(key=row.values['baseline_key'],
                                                identifier=row.values['baseline_identifier'])
                          for row in state.matrix
                          if point_id in row.values['point_ids']}
        declared_identities = {_identity_from_ref(baseline) for baseline in baselines}
        if state.core_acceptance_profile:
            baseline_ok = (
                state.semantic_coverage
                or (None not in declared_identities and row_identities
                    and row_identities <= declared_identities))
        else:
            baseline_ok = (None not in declared_identities
                           and declared_identities == row_identities)
        if not baseline_ok:
            problems.append(_problem('point.baseline_mismatch', point_relative,
                                     '/baselines',
                                     f'Declared accepted identities do not cover matrix identities: '
                                     f'Declared {sorted(map(str, declared_identities))!r}; '
                                     f'matrix {sorted(row_identities)!r}.',
                                     'content', related_ids=[point_id]))
        unaccepted = [(baseline, role) for baseline, role in documented_baselines
                      if not _ref_in_baseline(baseline, state.baseline)]
        if not unaccepted:
            return
        accepted_interfaces = [
            baseline for baseline, _ in documented_baselines
            if _ref_in_baseline(baseline, state.baseline)
            and state.baseline.get(_identity_from_ref(baseline), {}).get('type') == 'interface_inventory'
        ]
        if accepted_interfaces:
            # Only a role generated from the true named-object key may drift. Authors cannot
            # promote an invalid ref by writing the internal marker into an array item.
            for baseline, role in unaccepted:
                if role == 'attack_surface_ref':
                    problems.append(_problem(
                        'point.baseline_extra', point_relative, '/baselines',
                        'Optional attack_surface_ref is not an accepted interface provenance.',
                        'content', related_ids=[point_id]))
                else:
                    problems.append(_problem(
                        'point.baseline_identity', point_relative, '/baselines',
                        f'Point baseline is not accepted: {baseline!r}.',
                        'content', related_ids=[point_id]))
            return
        for baseline, _ in unaccepted:
            problems.append(_problem('point.baseline_identity', point_relative,
                                     '/baselines',
                                     f'Point baseline is not accepted: {baseline!r}.',
                                     'content', related_ids=[point_id]))


def _point_trace(state, point_id, document, problems):
    point_relative = f'points/{point_id}/point.json'
    trace_ref = document.get('trace_ref')
    if not isinstance(trace_ref, str) or trace_ref not in state.traces:
        problems.append(_problem('point.trace_ref', point_relative, '/trace_ref',
                                 'Candidate point does not reference a reconciliation trace.',
                                 'content', related_ids=[point_id]))
    else:
        trace = state.traces[trace_ref]
        row_trace_refs = {row.values['trace_ref'] for row in state.matrix
                          if point_id in row.values['point_ids']}
        if trace_ref not in row_trace_refs and not state.semantic_coverage:
            problems.append(_problem('point.trace_mismatch', point_relative, '/trace_ref',
                                     'Point trace is not used by this candidate matrix row.',
                                     'content', related_ids=[point_id]))
        if trace.get('kind') != 'reverse_trace' or trace.get('stop_state') != 'entry':
            problems.append(_problem('point.reverse_trace', point_relative, '/trace_ref',
                                     'Candidate needs a reverse_trace ending in accepted entry.',
                                     'content', related_ids=[point_id]))


def _point_controls(state, point_id, document, problems):
    point_relative = f'points/{point_id}/point.json'
    if normalize_auth_precondition(document.get('auth_precondition')) not in AUTH_PRECONDITIONS:
        problems.append(_problem('point.auth_domain', point_relative, '/auth_precondition',
                                 'auth_precondition has an invalid domain.', 'format',
                                 related_ids=[point_id]))
    if document.get('blocking_control_coverage') not in CONTROL_COVERAGE:
        problems.append(_problem('point.control_coverage', point_relative,
                                 '/blocking_control_coverage',
                                 'blocking_control_coverage has an invalid domain.',
                                 'format', related_ids=[point_id]))
    controls = document.get('blocking_controls')
    if not _is_list(controls) or not all(isinstance(control, dict) for control in controls):
        controls = []
        problems.append(_problem('point.control_type', point_relative, '/blocking_controls',
                                 'blocking_controls must be an array of objects.', 'format',
                                 related_ids=[point_id]))
    elif not controls:
        absence_reason = document.get('blocking_controls_absence_reason')
        if state.core_acceptance_profile:
            if not isinstance(absence_reason, str) or not absence_reason.strip():
                problems.append(_problem('point.control_empty', point_relative,
                                         '/blocking_controls',
                                         'An empty control table needs a concrete nonempty absence reason.',
                                         'content', related_ids=[point_id]))
            auth_contradiction = (
                document.get('auth_precondition') in ('user', 'admin', 'internal')
                and document.get('blocking_control_coverage') == 'covered'
                and (not isinstance(absence_reason, str) or not absence_reason.strip()))
        else:
            # Frozen legacy contracts retain their former stricter contradiction semantics:
            # a covered authenticated candidate could not carry an empty control table merely
            # by adding prose.  The explanatory reason is new core-profile semantics.
            if not absence_reason:
                problems.append(_problem('point.control_empty', point_relative,
                                         '/blocking_controls',
                                         'An empty control table needs a concrete absence reason.',
                                         'content', related_ids=[point_id]))
            auth_contradiction = (
                document.get('auth_precondition') in ('user', 'admin', 'internal')
                and document.get('blocking_control_coverage') == 'covered')
        if auth_contradiction:
            problems.append(_problem('point.auth_control_contradiction', point_relative,
                                     '/blocking_controls',
                                     'user/admin/internal with covered controls cannot have an empty table without an absence reason.',
                                     'content', related_ids=[point_id]))
    _control_rows(point_id, point_relative, controls, problems)


def _control_rows(point_id, point_relative, controls, problems):
    control_ids = set()
    for control_index, control in enumerate(controls, 1):
        missing = [key for key in ('control_id', 'layer', 'location', 'control_mechanism',
                                   'enforcement_scope', 'blocker_state')
                   if not isinstance(control, dict) or not control.get(key)]
        if missing:
            problems.append(_problem('point.control_contract', point_relative,
                                     f'/blocking_controls/{control_index}',
                                     f'Control is missing concrete fields: {missing}.', 'content',
                                     related_ids=[point_id]))
        control_id = control.get('control_id')
        if not isinstance(control_id, str):
            problems.append(_problem('point.control_contract', point_relative,
                                     f'/blocking_controls/{control_index}',
                                     'control_id must be a string.', 'format', related_ids=[point_id]))
            continue
        if control_id in control_ids:
            problems.append(_problem('point.control_duplicate', point_relative,
                                     f'/blocking_controls/{control_index}',
                                     f'Duplicate control_id {control_id!r}.', 'format',
                                     related_ids=[point_id]))
        control_ids.add(control_id)
        if control.get('blocker_state') not in (
                'enforced', 'conditional', 'not_enforced', 'unclear'):
            problems.append(_problem('point.control_state', point_relative,
                                     f'/blocking_controls/{control_index}',
                                     'blocker_state has an invalid domain.', 'format',
                                     related_ids=[point_id]))


def _referenced_points(state, texts, point_documents, problems):
    referenced_points = sorted({point for row in state.matrix for point in row.values['point_ids']})
    for point_id in referenced_points:
        if point_id in point_documents:
            continue
        point_relative = f'points/{point_id}/point.json'
        if point_relative not in texts:
            continue
        try:
            document = json.loads(texts[point_relative])
        except json.JSONDecodeError:
            continue
        if isinstance(document, dict) and document.get('point_id') == point_id:
            point_documents[point_id] = document
            problems.extend(_validate_point_file_contract(point_id, f'points/{point_id}', texts, {}))
