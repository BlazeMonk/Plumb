"""Apply explicit author replacements to frozen slots, preserving every submission view."""

from copy import deepcopy
from dataclasses import replace
import json
import re

from plumb.kernel.delivery_identity import schema_for_session
from plumb.kernel.delivery_validation import schema_problems
from plumb.kernel.execution import execution_block_reason
from plumb.kernel.format_recovery import format_state


def _parts(path):
    return [key if key else int(index) for key, index in
            re.findall(r'\.([^\.\[]+)|\[(\d+)\]', path[1:])]


def patch_schema(state, delivery_schema):
    if binding := state.get('wait_classification'):
        from plumb.kernel.wait_classification_patch import classification_schema

        return classification_schema(binding)
    fields = {}
    for path in state['correction_fields']:
        selection = state.get('artifact_selection')
        schema = delivery_schema
        for part in _parts(path):
            schema = schema['items'] if isinstance(part, int) else schema['properties'][part]
        fields[path] = _selection_schema(selection, path, deepcopy(schema))
        if selection is not None and path == '$.artifact_refs':
            continue
        if path in state.get('artifact_placeholder_removals', {}):
            fields[path]['enum'] = [state['artifact_placeholder_removals'][path]]
        if path in state.get('citation_choices', {}):
            fields[path]['enum'] = state['citation_choices'][path]
        if path in state.get('artifact_reference_choices', {}):
            fields[path]['uniqueItems'] = True
            fields[path]['items']['enum'] = state['artifact_reference_choices'][path]
        if path in state.get('request_choices', {}):
            fields[path]['enum'] = [state['request_choices'][path]]
        if path == '$.artifact_refs' and state.get('artifact_choices') is not None:
            allowed = [ref for group in state['artifact_choices']
                       for ref in group['artifact_refs'] if group['select_count']]
            if path in state.get('artifact_reference_choices', {}):
                allowed = [ref for ref in allowed if ref in state['artifact_reference_choices'][path]]
            if allowed:
                fields[path]['items']['enum'] = allowed
            else:
                fields[path]['maxItems'] = 0
    version = 'author-correction/v2' if state.get('artifact_selection') is not None else 'author-correction/v1'
    return {'type': 'object', 'description': version, 'additionalProperties': False,
            'required': ['corrections'], 'properties': {'corrections': {
                'type': 'object', 'additionalProperties': False,
                'required': list(fields), 'properties': fields}}}


def _selection_schema(selection, path, schema):
    from plumb.kernel.artifact_selection import reference_schema

    if selection is not None and path == '$.artifact_refs':
        return reference_schema(selection)
    if selection and path in selection['path_choices']:
        schema['uniqueItems'] = True
        available = selection['path_choices'][path]['available']
        if available:
            schema['items']['enum'] = available
        else:
            schema['maxItems'] = 0
    return schema


def apply_patch_values(original, corrections):
    candidate = deepcopy(original)
    for path, value in corrections.items():
        parts = _parts(path)
        parent = candidate
        for part in parts[:-1]:
            parent = parent[part]
        parent[parts[-1]] = deepcopy(value)
    return candidate


def compose_author_patch(store, evidence, session, result):
    if (not session.repair_of_session_id or result.stop_reason or result.output_error
            or not isinstance(result.output, dict)):
        return result
    state = format_state(store, session)
    if not state or state.get('mode') != 'author_correction':
        return result
    if (not state.get('wait_classification') and not state.get('artifact_selection')
            and 'corrections' not in result.output):
        return result
    if execution_block_reason(store, session.task_id):
        return result
    if state['state'] != 'running' or state.get('current_session_id') != session.session_id:
        return replace(result, output_error='Author correction belongs to a stale session.')
    work = store.load_work_order(session.work_order_id).record
    diagnostics = schema_problems(result.output, patch_schema(state, schema_for_session(work, session)))
    if diagnostics:
        return replace(result, output_error='Invalid author correction: '
                       + json.dumps(diagnostics, ensure_ascii=False))
    original = json.loads(evidence.read_bytes(session.task_id, state['correction_source_ref']))
    if state.get('wait_classification'):
        from plumb.kernel.wait_classification import current_classification_problem
        from plumb.kernel.wait_classification_patch import classify_candidate

        if problem := current_classification_problem(store, work, session, state):
            return replace(result, output_error=problem)
        try:
            candidate = classify_candidate(original, state['wait_classification'], result.output)
        except ValueError as error:
            return replace(result, output_error=str(error))
    else:
        candidate = _compose_values(state, original, result.output['corrections'])
    if problem := _local_choice_problem(state, original, candidate):
        return replace(result, output_error=problem)
    provenance = _archive_candidate(evidence, session, state, result.output, candidate)
    return replace(result, output=candidate, submission_provenance=provenance)


def _compose_values(state, original, values):
    from plumb.kernel.artifact_selection import compose_references

    corrections = dict(values)
    if state.get('artifact_selection') and '$.artifact_refs' in corrections:
        corrections['$.artifact_refs'] = compose_references(
            state['artifact_selection'], corrections['$.artifact_refs'])
    return apply_patch_values(original, corrections)


def _local_choice_problem(state, original, candidate):
    from plumb.kernel.artifact_selection import content_problem
    from plumb.kernel.evidence_correction import citation_correction_problem

    return (content_problem(candidate, state.get('artifact_selection'))
            or (citation_correction_problem(original, candidate, state.get('citation_choices', {}),
                                             unique_selections=True)
                if state.get('local_citation_selection') else None))


def _archive_candidate(evidence, session, state, patch, candidate):
    patch_ref, candidate_ref = session.session_id + '-correction-patch', session.session_id + '-correction-candidate'
    for reference, body, kind in ((patch_ref, patch, 'author_correction_patch'),
                                   (candidate_ref, candidate, 'author_correction_candidate')):
        evidence.put(session.task_id, reference, json.dumps(body, ensure_ascii=False).encode(), kind=kind)
    classification = state.get('wait_classification')
    version = 'author-correction/v2' if state.get('artifact_selection') is not None else 'author-correction/v1'
    return {'kind': 'author-wait-classification/v1' if classification else version,
            'original_ref': state['correction_source_ref'],
            'wire_ref': session.session_id + '-final', 'patch_ref': patch_ref,
            'candidate_ref': candidate_ref,
            'fields': ['$.external_input_requests'] if classification else list(patch['corrections']),
            **({'source_delivery_id': classification['source_delivery_id'],
                'classifications': patch['classifications']} if classification else {})}


def submission_views(evidence, session, result):
    provenance = result.submission_provenance
    if provenance is None:
        return {}
    # raw_output stays the author's wire object. A composed candidate is named separately
    # so an independent reviewer never mistakes host assembly for an original full reply.
    return {'raw_output': json.loads(evidence.read_bytes(session.task_id, provenance['patch_ref'])),
            'corrected_output': json.loads(evidence.read_bytes(session.task_id, provenance['candidate_ref'])),
            'correction_provenance': provenance}
