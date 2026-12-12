"""Explicit local application execution authority; read grants never imply this contract."""

import re
from math import isfinite

_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}')


def deployment_contract(value, *, authorize_execution):
    if value is None:
        if authorize_execution:
            raise ValueError('Execution authorization requires a deployment specification.')
        return None
    if authorize_execution is not True:
        raise ValueError('Application execution requires explicit authorize_execution=true.')
    if isinstance(value, dict) and 'node_id' in value:
        raise ValueError('Remote worker deployment is retired; configure compute for ordinary SSH research.')
    if not isinstance(value, dict) or set(value) - {'services', 'probe_image', 'probes', 'timeout_s'}:
        raise ValueError('Unknown deployment fields.')
    services = value.get('services')
    if not isinstance(services, list) or not 1 <= len(services) <= 8:
        raise ValueError('Deployment requires between one and eight local services.')
    normalized, names = [], set()
    for service in services:
        row = _service(service)
        if row['name'] in names or not set(row['depends_on']) <= names:
            raise ValueError('Service names must be unique; dependencies must precede dependents.')
        normalized.append(row)
        names.add(row['name'])
    probes = value.get('probes', [])
    if not isinstance(probes, list) or len(probes) > 128:
        raise ValueError('Provide at most 128 authorized interface probes.')
    probes = [_probe(row, names) for row in probes]
    if len({row['id'] for row in probes}) != len(probes):
        raise ValueError('Probe ids must be unique.')
    image = value.get('probe_image', '')
    if probes and (not isinstance(image, str) or not image or image.startswith('-')):
        raise ValueError('Interface probes require an existing local Python 3 image.')
    timeout = value.get('timeout_s', 60)
    if type(timeout) not in (int, float) or not isfinite(timeout) or not 0 < timeout <= 600:
        raise ValueError('Deployment timeout must be between zero and 600 seconds.')
    return {'services': normalized, 'probe_image': image, 'probes': probes,
            'timeout_s': timeout, 'network': 'isolated_loopback', 'simulation': True}


def _service(value):
    fields = {'name', 'image', 'command', 'depends_on', 'ready_command', 'environment', 'user'}
    if not isinstance(value, dict) or set(value) - fields:
        raise ValueError('Unknown service fields.')
    if not isinstance(value.get('name'), str) or not _NAME.fullmatch(value['name']):
        raise ValueError('Service name must be a local identifier.')
    if value['name'] == 'plumb-prober':
        raise ValueError('The plumb-prober service name is reserved for the controlled probe runner.')
    image = value.get('image')
    if not isinstance(image, str) or not image or image.startswith('-') or '\x00' in image:
        raise ValueError('Service image must name an existing local image.')
    result = {'name': value['name'], 'image': image}
    for name in ('command', 'depends_on', 'ready_command'):
        values = value.get(name, [])
        if not isinstance(values, list) or any(not isinstance(v, str) or '\x00' in v for v in values):
            raise ValueError(f'{name} must be an array of strings.')
        result[name] = values
    if not result['ready_command']:
        raise ValueError('Each service requires an explicit ready_command, not just running state.')
    environment = value.get('environment', {})
    if not isinstance(environment, dict) or any(
            not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', key)
            or not isinstance(val, str) or '\x00' in val for key, val in environment.items()):
        raise ValueError('Service environment requires named string values.')
    user = value.get('user', '65534:65534')
    if not isinstance(user, str) or not re.fullmatch(r'[1-9][0-9]*(?::[0-9]+)?', user):
        raise ValueError('Application containers must use an explicit non-root numeric user.')
    return {**result, 'environment': environment, 'user': user}


def _probe(value, names):
    fields = {'id', 'service', 'port', 'method', 'path', 'headers', 'expected_status',
              'body_contains', 'question'}
    if not isinstance(value, dict) or set(value) - fields:
        raise ValueError('Unknown probe fields.')
    if not isinstance(value.get('id'), str) or not _NAME.fullmatch(value['id']):
        raise ValueError('Probe id must be a local identifier.')
    if value.get('service') not in names:
        raise ValueError('Probe must select an authorized service.')
    if type(value.get('port')) is not int or not 1 <= value['port'] <= 65535:
        raise ValueError('Probe port must be between 1 and 65535.')
    path, method = value.get('path', '/'), value.get('method', 'GET')
    if not isinstance(path, str) or not path.startswith('/') or any(c in path for c in '\r\n\x00'):
        raise ValueError('Probe path must be an absolute HTTP path.')
    if method not in ('GET', 'HEAD', 'OPTIONS'):
        raise ValueError('Interface probes permit only GET, HEAD and OPTIONS.')
    headers = value.get('headers', {})
    if not isinstance(headers, dict) or any(not isinstance(k, str) or not isinstance(v, str)
            or any(c in k + v for c in '\r\n\x00') for k, v in headers.items()):
        raise ValueError('Probe headers must be single-line string values.')
    status = value.get('expected_status', 200)
    if type(status) is not int or not 100 <= status <= 599:
        raise ValueError('Probe expected_status must be a valid HTTP status.')
    for field in ('body_contains', 'question'):
        if not isinstance(value.get(field, ''), str):
            raise ValueError(f'Probe {field} must be text.')
    return {**value, 'path': path, 'method': method, 'headers': headers,
            'expected_status': status, 'body_contains': value.get('body_contains', ''),
            'question': value.get('question', '')}
