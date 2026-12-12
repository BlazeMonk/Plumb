"""Versioned tool semantics and a value-free view of model-visible parameter shapes."""

TOOL_CONTRACT_VERSION = 7
PROBE_SEMANTICS_VERSION = 5


def schema_shape(schema):
    # Descriptions, defaults, enum values and examples can contain private data. Retain only
    # structure supported by the executor parser; domain bounds remain enforced by the host.
    result = {key: schema[key] for key in ('type', 'required') if key in schema}
    if 'required' in result:
        result['required'] = sorted(result['required'])
    if 'properties' in schema:
        result['properties'] = {key: schema_shape(value) for key, value in schema['properties'].items()}
    kinds = schema.get('type', [])
    if kinds == 'object' or isinstance(kinds, list) and 'object' in kinds:
        result.setdefault('properties', {})
    for key in ('items', 'additionalProperties'):
        if key in schema:
            value = schema[key]
            result[key] = schema_shape(value) if isinstance(value, dict) else value
    for key in ('anyOf', 'oneOf', 'allOf'):
        if key in schema:
            result[key] = [schema_shape(value) for value in schema[key]]
    return result


def declared_shapes(tools):
    return {tool['name']: schema_shape(tool['inputSchema']) for tool in tools}


def observed_shapes(catalog):
    result = {}
    for tool in catalog:
        if tool['type'] == 'namespace':
            result.update(observed_shapes(tool.get('tools', [])))
        elif tool['type'] == 'function':
            function = tool.get('function', tool)
            if 'parameters' in function:
                result[function['name']] = function['parameters']
    return result


def required_checks(profile, tools):
    if profile == 'dialogue':
        return ('dialogue_assessment',)
    if profile == 'lead':
        names = {tool['name'] for tool in tools}
        return tuple(check for tool, check in (('plumb_plan_impact', 'lead_impact'),
            ('plumb_request_wait_classification', 'lead_wait_classification'),
            ('plumb_research_observation', 'lead_observation'),
            ('plumb_research_candidates', 'lead_timing_candidates'),
            ('plumb_research_assess', 'lead_assessment'))
            if tool in names)
    if profile != 'structured':
        return ()
    names = {tool['name'] for tool in tools}
    checks = ('host_reader',) + (('artifact_json_roundtrip', 'artifact_text_roundtrip')
                               if 'plumb_artifact_submit' in names else ())
    return checks + (('lab_observation_fields',) if 'plumb_lab_observe' in names else ())


def semantic_receipt_problem(receipt, request):
    if receipt.get('probe_semantics_version') != PROBE_SEMANTICS_VERSION:
        return 'Self-check semantics have changed; a new observed probe is required.'
    if receipt.get('tool_contract_version') != TOOL_CONTRACT_VERSION:
        return 'Host tool semantics have changed; a new observed probe is required.'
    shapes = receipt.get('declared_tool_shapes', {})
    for tool in request.dynamic_tools:
        if shapes.get(tool['name']) != schema_shape(tool['inputSchema']):
            return 'Host tool contract changed: ' + tool['name'] + '; a new observed probe is required.'
    return None
