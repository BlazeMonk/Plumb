"""An unavailable external input is a request to wait, never a passing verdict."""


def _strings():
    return {'type': 'array', 'items': {'type': 'string'}}


RUNTIME_PREREQUISITE_GAP_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'required': [
        'gap_id', 'condition_kind', 'target_instance_ref', 'observed_state',
        'criterion_ids', 'exit_gate_item_ids', 'evidence_refs',
        'suggested_owner_expert_id', 'minimum_unlock_condition',
    ],
    'properties': {
        'gap_id': {'type': 'string', 'minLength': 1},
        'condition_kind': {'type': 'string', 'enum': [
            'missing_listener', 'missing_route', 'binding_failure',
            'missing_login_context', 'missing_business_context', 'missing_lifecycle_input',
            'product_form_not_supported', 'other_runtime_condition',
        ]},
        'target_instance_ref': {'type': 'string', 'minLength': 1},
        'observed_state': {'type': 'string', 'minLength': 1},
        'criterion_ids': _strings(), 'exit_gate_item_ids': _strings(),
        'evidence_refs': _strings(),
        'suggested_owner_expert_id': {'type': 'string'},
        'minimum_unlock_condition': {'type': 'string', 'minLength': 1},
    },
}

REQUEST_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'required': ['criterion_ids', 'exit_gate_item_ids', 'reason', 'required_input', 'evidence_refs'],
    'properties': {
        'criterion_ids': _strings(), 'exit_gate_item_ids': _strings(),
        'reason': {'type': 'string'}, 'required_input': {'type': 'string'},
        'evidence_refs': _strings(),
    },
}

RESOLUTION_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'required': ['work_order_id', 'request_id', 'input_ids', 'reason'],
    'properties': {
        'work_order_id': {'type': 'string'}, 'request_id': {'type': 'string'},
        'input_ids': _strings(), 'reason': {'type': 'string'},
    },
}

REPAIR_RESOLUTION_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'required': ['work_order_id', 'request_id', 'repair_work_order_id', 'repair_delivery_id', 'reason'],
    'properties': {name: {'type': 'string'} for name in (
        'work_order_id', 'request_id', 'repair_work_order_id', 'repair_delivery_id', 'reason')},
}


def records(value, schema, field):
    # Providers without schema enforcement still cross the same typed boundary.
    if not isinstance(value, (list, tuple)):
        raise ValueError(f'{field} must be an array.')
    rows = []
    for item in value:
        if not isinstance(item, dict) or set(item) != set(schema['required']):
            raise ValueError(f'{field} entries must contain exactly the declared fields.')
        rows.append({key: _value(item[key], shape['type'], f'{field}.{key}',
                                allow_empty=key == 'suggested_owner_expert_id')
                     for key, shape in schema['properties'].items()})
    return tuple(rows)


def _value(cell, kind, path, *, allow_empty=False):
    if kind == 'string':
        # An empty owner leaves resolver selection to the Lead; it is not a missing identity.
        if allow_empty and cell == '':
            return cell
        if not isinstance(cell, str) or not cell.strip():
            raise ValueError(f'{path} must be nonempty text.')
        return cell
    if not isinstance(cell, (list, tuple)) or any(not isinstance(ref, str) or not ref.strip() for ref in cell):
        raise ValueError(f'{path} must be an array of nonempty strings.')
    if len(cell) != len(set(cell)):
        raise ValueError(f'{path} cannot contain duplicates.')
    return list(cell)
