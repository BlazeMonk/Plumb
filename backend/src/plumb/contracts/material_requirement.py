"""A consumer's declared needs reference the single prerequisite fact ledger."""

from pathlib import PurePosixPath

MATERIAL_REQUIREMENT_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'description': (
        'Per-order material binding. Exactly ONE of request_id or source_refs may be nonempty; '
        'keep both keys and leave the unused one empty — e.g. '
        '{"request_id": "", "source_refs": ["task-target:<task_id>"], "access": "direct", '
        '"representation": "files", "coverage": [], ...} for direct target access, or '
        '{"request_id": "<existing_request_id>", "source_refs": [], ...} for an existing '
        'prerequisite request. Never invent a request_id. Omit material_requirements (or use []) '
        'when no per-order binding is needed.'
    ),
    'required': ['request_id', 'source_refs', 'criterion_ids', 'source_scope', 'representation', 'coverage'],
    'properties': {
        'request_id': {'type': 'string', 'description':
            'Existing prerequisite request_id; mutually exclusive with source_refs. '
            'Use empty string "" when source_refs is provided.'},
        'source_refs': {'type': 'array', 'items': {'type': 'string'}, 'description':
            'For direct access use only task-target:<this task id>. For observed/complete access '
            'use current-task source_ref values from material_catalog. Use [] when request_id is '
            'provided. Product-index keys, work IDs, delivery IDs and historical accepted artifacts '
            'are not host observations.'},
        'criterion_ids': {'type': 'array', 'items': {'type': 'string'}, 'description':
            'Nonempty exact strings copied from this same work proposal\'s acceptance array. '
            'Task outcome_criteria/research_outcomes and invented IDs such as c1 are not bindings '
            'unless the identical string is an acceptance entry of this work proposal.'},
        'source_scope': {
            'type': 'array', 'items': {'type': 'string'},
            'description': 'Accepted material locations only; every entry must be an absolute POSIX '
                'path. Archive-relative member selectors and other fixed host-action parameters are '
                'not source_scope; they belong to the corresponding prerequisite request.'},
        'representation': {'type': 'string', 'enum': ['observation', 'files', 'source_text', 'source_map',
                                                    'bytecode_disassembly']},
        'coverage': {'type': 'array', 'items': {'type': 'string'}, 'description':
            'Coverage tokens within source_scope; must be [] when access is direct.'},
        'access': {'type': 'string', 'enum': ['direct', 'observed', 'complete'], 'description':
            'direct requests an opportunity to read original files with empty coverage. observed '
            'and complete require matching current-task host facts. Always declare for new work.'},
        'replaces_dependency': {'type': 'string'},
    },
}


class MaterialRequirementError(ValueError):
    def __init__(self, path, message, **details):
        super().__init__(f'{path}: {message}')
        self.diagnostics = ({'path': path, 'code': 'material_requirement',
                             'message': message, **details},)


def material_requirements(value, acceptance, *, path='$.material_requirements', acceptance_path='$.acceptance'):
    if not isinstance(value, (tuple, list)):
        raise MaterialRequirementError(path, 'material_requirements must be an array.')
    rows = []
    for index, row in enumerate(value):
        _requirement(row, acceptance, f'{path}[{index}]', acceptance_path)
        rows.append({**row})
    return tuple(rows)


def _requirement(row, acceptance, path, acceptance_path):
    if (not isinstance(row, dict) or not set(MATERIAL_REQUIREMENT_SCHEMA['required']) <= set(row)
            or not set(row) <= set(MATERIAL_REQUIREMENT_SCHEMA['properties'])):
        raise MaterialRequirementError(path, 'Declare request_id, source_refs, criterion_ids, '
                                       'source_scope, representation and coverage; use only declared fields.')
    if not isinstance(row['request_id'], str):
        raise MaterialRequirementError(path + '.request_id', 'request_id must be a string.')
    if row['representation'] not in MATERIAL_REQUIREMENT_SCHEMA['properties']['representation']['enum']:
        raise MaterialRequirementError(path + '.representation', 'Unsupported material representation.')
    if 'access' in row and row['access'] not in ('direct', 'observed', 'complete'):
        raise MaterialRequirementError(path + '.access', 'Material access must be direct, observed or complete.')
    if 'replaces_dependency' in row and not isinstance(row['replaces_dependency'], str):
        raise MaterialRequirementError(path + '.replaces_dependency', 'replaces_dependency must be a work order ID.')
    for key in ('criterion_ids', 'source_scope', 'coverage', 'source_refs'):
        if not isinstance(row[key], list) or not all(isinstance(item, str) and item for item in row[key]):
            raise MaterialRequirementError(f'{path}.{key}', f'{key} must contain nonempty strings.')
        if len(row[key]) != len(set(row[key])):
            raise MaterialRequirementError(f'{path}.{key}', f'{key} cannot contain duplicates.')
    if bool(row['request_id']) == bool(row['source_refs']):
        raise MaterialRequirementError(
            path,
            'Use either request_id or existing source_refs, exclusively: keep both keys and leave '
            'the unused one empty — e.g. {"request_id": "", "source_refs": ["task-target:<task_id>"], ...} '
            'for direct target access, or {"request_id": "<existing_request_id>", "source_refs": [], ...} '
            'for an existing prerequisite request. Never invent a request_id. '
            'If no per-order material binding is needed, set "material_requirements": [].',
        )
    _binding(row, acceptance, path, acceptance_path)


def _binding(row, acceptance, path, acceptance_path):
    if not row['source_scope']:
        raise MaterialRequirementError(path + '.source_scope', 'Bind at least one absolute source path.')
    if any(not PurePosixPath(source).is_absolute() or '..' in PurePosixPath(source).parts
           or '\x00' in source or '\\' in source for source in row['source_scope']):
        raise MaterialRequirementError(
            path + '.source_scope',
            'Material source_scope must use absolute POSIX paths without traversal. '
            'Archive-relative member selectors are fixed prerequisite parameters, not source_scope.',
            actual_source_scope=list(row['source_scope']))
    if not row['criterion_ids'] or not set(row['criterion_ids']) <= set(acceptance):
        raise MaterialRequirementError(path + '.criterion_ids',
            f'Copy nonempty exact acceptance strings from {acceptance_path}; '
            'Task outcome_criteria/research_outcomes and invented IDs do not replace this work\'s criteria.',
            expected=list(acceptance), actual=row['criterion_ids'])
