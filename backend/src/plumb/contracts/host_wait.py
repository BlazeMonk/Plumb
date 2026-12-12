"""A host-owned refusal can explain an incomplete check, never grant execution."""

HOST_WAIT_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'required': ['refusal_id', 'criterion_ids', 'exit_gate_item_ids'],
    'properties': {
        'refusal_id': {'type': 'string'},
        'criterion_ids': {'type': 'array', 'items': {'type': 'string'}, 'uniqueItems': True},
        'exit_gate_item_ids': {'type': 'array', 'items': {'type': 'string'}, 'uniqueItems': True},
    },
}

HOST_WAIT_FIELD = {
    'type': 'array', 'items': HOST_WAIT_SCHEMA,
    'description': 'Optional delivery/v3 host-control waits. Cite only a returned refusal_id '
        'for a nonexecuted retryable host-coordinator condition, with affected original unmet '
        'checks. This is not external approval or evidence that a target condition is met. '
        'Keep real external requirements in external_input_requests. Otherwise [].',
}
