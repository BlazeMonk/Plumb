"""Pure JSON Schema subset validator shared across contracts, kernel, and workflow."""

import math


def schema_problems(value, schema, *, path='$'):
    errors = _alternative_problems(value, schema, path)
    kinds = schema.get('type', [])
    kinds = [kinds] if isinstance(kinds, str) else kinds
    if kinds and not any(_matches(value, kind) for kind in kinds):
        return [{'path': path, 'code': 'type', 'expected': kinds,
                 'actual': type(value).__name__}]
    if 'enum' in schema and value not in schema['enum']:
        errors.append({'path': path, 'code': 'enum', 'expected': schema['enum']})
    if isinstance(value, dict):
        properties = schema.get('properties', {})
        for key in schema.get('required', ()):
            if key not in value:
                errors.append({'path': f'{path}.{key}', 'code': 'required'})
        for key, item in value.items():
            if key in properties:
                errors.extend(schema_problems(item, properties[key], path=f'{path}.{key}'))
            elif schema.get('additionalProperties') is False:
                errors.append({'path': f'{path}.{key}', 'code': 'unknown_field'})
    if isinstance(value, str) and 'maxLength' in schema and len(value) > schema['maxLength']:
        errors.append({'path': path, 'code': 'maxLength', 'expected': schema['maxLength'],
                       'actual': len(value)})
    elif isinstance(value, list) and 'items' in schema:
        if 'maxItems' in schema and len(value) > schema['maxItems']:
            errors.append({'path': path, 'code': 'maxItems', 'expected': schema['maxItems'],
                           'actual': len(value)})
        if schema.get('uniqueItems') and any(item in value[:index] for index, item in enumerate(value)):
            errors.append({'path': path, 'code': 'uniqueItems', 'expected': True})
        for index, item in enumerate(value):
            errors.extend(schema_problems(item, schema['items'], path=f'{path}[{index}]'))
    return errors


def _alternative_problems(value, schema, path):
    if 'anyOf' not in schema:
        return []
    alternatives = [schema_problems(value, branch, path=path) for branch in schema['anyOf']]
    if any(not errors for errors in alternatives):
        return []
    nearest = min(alternatives, key=len, default=[])
    return [{'path': path, 'code': 'anyOf', 'alternatives': alternatives}, *nearest]


def _matches(value, kind):
    return {'object': isinstance(value, dict), 'array': isinstance(value, list),
            'string': isinstance(value, str), 'boolean': isinstance(value, bool),
            'integer': isinstance(value, int) and not isinstance(value, bool),
            'number': isinstance(value, (int, float)) and not isinstance(value, bool)
                      and (not isinstance(value, float) or math.isfinite(value)),
            'null': value is None}.get(kind, False)
