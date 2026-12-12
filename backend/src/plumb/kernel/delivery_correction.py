"""Let the author correct delivery references without spending a research round."""

from copy import deepcopy
from collections import Counter
import json
import re
from fnmatch import fnmatchcase
from pathlib import PurePosixPath

from dataclasses import replace
from plumb.kernel.format_recovery import FORMATS, MAX_REPAIRS, record_format_failure
from plumb.kernel.gates import BLOCKED, GateOutcome
from plumb.kernel.evidence_correction import citation_inventory, evidence_diagnostics, citation_correction_problem
from plumb.kernel.external_input_correction import request_diagnostics, request_correction_problem
from plumb.kernel.wait_protocol_correction import mixed_wait_diagnostics
from plumb.kernel.delivery_identity import (
    COVERAGE_SET_MISMATCH, GOAL_COVERAGE_PATH, coverage_identity_repairable,
    coverage_correction_problem, coverage_set_diagnostics,
)

IDENTITY_FIELD = re.compile(
    r'\$(?:\.work_order_id|\.goal_coverage(?:\[\d+\]\.criterion_id)?|'
    r'\.exit_gate_coverage\[\d+\]\.(?:gate_id|item_id|artifact_paths))$')


def acceptance_diagnostics(output, session, message):
    if diagnostics := coverage_set_diagnostics(output, session, message):
        return diagnostics
    return ({'path': '$.goal_coverage', 'code': 'coverage_content_missing', 'message': message},)


def identity_diagnostics(work, output, diagnostics):
    if work.exit_review_for or not isinstance(output, dict) or not output.get('goal_coverage'):
        return ()
    if not diagnostics or not all(IDENTITY_FIELD.fullmatch(row['path']) for row in diagnostics):
        return ()
    coverage_rows = [row for row in diagnostics if row.get('path') == GOAL_COVERAGE_PATH]
    if len(coverage_rows) != 1:
        return tuple(row for row in diagnostics
                     if row.get('path') != GOAL_COVERAGE_PATH
                     and row.get('code') != 'coverage_content_missing')
    return diagnostics if coverage_rows[0].get('code') == COVERAGE_SET_MISMATCH else diagnostics


def _is_restoration_location_contract(contract):
    """Recognize the minimal code-restoration location handoff contract."""
    return any(
        isinstance(pattern, str) and pattern.startswith('restored_code/')
        and pattern.endswith('/location.json')
        for pattern in contract.get('required_paths', ())
    )


def artifact_inventory(store, session):
    identity = session.logical_delivery_id or session.session_id
    return [{key: row[key] for key in ('artifact_ref', 'session_id', 'logical_delivery_id')}
            | {'relative_path': row['submission']['relative_path']}
            for _, row, _ in store._repo.list_collection('artifact_staging', task_id=session.task_id)
            if row['work_order_id'] == session.work_order_id and row['logical_delivery_id'] == identity
            and row['status'] == 'staged']


def artifact_diagnostics(store, session, output, artifacts, artifact_problem, work=None):
    errors = _staging_diagnostics(store, session, output, artifact_problem) if artifact_problem else ()
    if artifact_problem and not errors:
        return ()
    if work is not None and _is_restoration_location_contract(work.artifact_contract):
        # A restoration delivery is anchored by its immutable staged location.json.
        # Exit-gate rows may describe representative files in the restored tree, but
        # those files are handoff evidence behind source_root_abs, not individually
        # staged controller artifacts. Never let such informational paths block the
        # minimal location.json acceptance contract.
        return errors
    if work is not None and not (work.expert_exit_gate or {}).get('items'):
        from plumb.kernel.expert_policy import _deployment_business_contract, _machine_only_infra_contract

        if _machine_only_infra_contract(work) or _deployment_business_contract(work):
            # L0 machine-gated infra experts have work.expert_exit_gate cleared by bind_exit_gate;
            # check_exit_gate ignores exit_gate_coverage, so unused artifact_paths must not trigger
            # author correction loops.
            return errors
    names = {row['relative_path'] for row in artifacts}
    if artifact_problem and errors:
        # Receipt conflicts do not hide the paths that are already knowable from this selection.
        names.update(row['relative_path'] for row in artifact_inventory(store, session)
                     if row['artifact_ref'] in output.get('artifact_refs', []))
        names.update(row['relative_path'] for row in output.get('artifacts', []))
    available_names = set(names)
    if any(row['code'] == 'staging_reference' for row in errors):
        available_names.update(row['relative_path'] for row in artifact_inventory(store, session))
    return errors + tuple({'path': f'$.exit_gate_coverage[{index}].artifact_paths',
                  'code': 'artifact_path', 'invalid': invalid, 'available': sorted(available_names),
                  'message': 'Select only collected relative paths; never invent a file.'}
                 for index, row in enumerate(output.get('exit_gate_coverage', []))
                 if (invalid := [path for path in row['artifact_paths'] if path not in names]))


def _staging_diagnostics(store, session, output, message):
    available = artifact_inventory(store, session)
    refs = {row['artifact_ref'] for row in available}
    inline_paths = [row['relative_path'] for row in output.get('artifacts', [])]
    if len(inline_paths) != len(set(inline_paths)):
        return ()  # Receipt choices cannot rewrite duplicate inline document content.
    if refs and any(ref not in refs for ref in output.get('artifact_refs', [])):
        if not any(row['relative_path'] not in inline_paths for row in available):
            return ()  # No receipt choice can resolve this unknown ID without replacing inline content.
        return ({'path': '$.artifact_refs', 'code': 'staging_reference',
                 'message': message, 'available': available},)
    if message not in ('Delivery artifact paths must be unique.',
                        'Delivery artifact_refs must not repeat a staging ID.'):
        return ()
    return _artifact_path_diagnostics(output, available)


def staged_descriptor_repair_state(evidence, state):
    """Convert a stale descriptor/receipt conflict into a safe empty-artifacts patch.

    Older pending states told the author to remove ``artifact_refs`` when an inline
    ``staged:out/...`` descriptor duplicated a staged receipt. That advice would leave the
    descriptor as though it were real artifact content. If the append-only original contains
    only descriptors and already has one unique selected receipt per affected path, rewrite the
    correction to remove ``$.artifacts``; ``artifact_refs`` stays unchanged and continues to
    supply the real immutable documents.
    """
    if (state.get('mode') != 'author_correction' or
            state.get('correction_fields') != ['$.artifact_refs'] or
            not isinstance(state.get('artifact_choices'), list) or not state['artifact_choices']):
        return None
    groups = state['artifact_choices']
    if any(group.get('select_count') != 0 or len(group.get('artifact_refs') or ()) != 1
           for group in groups):
        return None
    try:
        source = state.get('correction_source_ref')
        if not source:
            source = state['source_session_id'] + '-correction-source'
        if not evidence.exists(state['task_id'], source):
            source = state['source_session_id'] + '-final'
        original = json.loads(evidence.read_bytes(
            state['task_id'], source).decode('utf-8'))
    except (OSError, UnicodeError, json.JSONDecodeError, TypeError, ValueError):
        return None
    if not isinstance(original, dict) or not isinstance(original.get('artifacts'), list):
        return None
    selected = original.get('artifact_refs')
    if not isinstance(selected, list) or not all(isinstance(reference, str)
                                                for reference in selected):
        return None
    # The safe state repair is a full-array replacement. It is only valid when every
    # append-only inline artifact row is a descriptor already covered by a selected
    # staged receipt. Any substantive inline row, malformed row, duplicate path, or
    # extra uncategorized row must stay with the ordinary bounded correction.
    if len(original['artifacts']) != len(groups):
        return None
    descriptors, required = [], []
    for group in groups:
        reference = group['artifact_refs'][0]
        if reference not in selected:
            return None
        matches = [row for row in original['artifacts']
                   if isinstance(row, dict) and row.get('relative_path') == group['relative_path']]
        if len(matches) != 1 or not _is_staged_inline_descriptor(matches[0]):
            return None
        descriptors.append(matches[0])
        required.append(reference)
    if len(descriptors) != len(groups) or {row.get('relative_path') for row in descriptors} != {
                group['relative_path'] for group in groups}:
        return None
    if not required or len(required) != len(set(required)) or sorted(required) != sorted(selected):
        return None
    return {**state, 'correction_fields': ['$.artifacts'], 'artifact_choices': None,
            'artifact_placeholder_removals': {'$.artifacts': []},
            'diagnostics': [{
                'path': '$.artifacts', 'code': 'staged_inline_descriptor_conflict',
                'choices': groups,
                'message': 'Staged receipt descriptors must be removed from artifacts; '
                           'the selected immutable artifact_refs remain unchanged.',
            }],
            'reason': 'Author must remove staged receipt descriptors from $.artifacts while '
                      'retaining the already selected artifact_refs.'}


def normalize_staged_inline_descriptors(store, session, result):
    """Discard only receipt descriptors already selected as immutable staged artifacts.

    A model may describe a staged file with ``content: "staged:out/file;bytes=...;sha256=..."``.
    Without this boundary normalization the wire reaches semantic review with two competing
    documents for the same path: the descriptor as an inline artifact and the real staged
    artifact behind ``artifact_refs``. The normalization requires an exact matching relative
    path and a selected staged receipt for that path. Substantive inline document text and
    receipts with duplicate paths remain untouched.
    """
    if (store is None or result.stop_reason or result.output_error
            or not isinstance(result.output, dict) or not result.output):
        return result
    output = result.output
    references = output.get('artifact_refs')
    rows = output.get('artifacts')
    if (session.delivery_contract_version < 2
            or not isinstance(references, list) or not references
            or not isinstance(rows, list) or not rows):
        return result

    available = artifact_inventory(store, session)
    by_reference = {row['artifact_ref']: row['relative_path'] for row in available}
    selected_paths = set()
    for reference in references:
        if not isinstance(reference, str) or reference not in by_reference:
            return result
        selected_paths.add(by_reference[reference])

    retained = []
    removed = False
    for row in rows:
        if (isinstance(row, dict) and isinstance(row.get('relative_path'), str)
                and row.get('relative_path') in selected_paths
                and _is_staged_inline_descriptor(row)):
            removed = True
            continue
        retained.append(row)
    if not removed:
        return result
    return replace(result, output={**output, 'artifacts': retained})


def _is_staged_inline_descriptor(row):
    content = row.get('content')
    if not isinstance(content, str):
        return False
    fields = content.split(';')
    descriptor = 'staged:out/' + row['relative_path']
    if fields[0] != descriptor:
        return False
    # A descriptor carries only the exact file identity and optional host receipt metadata.
    return all(re.fullmatch(r'(?:bytes=\d+|sha256=[0-9a-fA-F]{64})', field)
               for field in fields[1:])


def _artifact_path_diagnostics(output, available):
    by_ref = {row['artifact_ref']: row['relative_path'] for row in available}
    selected = output.get('artifact_refs', [])
    if not selected or any(ref not in by_ref for ref in selected):
        return ()
    inline_paths = [PurePosixPath(row['relative_path']) for row in output.get('artifacts', [])]
    if any(path.parts and path.parts[0].startswith(('out-', 'work-')) for path in inline_paths):
        # Reference selection cannot rewrite session-rooted inline paths, including
        # an original author's prefix retained across a preceding syntax repair.
        return ()
    inline = Counter(str(path) for path in inline_paths)
    if any(count > 1 for count in inline.values()):
        return ()  # Reference selection cannot repair duplicate inline document content.
    groups = {}
    for ref in selected:
        groups.setdefault(by_ref[ref], []).append(ref)
    if not any(len(refs) > 1 or path in inline for path, refs in groups.items()):
        return ()
    choices = [{'relative_path': path, 'artifact_refs': list(dict.fromkeys(refs)),
                'select_count': 0 if path in inline else 1} for path, refs in groups.items()]
    return ({'path': '$.artifact_refs', 'code': 'staging_path_conflict', 'choices': choices,
             'message': 'Select exactly select_count existing refs per path; retain every other '
                        'selected path. No revision is selected automatically.'},)


def correction_outcome(store, evidence, work, session, result, diagnostics=(), *,
                       artifacts=(), artifact_problem=None, raw_output=None):
    if work.exit_review_for or not isinstance(result.output, dict) or not result.output:
        return None
    names = [row['relative_path'] for row in artifacts]
    missing_files = any(not any(fnmatchcase(name, pattern) for name in names)
                        for pattern in work.artifact_contract.get('required_paths', ()))
    collection_rows = [row for row in diagnostics if row.get('code') == COVERAGE_SET_MISMATCH]
    if collection_rows and not all(coverage_identity_repairable(row) for row in collection_rows):
        return GateOutcome(
            BLOCKED,
            'protocol_contract_mismatch: goal_coverage set cannot be repaired by identity-only '
            'field replacement without dropping, merging or inventing an assessment. '
            + json.dumps(collection_rows, ensure_ascii=False),
            checks=tuple(collection_rows), protocol_rejected=True)
    errors = (identity_diagnostics(work, result.output, diagnostics) if diagnostics else
              artifact_diagnostics(store, session, result.output, artifacts, artifact_problem,
                                    work=work))
    if diagnostics and not errors:
        return None
    baseline = result.output if raw_output is None else raw_output
    mixed_waits = mixed_wait_diagnostics(baseline)
    if mixed_waits:
        return GateOutcome(BLOCKED, mixed_waits[0]['message'], checks=mixed_waits,
                           protocol_rejected=True, format_state='content_rejected')
    requests = request_diagnostics(work, session, baseline)
    if not diagnostics and not artifact_problem and not requests and (not artifacts or missing_files):
        return None
    if diagnostics:
        errors += _staging_diagnostics(store, session, result.output,
            'Select a staged artifact from this author and logical delivery.')
    previous = store._repo.load(FORMATS, session.logical_delivery_id or session.session_id)
    available = (previous[0]['citation_inventory'] if previous and 'citation_inventory' in previous[0]
                 else citation_inventory(evidence, session, result.output, artifacts, store=store, work=work))
    # Independent reference errors are already knowable before an earlier identity or
    # staging gate is repaired; hiding them would spend one repair call per gate.
    if errors or not artifact_problem:
        errors += requests
        errors += evidence_diagnostics(evidence, work, session, result.output, artifacts, available=available)
    if not errors or any(row['code'] == 'missing_evidence_reference' and not row['available'] for row in errors):
        return None
    return _record_correction(store, evidence, session, result, errors, available, baseline)


def _record_correction(store, evidence, session, result, errors, available, baseline):
    state = record_format_failure(store, evidence, session, result, errors)
    current, revision = store._repo.load(FORMATS, state['logical_delivery_id'])
    current = _local_selection_state(store, evidence, session, current, result, baseline, errors)
    if current.get('mode') != 'author_correction':
        reference = session.session_id + '-correction-source'
        evidence.put(session.task_id, reference, json.dumps(baseline, ensure_ascii=False).encode(),
                     kind='author_correction_source')
        current = {**current, 'correction_source_ref': reference}
    fields = list(dict.fromkeys([*current.get('correction_fields', []),
                                 *(row['path'] for row in errors)]))
    if any(row.get('code') == COVERAGE_SET_MISMATCH and coverage_identity_repairable(row)
           for row in errors):
        # A coverage-set mismatch never produces a correct result by repeatedly renaming one
        # candidate row. Identity paths collapse to the complete frozen array; independently
        # diagnosed citation fields remain bounded and cannot smuggle in claim changes.
        fields = [GOAL_COVERAGE_PATH
                  if path == GOAL_COVERAGE_PATH
                     or (path.startswith('$.goal_coverage[') and path.endswith('.criterion_id'))
                  else path for path in fields]
    choices = {**{row['path']: row['available'] for row in errors
                  if row['code'] == 'missing_evidence_reference'}, **current.get('citation_choices', {})}
    # Path groups and exact receipt inventories are different contracts. Keep the old
    # list/None state untouched, including corrections that predate receipt enumeration.
    reference_choices = {
        **{row['path']: sorted({entry['artifact_ref'] for entry in row['available']})
           for row in errors if row['code'] == 'staging_reference'},
        **current.get('artifact_reference_choices', {}),
    }
    requests = {**{row['path']: row['retained'] for row in errors
                   if row['code'] in ('external_input_met_association', 'runtime_prerequisite_met_association')},
                **current.get('request_choices', {})}
    artifact_choices = current.get('artifact_choices')
    if artifact_choices is None:
        artifact_choices = next((row['choices'] for row in errors if row['code'] == 'staging_path_conflict'), None)
    exhausted = current['format_revision'] >= MAX_REPAIRS
    reason = ('protocol_blocked: author delivery correction limit reached' if exhausted
              else 'Author must correct delivery references: ' + json.dumps(list(errors), ensure_ascii=False))
    state = {**current, 'mode': 'author_correction', 'correction_fields': fields,
             'citation_choices': choices, 'citation_inventory': available,
             'request_choices': requests, 'artifact_choices': artifact_choices,
             'artifact_reference_choices': reference_choices,
             'state': 'exhausted' if exhausted else 'pending', 'reason': reason}
    store._repo.save(FORMATS, state['logical_delivery_id'], state, revision)
    return GateOutcome(BLOCKED, reason, checks=tuple(errors), format_state=state['state'])


def _local_selection_state(store, evidence, session, state, result, baseline, errors):
    from plumb.kernel.artifact_selection import selection_contract, narrow_resolved_choices

    previous = state.get('artifact_selection')
    if previous is None and state.get('mode') == 'author_correction':
        return state  # Existing in-flight corrections keep their frozen wire contract.
    inventory = ([{'artifact_ref': ref, 'relative_path': path} for ref, path in previous['paths'].items()]
                 if previous is not None else artifact_inventory(store, session))
    contract = selection_contract(baseline, inventory, errors)
    if previous is not None:
        if previous['sequence']:
            contract = {**contract, **{key: previous[key] for key in ('sequence', 'fixed', 'choices')}}
        contract['path_choices'] = {**contract['path_choices'], **previous['path_choices']}
        provenance = result.submission_provenance
        if provenance and provenance.get('patch_ref'):
            # Only a composed, content-valid patch reaches this later diagnostic boundary.
            patch = json.loads(evidence.read_bytes(session.task_id, provenance['patch_ref']))
            contract = narrow_resolved_choices(contract, patch)
    return {**state, 'artifact_selection': contract, 'local_citation_selection': True}


def correction_content_problem(original, candidate, fields, citation_choices=None, request_choices=None,
                               artifact_choices=None, artifact_reference_choices=None,
                               artifact_placeholder_removals=None,
                               wait_classification=None, classification_provenance=None,
                               artifact_selection=None, local_citation_selection=False):
    if not isinstance(original, dict) or not isinstance(candidate, dict):
        return 'Author correction requires the original structured delivery.'
    if wait_classification:
        from plumb.kernel.wait_classification_patch import classification_content_problem

        return classification_content_problem(original, candidate, wait_classification, classification_provenance)
    before, after = deepcopy(original), deepcopy(candidate)
    for path in fields:
        _mask_field(before, path)
        _mask_field(after, path)
    if before != after:
        return 'Author correction changed content outside the named protocol fields; original claims remain unaccepted.'
    if '$.goal_coverage' in fields:
        if (problem := coverage_correction_problem(original, candidate, fields)):
            return problem
    from plumb.kernel.artifact_selection import content_problem

    return (citation_correction_problem(original, candidate, citation_choices or {},
                                       unique_selections=local_citation_selection)
            or request_correction_problem(original, candidate, request_choices or {})
            or content_problem(candidate, artifact_selection)
            or artifact_reference_correction_problem(candidate, artifact_reference_choices or {})
            or artifact_correction_problem(candidate, artifact_choices)
            or artifact_placeholder_removal_problem(original, candidate,
                                                    artifact_placeholder_removals or {}))


def artifact_placeholder_removal_problem(original, candidate, removals):
    for path, expected in removals.items():
        if not path.startswith('$.') or '.' in path[2:]:
            return f'Unsupported artifact descriptor correction path: {path}'
        key = path[2:]
        if candidate.get(key) != expected:
            return f'{path} must be exactly {json.dumps(expected, ensure_ascii=False)}.'
        if original.get('artifact_refs') != candidate.get('artifact_refs'):
            return '$.artifact_refs must remain unchanged when removing staged descriptors.'
    return None


def artifact_reference_correction_problem(candidate, choices):
    if '$.artifact_refs' not in choices:
        return None
    selected = candidate.get('artifact_refs')
    if not isinstance(selected, list) or not all(isinstance(ref, str) for ref in selected):
        return '$.artifact_refs must remain an array of opaque staging IDs from the supplied inventory.'
    if len(selected) != len(set(selected)) or any(ref != ref.strip() for ref in selected):
        return '$.artifact_refs must use unique opaque IDs copied exactly from the supplied inventory.'
    allowed = set(choices['$.artifact_refs'])
    unknown = [ref for ref in selected if ref not in allowed]
    if unknown:
        return ('$.artifact_refs contains IDs outside the frozen staging inventory: '
                + ', '.join(unknown))
    return None


def artifact_correction_problem(candidate, choices):
    if choices is None:
        return None
    selected = candidate.get('artifact_refs', [])
    allowed = {ref for group in choices for ref in group['artifact_refs']}
    if any(ref not in allowed for ref in selected):
        return 'Author correction must select artifact refs from the frozen path choices.'
    if any(group['select_count'] and not any(ref in selected for ref in group['artifact_refs'])
           for group in choices):
        return 'Author correction cannot remove an originally selected artifact path.'
    # Unresolved duplicates still reach the original uniqueness gate and bounded retry;
    # content preservation rejects new choices or dropped paths, not an unchanged mistake.
    return None


def _mask_field(value, path):
    parts = re.findall(r'\.([^\.\[]+)|\[(\d+)\]', path[1:])
    for key, index in parts[:-1]:
        if index:
            if not isinstance(value, list) or int(index) >= len(value):
                return
            value = value[int(index)]
        else:
            if not isinstance(value, dict) or key not in value:
                return
            value = value[key]
    key, index = parts[-1]
    if index:
        if isinstance(value, list) and int(index) < len(value):
            value[int(index)] = None
    elif isinstance(value, dict):
        value[key] = None


def correction_prompt(store, session, state, payload):
    if state.get('wait_classification'):
        from plumb.kernel.wait_classification_patch import classification_prompt

        return classification_prompt(state, payload)
    selection = state.get('artifact_selection')
    inventory = ([{'artifact_ref': ref, 'relative_path': path} for ref, path in selection['paths'].items()]
                 if selection is not None else artifact_inventory(store, session))
    payload = {**payload, 'mode': 'author_correction',
               'editable_fields': state['correction_fields'],
               'citation_choices': state.get('citation_choices', {}),
               'request_choices': state.get('request_choices', {}),
               'artifact_choices': state.get('artifact_choices') if selection is None else None,
               'artifact_reference_choices': state.get('artifact_reference_choices', {}) if selection is None else {},
               'artifact_placeholder_removals': state.get('artifact_placeholder_removals', {}),
               'artifact_selection': selection, 'staged_artifacts': inventory}
    return ('Correct your rejected delivery only at editable_fields, using the supplied contract and '
            'existing artifact inventory. This is an author protocol correction, not new research. '
            'For named missing citation IDs, select only from citation_choices at that exact slot. '
            'For request_choices, explicitly use the frozen list of original unmet associations. '
            'When artifact_selection is present, $.artifact_refs is a map of the named disputed '
            'paths/unknown IDs to your exact selected receipt, not a retransmitted receipt array. '
            'The host retains fixed receipts. Choose an unknown ID explicitly; never guess its path '
            'or choose a revision automatically. Artifact paths must belong to the resulting selection. '
            'For artifact_choices, select exactly select_count refs from each frozen path group; '
            'keep all nonconflicting paths and never add a later or unrelated staged revision. '
            'For artifact_placeholder_removals, use each supplied exact replacement and keep '
            'artifact_refs unchanged; a staged:out/ descriptor is not artifact content. '
            'For artifact_reference_choices, copy a unique subset of the supplied exact IDs at that field. '
            'Both constraints apply when present. Staging IDs are opaque receipts; never predict '
            'or extrapolate a numeric range, and do not list an unselected file. '
            'Preserve every other field, claim, verdict, valid evidence association and artifact content. '
           'When correcting $.goal_coverage as a set, only reassign criterion_id while preserving each '
           'row verdict, reason, evidence and row order; never delete, merge, invent or reorder claims. '
            'Do not upload files again, create evidence, or claim that a check was rerun. '
            'Return only {"corrections": {"<editable field path>": <replacement value>, ...}}. '
            'Include each editable field exactly once, with no other fields. The host applies your explicit '
            'replacements to the frozen original; do not retransmit the full delivery. '
            'The composed candidate still requires the original gates and independent review.\n'
            + json.dumps(payload, ensure_ascii=False))
