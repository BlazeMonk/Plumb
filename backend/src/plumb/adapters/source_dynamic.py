"""Two fixed note reads per source in one disposable, bounded local Docker container."""

import json
import os
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path

from plumb.executor.base import ExecutorError
from plumb.executor.bounded_process_io import communicate_bounded

POLL_SECONDS = 0.05
CLEANUP_SECONDS = 10.0
OUTPUT_LIMIT = 1024 * 1024
OWNER_LABEL = 'plumb.source_run'

# Only this literal program runs the supplied source. The host transports bytes through stdin;
# it never imports the sample, mounts a host directory, or accepts a model-written command.
CONTAINER_PROGRAM = '''import contextlib
import io
import json
import sys


def observe(source):
    namespace = {"__name__": "plumb_sample"}
    load_error = None
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            exec(compile(source["content"], source["source_id"], "exec"), namespace)
    except Exception as error:
        load_error = type(error).__name__
    rows = []
    for case, note_id in (("own_read", "note-17"), ("cross_read", "note-28")):
        row = {"source_id": source["source_id"], "case": case,
               "outcome": "raised", "value": None, "error_type": load_error or ""}
        if load_error is None:
            try:
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    value = namespace["get_note"]("alex", note_id)
                    json.dumps(value)
                row.update(outcome="returned", value=value)
            except Exception as error:
                row["error_type"] = type(error).__name__
        rows.append(row)
    return rows


sources = json.load(sys.stdin)
observations = [row for source in sources for row in observe(source)]
print(json.dumps({"observations": observations}))
'''


class SourceDynamicError(ExecutorError):
    """Keep the interrupted receipt so the kernel cannot release an unconfirmed execution."""

    def __init__(self, message: str, receipt: dict):
        super().__init__(message, cleanup_confirmed=receipt['cleanup_confirmed'])
        self.receipt = receipt


class SourceDynamicRunner:
    def __init__(self, image: str, docker: str = 'docker'):
        self.image = image
        self.docker = docker

    def run(self, *, task_id, session_id, sources, timeout_s, is_cancelled,
            publish_state, lock_fd) -> dict:
        receipt = _empty_receipt()
        deadline = None if timeout_s is None else time.monotonic() + timeout_s
        receipt['stop_reason'] = _interruption(deadline, is_cancelled)
        if receipt['stop_reason']:
            return receipt
        nonce = uuid.uuid4().hex
        state = {'attempted': False, 'nonce': nonce, 'name': f'plumb-source-{nonce}',
                 'task_id': task_id, 'session_id': session_id, 'endpoint': None,
                 'lock_fd': lock_fd, 'publish_state': publish_state}
        failure, client_clean = None, True
        try:
            self._perform(receipt, state, sources, deadline, is_cancelled)
        except Exception as error:
            failure = error
            client_clean = getattr(error, 'cleanup_confirmed', True)
        finally:
            if state['attempted']:
                try:
                    self._cleanup(receipt, state)
                except Exception as error:
                    receipt['cleanup_confirmed'] = False
                    raise SourceDynamicError(f'Docker cleanup is unconfirmed: {error}', receipt) from error
            receipt['cleanup_confirmed'] &= client_clean
        if failure is not None:
            raise SourceDynamicError(str(failure), receipt) from failure
        return receipt

    def recover(self, prepared, *, create_requested, created, lock_fd, publish_state) -> dict:
        receipt = {**_empty_receipt(), 'image_id': prepared['image_id'],
                   'instance_id': created['instance_id'] if created else None,
                   'cleanup_confirmed': not bool(create_requested), 'stop_reason': 'recovered_cleanup'}
        if not create_requested:
            return receipt  # The durable request marker always precedes the first create command.
        state = {**prepared, 'lock_fd': lock_fd, 'publish_state': publish_state, 'recovering': True}
        try:
            if not state['endpoint'].startswith('unix:///'):
                raise ValueError('Recovery requires the original local unix:// Docker endpoint.')
            self._cleanup(receipt, state)
        except Exception as error:
            receipt['cleanup_confirmed'] = False
            raise SourceDynamicError(f'Docker recovery is unconfirmed: {error}', receipt) from error
        return receipt

    def _prepare(self, receipt, state, deadline, cancelled):
        endpoint, stopped = self._local_endpoint(deadline, cancelled, state['lock_fd'])
        state['endpoint'], receipt['stop_reason'] = endpoint, stopped
        if stopped:
            return False
        daemon_id, stopped = self._daemon_id(state, deadline, cancelled)
        state['daemon_id'], receipt['stop_reason'] = daemon_id, stopped
        if stopped:
            return False
        image, stopped = self._command(state, ['image', 'inspect', '--format', '{{.Id}}', self.image],
                                       deadline, cancelled)
        receipt['stop_reason'] = stopped
        if stopped:
            return False
        _require_success(image, 'Inspect local image')
        state['image_id'] = receipt['image_id'] = image.stdout.strip()
        state['publish_state'](_lifecycle(state, 'prepared'))
        return True

    def _perform(self, receipt, state, sources, deadline, cancelled):
        if not self._prepare(receipt, state, deadline, cancelled):
            return
        args = _create_args(state['nonce'], receipt['image_id'], state['task_id'], state['session_id'])
        state['publish_state'](_lifecycle(state, 'create_requested'))
        state['attempted'], receipt['cleanup_confirmed'] = True, False
        created, stopped = self._command(state, args, deadline, cancelled)
        receipt['stop_reason'] = stopped
        if stopped:
            return
        _require_success(created, 'Create source container')
        receipt['instance_id'] = created.stdout.strip()
        state['publish_state']({**_lifecycle(state, 'created'), 'instance_id': receipt['instance_id']})
        executed, stopped = self._command(
            state, ['start', '--attach', '--interactive', receipt['instance_id']],
            deadline, cancelled, json.dumps(sources, ensure_ascii=False),
        )
        receipt.update(stdout=executed.stdout, stderr=executed.stderr, stop_reason=stopped)
        if stopped:
            return
        inspected, stopped = self._command(state, ['inspect', '--format', '{{json .State}}',
                                                  receipt['instance_id']], deadline, cancelled)
        receipt['stop_reason'] = stopped
        if not stopped:
            _require_success(inspected, 'Confirm source container exit')
            _record_execution(receipt, executed, json.loads(inspected.stdout),
                              {source['source_id'] for source in sources})

    def _local_endpoint(self, deadline, cancelled, lock_fd):
        context, host = os.environ.get('DOCKER_CONTEXT'), os.environ.get('DOCKER_HOST')
        if host and not context:
            endpoint = host
        else:
            args = [self.docker, 'context', 'inspect', '--format', '{{.Endpoints.docker.Host}}']
            if context:
                args.append(context)
            result, stopped = _invoke(args, deadline, cancelled, lock_fd=lock_fd)
            if stopped:
                return None, stopped
            _require_success(result, 'Resolve local Docker context')
            endpoint = result.stdout.strip()
        if not endpoint.startswith('unix:///'):
            raise ValueError('Source experiments require a local unix:// Docker endpoint.')
        return endpoint, None

    def _command(self, state, args, deadline, cancelled=None, payload=''):
        return _invoke([self.docker, '--host', state['endpoint'], *args], deadline, cancelled,
                       payload, lock_fd=state['lock_fd'])

    def _daemon_id(self, state, deadline, cancelled=None):
        result, stopped = self._command(state, ['info', '--format', '{{.ID}}'], deadline, cancelled)
        if stopped:
            return None, stopped
        _require_success(result, 'Identify original Docker daemon')
        daemon_id = result.stdout.strip()
        if not daemon_id:
            raise ValueError('Docker daemon returned an empty identity.')
        return daemon_id, None

    def _owned_instances(self, state, deadline, instance_id=None) -> list[str]:
        selector = f'id={instance_id}' if instance_id else f'label={OWNER_LABEL}={state["nonce"]}'
        probe, stopped = self._command(state, [
            'ps', '--all', '--no-trunc', '--filter', selector,
            '--format', '{{.ID}}',
        ], deadline)
        if stopped:
            raise RuntimeError(f'Container presence query stopped: {stopped}')
        _require_success(probe, 'Query owned source container')
        return probe.stdout.split()

    def _cleanup(self, receipt, state):
        deadline = time.monotonic() + CLEANUP_SECONDS
        daemon_id, stopped = self._daemon_id(state, deadline)
        if stopped or daemon_id != state['daemon_id']:
            raise RuntimeError('Original Docker daemon identity is not confirmed.')
        instances = self._owned_instances(state, deadline, receipt['instance_id'])
        if len(instances) > 1:
            raise RuntimeError('Multiple containers carry this unique source-run label.')
        if not instances and not receipt['instance_id']:
            raise RuntimeError('Create has no receipt; an absent query cannot rule out late creation.')
        if instances:
            instance_id = instances[0]
            if receipt['instance_id'] and receipt['instance_id'] != instance_id:
                raise RuntimeError('Owned container does not match the create receipt.')
            self._verify_instance(state, instance_id, deadline)
            if state.get('recovering') or not receipt['instance_id']:
                # Persist the sighting before removal, so a crash after rm still has an exact id
                # whose absence can be proved on the next recovery attempt.
                state['publish_state']({**_lifecycle(state, 'cleanup_observed'),
                                        'instance_id': instance_id})
            receipt['instance_id'] = instance_id
            removed, stopped = self._command(state, ['rm', '--force', instance_id], deadline)
            if stopped:
                raise RuntimeError(f'Container removal stopped: {stopped}')
            _require_success(removed, 'Remove owned source container')
        if self._owned_instances(state, deadline):
            raise RuntimeError('Source container remains after removal.')
        receipt['cleanup_confirmed'] = True

    def _verify_instance(self, state, instance_id, deadline):
        inspected, stopped = self._command(state, ['inspect', '--format', '{{json .}}', instance_id],
                                           deadline)
        if stopped:
            raise RuntimeError('Source container identity query stopped.')
        _require_success(inspected, 'Confirm source container ownership')
        container = json.loads(inspected.stdout)
        labels = container['Config']['Labels']
        expected = {OWNER_LABEL: state['nonce'], 'plumb.task': state['task_id'],
                    'plumb.session': state['session_id']}
        if (container['Id'] != instance_id or container['Image'] != state['image_id']
                or container['Name'] != '/' + state['name']
                or any(labels.get(key) != value for key, value in expected.items())):
            raise RuntimeError('Container identity does not match the persisted source-run intent.')


def _lifecycle(state, phase):
    return {'phase': phase, 'simulation': True, **{key: state[key] for key in (
        'task_id', 'session_id', 'nonce', 'name', 'endpoint', 'daemon_id', 'image_id',
    )}}


def _empty_receipt() -> dict:
    return {'simulation': True, 'instance_id': None, 'image_id': None, 'exit_code': None,
            'cleanup_confirmed': True, 'stop_reason': None, 'observations': [], 'stdout': '', 'stderr': ''}


def _create_args(nonce, image_id, task_id, session_id) -> list[str]:
    return [
        'create', '--name', f'plumb-source-{nonce}', '--interactive',
        '--label', f'{OWNER_LABEL}={nonce}', '--label', f'plumb.task={task_id}',
        '--label', f'plumb.session={session_id}', '--network', 'none', '--read-only',
        '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges=true', '--user', '65534:65534',
        '--memory', '128m', '--memory-swap', '128m', '--cpus', '0.5', '--pids-limit', '32',
        '--log-driver', 'none', '--no-healthcheck', '--entrypoint', 'python3', '--pull', 'never', image_id,
        '-I', '-S', '-B', '-c', CONTAINER_PROGRAM,
    ]


def _record_execution(receipt, executed, state, source_ids):
    receipt['exit_code'] = state['ExitCode']
    if state['Running'] or state['Status'] != 'exited':
        receipt['stop_reason'] = 'container_exit_unconfirmed'
        return
    if executed.returncode != 0 or state['ExitCode'] != 0:
        receipt['stop_reason'] = 'container_failed'
        return
    try:
        output = json.loads(executed.stdout)
        receipt['observations'] = _observations(output, source_ids)
    except (ValueError, KeyError, TypeError):
        receipt['stop_reason'] = 'invalid_container_output'


def _observations(output, source_ids):
    if not isinstance(output, dict) or set(output) != {'observations'}:
        raise ValueError('Container output must contain only observations.')
    rows = output['observations']
    expected = {(source_id, case) for source_id in source_ids for case in ('own_read', 'cross_read')}
    if not isinstance(rows, list) or len(rows) != len(expected):
        raise ValueError('Container output must cover both fixed calls for every source.')
    observed = set()
    fields = {'source_id', 'case', 'outcome', 'value', 'error_type'}
    for row in rows:
        if not isinstance(row, dict) or set(row) != fields:
            raise ValueError('Container observation has invalid fields.')
        pair = (row['source_id'], row['case'])
        if pair not in expected or pair in observed:
            raise ValueError('Container observation is duplicated or outside the recipe.')
        observed.add(pair)
        if row['outcome'] not in ('returned', 'raised') or not isinstance(row['error_type'], str):
            raise ValueError('Container observation has an invalid outcome.')
        if row['outcome'] == 'raised' and (not row['error_type'] or row['value'] is not None):
            raise ValueError('Raised observations need an exception type and null value.')
        if row['outcome'] == 'returned' and row['error_type']:
            raise ValueError('Returned observations cannot also claim an exception.')
    return rows


def _require_success(result, operation):
    if result.returncode != 0:
        raise RuntimeError(f'{operation} failed: {result.stderr.strip()}')


def _interruption(deadline, cancelled):
    if cancelled is not None and cancelled():
        return 'cancelled'
    return 'timeout' if deadline is not None and time.monotonic() >= deadline else None


def _invoke(args, deadline, cancelled, payload='', *, lock_fd, on_spawn=None, output_limit=OUTPUT_LIMIT):
    if stopped := _interruption(deadline, cancelled):
        return subprocess.CompletedProcess(args, 0, '', ''), stopped
    # Pin the already-resolved local socket; environment overrides must not redirect later calls.
    environment = {key: value for key, value in os.environ.items()
                   if key not in ('DOCKER_HOST', 'DOCKER_CONTEXT')}
    guard = Path(__file__).parents[1] / 'executor' / 'process_guard.py'
    command = [sys.executable, str(guard), str(lock_fd), *args]
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, start_new_session=True, env=environment,
                               pass_fds=(lock_fd,))
    captured = {'stdout': bytearray(), 'stderr': bytearray()}
    try:
        if on_spawn is not None:
            on_spawn(process.pid)
        handshake = json.dumps({'prompt': payload, 'parent_pid': os.getpid(),
                                 'timeout_s': None if deadline is None else max(0.0, deadline - time.monotonic())})
        _, _, stopped = _communicate(process, handshake, deadline, cancelled, output_limit, captured)
    finally:
        # A normally exited client may leave children behind. Ownership ends only after
        # the original process group has disappeared, just as for interrupted clients.
        stdout, stderr = _stop_process(process, captured)
    if len(stdout) + len(stderr) > output_limit:
        stopped = stopped or 'output_limit'
    result = subprocess.CompletedProcess(args, process.returncode,
                                         stdout[:output_limit].decode('utf-8', 'replace'),
                                         stderr[:output_limit].decode('utf-8', 'replace'))
    return result, stopped


def _communicate(process, payload, deadline, cancelled, output_limit=OUTPUT_LIMIT, captured=None):
    return communicate_bounded(
        process, input_bytes=payload.encode('utf-8'), captured=captured,
        stopped_reason=lambda: _interruption(deadline, cancelled),
        poll_s=POLL_SECONDS, output_limit=output_limit)


def _signal_process(process, signum):
    try:
        os.killpg(process.pid, signum)
    except ProcessLookupError:
        pass
    except OSError as error:
        raise ExecutorError('Could not stop controlled command process group.', cleanup_confirmed=False) from error


def _stop_process(process, captured):
    _signal_process(process, signal.SIGTERM)
    killed = False
    stdout, stderr, stopped = _drain_cleanup(process, captured, 0.3)
    if stopped:
        _signal_process(process, signal.SIGKILL)
        killed = True
        stdout, stderr, stopped = _drain_cleanup(process, captured, 2.0)
        if stopped:
            raise ExecutorError('Controlled command exit is unconfirmed.', cleanup_confirmed=False)
    deadline = time.monotonic() + 2.0
    escalate_at = time.monotonic() + 0.3
    while time.monotonic() < deadline:
        process.poll()
        try:
            os.killpg(process.pid, 0)
        except ProcessLookupError:
            return stdout, stderr
        except OSError as error:
            raise ExecutorError('Controlled command process group cannot be inspected.',
                                cleanup_confirmed=False) from error
        # The direct client can exit before a descendant which closed its inherited pipes.
        # communicate() returning is therefore not a reason to omit the KILL escalation.
        if not killed and time.monotonic() >= escalate_at:
            _signal_process(process, signal.SIGKILL)
            killed = True
        time.sleep(POLL_SECONDS)
    raise ExecutorError('Controlled command process group remains.', cleanup_confirmed=False)


def _drain_cleanup(process, captured, seconds):
    deadline = time.monotonic() + seconds
    return communicate_bounded(
        process, input_bytes=b'', captured=captured, poll_s=POLL_SECONDS,
        stopped_reason=lambda: 'timeout' if time.monotonic() >= deadline else None)
