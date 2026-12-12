"""Tools for an operator-declared observation contract, independent of method labels."""

from copy import deepcopy

from plumb.contracts.lab_observation import observation_object

INSTRUCTIONS = (
    'This task has an explicit lab_observation contract. Use plumb_lab_observe with an '
    'object_id from that contract; the host fixes the node, exact file/container and fields. '
    'Only material_text objects explicitly authorize full text and offset/limit pagination. '
    'Configuration readers return selected scalar fields; log_counts returns counts, not '
    'raw log lines. Missing objects or unsupported formats remain unresolved; do not substitute '
    'shell, raw files, container inventory, network, preparation or another target. '
    'Use plumb_session_read for assigned local inputs, plumb_observations for this task\'s '
    'stored originals, and inline content for artifact submission. A receipt proves only '
    'its stated observation, not product readiness or goal acceptance.'
)


def observation_specs(specs):
    allowed = {'plumb_session_read', 'plumb_observations'}
    result = [spec for spec in specs if spec['name'] in allowed]
    result.append({'type': 'function', 'name': 'plumb_lab_observe',
        'description': INSTRUCTIONS,
        'inputSchema': {'type': 'object', 'additionalProperties': False,
            'properties': {'object_id': {'type': 'string'},
                           'offset': {'type': 'integer'}, 'limit': {'type': 'integer'}},
            'required': ['object_id']}})
    return tuple(result)


def inline_artifact_spec(spec):
    spec = deepcopy(spec)
    schema = spec['inputSchema']
    schema['properties'].pop('source')
    schema.pop('oneOf')
    schema['required'] = [*schema['required'], 'content']
    spec['description'] = ('Stage one own simulation artifact using inline content, '
                           'relative_path, media_type and evidence_refs. '
                           'Remote file reception is outside this observation contract. '
                           'Staging is not acceptance or original research evidence.')
    return spec


def observation_request(contract, object_id, offset=0, limit=65536):
    descriptor = observation_object(contract, object_id)
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 1048576:
        raise ValueError('Observation pages require offset >= 0 and limit between 1 byte and 1 MiB.')
    if descriptor['reader'] != 'material_text' and (offset != 0 or limit != 65536):
        raise ValueError('Only explicitly authorized material text accepts pagination.')
    return descriptor


def authorize_observation_call(contract, name, args):
    if name == 'plumb_lab_observe':
        observation_request(contract, **args)
    elif name == 'plumb_artifact_submit':
        if 'source' in args or 'content' not in args:
            raise ValueError('Observation tasks submit inline artifacts only.')
    elif name not in ('plumb_session_read', 'plumb_observations'):
        raise ValueError('This tool is outside the explicit lab observation contract.')
