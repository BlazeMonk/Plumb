"""Validate the small JSON Schema vocabulary used by our wire contracts at one boundary."""

from copy import deepcopy

from plumb.contracts.schema_validation import schema_problems


def delivery_problems(value, work, session):
    from plumb.kernel.delivery_identity import schema_for_session

    schema = schema_for_session(work, session)
    # Additive waiting metadata is requested from new sessions; old replies may omit either form.
    _remove_optional(schema, 'external_input_requests')
    if session.delivery_contract_version >= 2:
        _remove_optional(schema, 'runtime_prerequisite_gaps')
    if session.delivery_contract_version >= 3:
        _remove_optional(schema, 'host_control_waits')
    if session.delivery_contract_version < 2:
        schema = _legacy_schema(schema)
    return tuple(schema_problems(value, schema))


def _remove_optional(schema, name):
    if name in schema['required']:
        schema['required'].remove(name)


def _legacy_schema(schema):
    # Old replies predate additive fields. Present fields are still checked in full.
    schema = deepcopy(schema)
    schema['required'] = ['work_order_id', 'status']
    schema['properties']['usage'] = {'type': 'object'}
    schema['properties']['artifact_refs'] = {'type': 'array', 'items': {'type': 'string'}}
    schema['properties']['goal_coverage']['items']['required'] = ['criterion_id', 'verdict']
    return schema
