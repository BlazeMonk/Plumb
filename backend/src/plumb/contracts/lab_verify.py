"""One readiness contract for planning tools and the host's fixed probes."""

import json
import re
from urllib.parse import urlsplit


def probe_capabilities():
    return {'observation_scope': 'point_in_time',
            'service_state': ['systemd', 'process', 'docker'],
            'endpoint_ownership': {'systemd': 'host_process_tree', 'process': 'host_process_tree',
                                   'docker_network_modes': ['host', 'bridge', 'published_ports']},
            'unsupported_endpoint_topologies': ['docker_isolated_no_published_or_reachable_ip'],
            'initialization_completion': 'not_verified', 'product_functional_acceptance': 'not_verified',
            'unsupported_action': 'preserve_topology_and_supply_original_native_equivalent_evidence'}


def observation_details(checks):
    """Project only fixed-probe scope, time and service identity; never interpret command text."""
    fields = ('ready', 'error', 'stop_reason', 'attempts', 'elapsed_s', 'observed_at', 'probe_capabilities')
    service = next((row.get('details', {}) for row in checks.get('checks', [])
                    if row.get('kind') == 'service'), {})
    identity = ('service', 'container', 'container_id', 'pid', 'state', 'running', 'network_mode',
                'started_at', 'finished_at', 'restart_count', 'exit_code', 'oom_killed',
                'start_ticks', 'boot_id', 'comm')
    return {**{key: checks[key] for key in fields if key in checks},
            'service': {key: service[key] for key in identity if key in service}}


def readiness_example():
    return {'service': {'kind': 'systemd', 'name': 'example.service'}, 'ports': [8080],
            'http': {'url': 'http://127.0.0.1:8080/health', 'status': 200, 'contains': 'healthy'}}


def readiness_help():
    return ('Use service={kind:systemd|docker,name:literal_name} or {kind:process,pid:PID}; '
            'name is a literal unit/container name matching [A-Za-z0-9][A-Za-z0-9_.@:-]*; '
            'process pid is an integer >= 2. ports is a nonempty list of integers 1..65535; '
            'optional http uses url,status,contains, with status an integer 100..599 (default 200). '
            'Example readiness=' + json.dumps(readiness_example(), separators=(',', ':')) + '. '
            'Replace the example with the observed target service, ports and actual health endpoint. '
            'Endpoint ownership verifies host process trees as well as Docker host, bridge and '
            'published-port container listeners via container network namespaces. Preserve container '
            'isolation (do not switch to host networking merely to satisfy this tool). For truly '
            'isolated topologies without reachable published/container listeners, supply original '
            'carrier-native equivalent evidence under the existing acceptance contract. '
            'Initialization completion and full product function are outside this fixed probe scope. ')


def wait_schema():
    return {'type': 'object', 'additionalProperties': False, 'required': ['timeout_s'],
            'properties': {
                'timeout_s': {'type': 'integer', 'minimum': 1, 'maximum': 3600,
                              'description': 'Deadline for this readiness observation, in seconds.'},
                'interval_s': {'type': 'integer', 'minimum': 1, 'maximum': 60, 'default': 2,
                               'description': 'Seconds between checks; defaults to min(2, timeout_s). '
                                              'An explicit value cannot exceed timeout_s.'}}}


def wait_help():
    return ('Optional top-level wait={timeout_s:1..3600,interval_s:1..60} waits for readiness; '
            'interval_s defaults to min(2,timeout_s); an explicit value cannot exceed timeout_s. '
            'Omit wait for one check. '
            'A terminated or missing service, unsupported topology, or failed service observation '
            'returns immediately. This probe deadline is separate from the service specification '
            'and does not change task research limits. ')


def validate_wait(wait):
    if wait is None:
        return None
    schema = wait_schema()
    if (not isinstance(wait, dict) or set(wait) - set(schema['properties'])
            or 'timeout_s' not in wait):
        raise ValueError('wait requires timeout_s and allows only timeout_s, interval_s. ' + wait_help())
    timeout = wait['timeout_s']
    default_interval = min(2, timeout) if type(timeout) is int else 2
    interval = wait.get('interval_s', default_interval)
    if (not _integer(timeout, schema['properties']['timeout_s'])
            or not _integer(interval, schema['properties']['interval_s']) or interval > timeout):
        raise ValueError('wait requires bounded integer seconds with interval_s <= timeout_s. ' + wait_help())
    return {'timeout_s': timeout, 'interval_s': interval}


def _service_schemas():
    name = {'type': 'string', 'pattern': r'^[A-Za-z0-9][A-Za-z0-9_.@:-]*$',
            'description': 'Literal service name: [A-Za-z0-9][A-Za-z0-9_.@:-]*; no shell syntax.'}
    return {
        **{kind: {'type': 'object', 'additionalProperties': False, 'required': ['kind', 'name'],
                 'properties': {'kind': {'type': 'string', 'enum': [kind]}, 'name': name}}
           for kind in ('systemd', 'docker')},
        'process': {'type': 'object', 'additionalProperties': False, 'required': ['kind', 'pid'],
                    'properties': {'kind': {'type': 'string', 'enum': ['process']},
                                   'pid': {'type': 'integer', 'minimum': 2,
                                           'description': 'Target process ID, integer >= 2.'}}},
    }


def readiness_schema():
    return {'type': 'object', 'additionalProperties': False, 'required': ['service', 'ports'],
            'properties': {
                'service': {'type': 'object', 'oneOf': list(_service_schemas().values())},
                'ports': {'type': 'array', 'minItems': 1,
                          'description': 'Nonempty TCP ports, each an integer from 1 to 65535.',
                          'items': {'type': 'integer', 'minimum': 1, 'maximum': 65535,
                                    'description': 'TCP port integer 1..65535.'}},
                'http': {'type': 'object', 'additionalProperties': False, 'required': ['url'],
                         'properties': {
                             'url': {'type': 'string', 'description':
                                     'Explicit HTTP(S) loopback URL; no credentials, fragments or whitespace.'},
                             'status': {'type': 'integer', 'minimum': 100, 'maximum': 599, 'default': 200,
                                        'description': 'HTTP status integer 100..599; defaults to 200.'},
                             'contains': {'type': 'string'}}}}}


def validation(spec):
    schema = readiness_schema()
    _object(spec, schema, 'readiness')
    service = _service(spec['service'])
    ports = spec['ports']
    port_schema = schema['properties']['ports']['items']
    if not isinstance(ports, list) or not ports or any(not _integer(port, port_schema) for port in ports):
        _invalid('readiness.ports must contain TCP port integers from 1 to 65535.')
    normalized = {'service': service, 'ports': list(dict.fromkeys(ports))}
    if 'http' in spec:
        normalized['http'] = _http(spec['http'], schema['properties']['http'])
    return normalized


def _object(value, schema, path):
    if (not isinstance(value, dict) or set(value) - set(schema['properties'])
            or not set(schema['required']) <= set(value)):
        _invalid(f'{path} requires {", ".join(schema["required"])}; '
                 f'allowed fields: {", ".join(schema["properties"])}.')


def _integer(value, schema):
    return type(value) is int and value >= schema['minimum'] and value <= schema.get('maximum', value)


def _service(service):
    schemas = _service_schemas()
    kind = service.get('kind') if isinstance(service, dict) else None
    if not isinstance(kind, str) or kind not in schemas:
        _invalid('readiness.service must be an object with kind systemd, docker, or process.')
    schema = schemas[kind]
    _object(service, schema, 'readiness.service')
    if kind == 'process':
        if not _integer(service['pid'], schema['properties']['pid']):
            _invalid('readiness.service.pid must identify a target process, not host init (PID 1).')
    elif not isinstance(service['name'], str) or not re.fullmatch(schema['properties']['name']['pattern'],
                                                               service['name']):
        _invalid('readiness.service.name must be a literal unit or container name.')
    return dict(service)


def _http(spec, schema):
    _object(spec, schema, 'readiness.http')
    url = spec['url']
    if not isinstance(url, str) or any(character.isspace() or ord(character) < 32 for character in url):
        _invalid('readiness.http.url must be an explicit loopback URL.')
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError:
        _invalid('readiness.http.url has an invalid host or port.')
    if (parsed.scheme not in ('http', 'https') or parsed.hostname not in ('127.0.0.1', 'localhost', '::1')
            or parsed.username is not None or parsed.password is not None or parsed.fragment
            or port is not None and not 1 <= port <= 65535):
        _invalid('readiness.http.url must use HTTP(S) on loopback without credentials or fragments.')
    status_schema = schema['properties']['status']
    status = spec.get('status', status_schema['default'])
    if not _integer(status, status_schema):
        _invalid('readiness.http.status must be an integer from 100 to 599.')
    result = {'url': url, 'status': status}
    if 'contains' in spec:
        if not isinstance(spec['contains'], str):
            _invalid('readiness.http.contains must be text.')
        result['contains'] = spec['contains']
    return result


def _invalid(message):
    raise ValueError(message + ' ' + readiness_help())
