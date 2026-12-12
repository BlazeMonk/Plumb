"""Bounded local applications sharing an isolated loopback namespace.

The source experiment adapter already implements Docker client cancellation, inherited locks
and exact resource ownership. Reuse that machinery, while keeping application commands and
HTTP observations separate from the fixed source recipe.
"""

import json
import time

from plumb.adapters.source_dynamic import SourceDynamicRunner, _lifecycle, _require_success


HTTP_PROGRAM = '''import http.client, json, sys
request = json.loads(sys.argv[1])
connection = http.client.HTTPConnection("127.0.0.1", request["port"], timeout=5)
try:
    connection.request(request["method"], request["path"], headers=request["headers"])
    response = connection.getresponse()
    body = response.read(65537)
    print(json.dumps({"status": response.status, "headers": response.getheaders(),
                      "body": body[:65536].decode("utf-8", "replace"),
                      "truncated": len(body) > 65536, "error": None}))
except Exception as error:
    print(json.dumps({"status": None, "headers": [], "body": "",
                      "truncated": False, "error": str(error)}))
finally:
    connection.close()
'''


class ApplicationNode(SourceDynamicRunner):
    def prepare(self, state, deadline, cancelled):
        receipt = {'stop_reason': None}
        if not self._prepare(receipt, state, deadline, cancelled):
            raise RuntimeError(f'Application preparation stopped: {receipt["stop_reason"]}')
        return state

    def start(self, state, service, network, deadline, cancelled):
        state['publish_state'](_lifecycle(state, 'create_requested'))
        result = self.command(state, _create(state, service, network), deadline, cancelled)
        instance = result.stdout.strip()
        state['publish_state']({**_lifecycle(state, 'created'), 'instance_id': instance})
        self.command(state, ['start', instance], deadline, cancelled)
        return instance

    def ready(self, state, instance, command, deadline, cancelled):
        last = ''
        while time.monotonic() < deadline:
            self._verify_instance(state, instance, deadline)
            result, stopped = self._command(state, ['exec', instance, *command], deadline, cancelled)
            if stopped:
                raise RuntimeError(f'Application readiness stopped: {stopped}')
            last = result.stderr or result.stdout
            if result.returncode == 0:
                return {'ready': True, 'stdout': result.stdout, 'stderr': result.stderr}
            time.sleep(0.2)
        raise RuntimeError(f'Application readiness timed out: {last[:4096]}')

    def probe(self, state, instance, request, deadline, cancelled):
        self._verify_instance(state, instance, deadline)
        result = self.command(state, ['exec', instance, 'python3', '-I', '-S', '-B', '-c',
                                     HTTP_PROGRAM, json.dumps(request)], deadline, cancelled)
        observed = json.loads(result.stdout)
        observed['matched'] = (observed['error'] is None and not observed['truncated']
                               and observed['status'] == request['expected_status']
                               and request['body_contains'] in observed['body'])
        return {'probe_id': request['id'], 'service': request['service'],
                'question': request['question'], 'request': request, 'response': observed,
                'simulation': True}

    def inspect(self, state, instance, deadline, cancelled):
        self._verify_instance(state, instance, deadline)
        result = self.command(state, ['inspect', '--format', '{{json .State}}', instance],
                              deadline, cancelled)
        return json.loads(result.stdout)

    def command(self, state, args, deadline, cancelled):
        result, stopped = self._command(state, args, deadline, cancelled)
        if stopped:
            raise RuntimeError(f'Application command stopped: {stopped}')
        _require_success(result, 'Local application operation')
        return result


def _create(state, service, network):
    args = ['create', '--name', state['name'], '--label', f'plumb.source_run={state["nonce"]}',
            '--label', f'plumb.task={state["task_id"]}',
            '--label', f'plumb.session={state["session_id"]}', '--network', network,
            '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges=true',
            '--user', service['user'], '--memory', '512m', '--memory-swap', '512m',
            '--cpus', '1', '--pids-limit', '128', '--tmpfs', '/tmp:rw,nosuid,nodev,size=64m',
            '--log-driver', 'none', '--no-healthcheck', '--pull', 'never']
    for key, value in service['environment'].items():
        args.extend(['--env', f'{key}={value}'])
    if service.get('entrypoint'):
        args.extend(['--entrypoint', service['entrypoint']])
    if service.get('artifact_root'):
        args.extend(['--mount', f'type=bind,source={service["artifact_root"]},'
                     'target=/plumb/artifacts,readonly'])
    return [*args, state['image_id'], *service['command']]
