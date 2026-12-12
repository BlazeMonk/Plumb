"""Validate the public host-tool envelope before dispatching its domain arguments."""

from plumb.contracts.tool_errors import ToolArgumentError, value_type

_TYPES = {'string': str, 'object': dict, 'array': list, 'integer': int,
          'boolean': bool, 'number': (int, float), 'null': type(None)}


def validate_arguments(schema, args, *, path='$'):
    if not isinstance(args, dict):
        raise ToolArgumentError('Host tool arguments must be an object.', field=path,
                                expected='object', actual=value_type(args))
    properties = schema['properties']
    extra, missing = sorted(set(args) - set(properties)), sorted(set(schema['required']) - set(args))
    if extra or missing:
        raise ToolArgumentError(f'Host tool fields: missing {missing}; extra {extra}.',
                                field=path, missing=missing, extra=extra)
    for key, value in args.items():
        field = key if path == '$' else path + '.' + key
        rule = properties[key]
        expected = rule.get('type')
        kinds = expected if isinstance(expected, list) else [expected]
        if expected and not any(_matches(value, kind) for kind in kinds):
            raise ToolArgumentError(f'Invalid host tool argument {key}: expected {expected}.',
                                    field=field, expected=expected, actual=value_type(value))
        if 'enum' in rule and value not in rule['enum']:
            raise ToolArgumentError(f'Invalid host tool argument {key}: choose from {rule["enum"]}.',
                                    field=field, expected=rule['enum'], actual=value_type(value))


def _matches(value, kind):
    expected = _TYPES[kind]
    return type(value) in expected if isinstance(expected, tuple) else type(value) is expected
