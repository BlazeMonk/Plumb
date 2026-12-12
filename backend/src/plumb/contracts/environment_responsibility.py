"""Lead-proposed, finite delegation for one observed laboratory instance."""

import json

from plumb.contracts.external_input import RUNTIME_PREREQUISITE_GAP_SCHEMA


def _strings():
    return {'type': 'array', 'items': {'type': 'string'}}


CHANGE_ACTION_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'required': ['tool', 'arguments_json', 'kind'],
    'properties': {
        'tool': {'type': 'string', 'enum': ['plumb_lab_run', 'plumb_lab_upload', 'plumb_lab_prepare']},
        'arguments_json': {'type': 'string'},
        'kind': {'type': 'string', 'enum': ['install', 'configure', 'restart', 'restore']},
    },
}

RESPONSIBILITY_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'required': ['source_work_order_id', 'work_order_index', 'instance_evidence_ref',
                 'condition_kinds', 'goal', 'acceptance', 'change_actions', 'escalation', 'revokes'],
    'properties': {
        'source_work_order_id': {'type': 'string'},
        'work_order_index': {'type': 'integer'},
        'instance_evidence_ref': {
            'type': 'string', 'minLength': 1,
            'description': 'Non-empty plumb_lab_verify host observation reference for the target instance.',
        },
        'condition_kinds': {
            'type': 'array', 'minItems': 1,
            'items': RUNTIME_PREREQUISITE_GAP_SCHEMA['properties']['condition_kind'],
        },
        'goal': {
            'type': 'string', 'minLength': 1,
            'description': 'Non-empty bounded follow-up goal for delegated runtime gap handling.',
        },
        'acceptance': {'type': 'array', 'minItems': 1, 'items': {'type': 'string', 'minLength': 1}},
        'change_actions': {'type': 'array', 'items': CHANGE_ACTION_SCHEMA},
        'escalation': {
            'type': 'string', 'minLength': 1,
            'description': 'Non-empty escalation boundary stating when the delegated owner must stop and escalate to Lead.',
        },
        'revokes': {'type': 'string'},
    },
}


def responsibilities(value):
    if not isinstance(value, (list, tuple)):
        raise ValueError('environment_responsibilities must be an array.')
    return tuple(_responsibility(row) for row in value)


def _responsibility(row):
    if not isinstance(row, dict) or set(row) != set(RESPONSIBILITY_SCHEMA['required']):
        raise ValueError('Environment responsibility must contain exactly the declared fields.')
    index = row['work_order_index']
    if not isinstance(index, int) or isinstance(index, bool) or index < -1:
        raise ValueError('Environment work_order_index must be -1 or a proposal index.')
    for field in ('source_work_order_id', 'instance_evidence_ref', 'goal', 'escalation', 'revokes'):
        if not isinstance(row[field], str):
            raise ValueError(f'Environment responsibility {field} must be text.')
    if not all(row[field].strip() for field in ('instance_evidence_ref', 'goal', 'escalation')):
        raise ValueError('Environment responsibility needs an instance receipt, goal and escalation boundary.')
    if bool(row['source_work_order_id']) == (index >= 0):
        raise ValueError('Select exactly one existing source work or new proposal index.')
    for field in ('condition_kinds', 'acceptance'):
        cells = row[field]
        if not isinstance(cells, (list, tuple)) or not cells or any(
                not isinstance(cell, str) or not cell.strip() for cell in cells):
            raise ValueError(f'Environment responsibility {field} needs nonempty strings.')
        if len(cells) != len(set(cells)):
            raise ValueError(f'Environment responsibility {field} cannot contain duplicates.')
    kinds = RUNTIME_PREREQUISITE_GAP_SCHEMA['properties']['condition_kind']['enum']
    if not set(row['condition_kinds']) <= set(kinds):
        raise ValueError('Unknown delegated runtime condition kind.')
    return {**row, 'condition_kinds': list(row['condition_kinds']),
            'acceptance': list(row['acceptance']), 'change_actions': _actions(row['change_actions'])}


def _actions(rows):
    if not isinstance(rows, (list, tuple)):
        raise ValueError('Delegated change_actions must be an array.')
    actions = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != set(CHANGE_ACTION_SCHEMA['required']):
            raise ValueError('Delegated change action must contain exactly the declared fields.')
        if any(row[field] not in CHANGE_ACTION_SCHEMA['properties'][field]['enum']
               for field in ('tool', 'kind')):
            raise ValueError('Unknown delegated change tool or kind.')
        if not isinstance(row['arguments_json'], str):
            raise ValueError('Delegated change arguments_json must be JSON text.')
        try:
            arguments = json.loads(row['arguments_json'])
        except ValueError as error:
            raise ValueError('Delegated change arguments_json must be a complete JSON object.') from error
        if not isinstance(arguments, dict):
            raise ValueError('Delegated change arguments_json must encode an object.')
        actions.append(dict(row))
    return actions
