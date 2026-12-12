"""Regression for host-classified read-only lab operations.

These tests intentionally use only the fixed command grammar and lock-selection
boundaries; they do not treat a model's claim of safety as authoritative.
"""

from contextlib import contextmanager
import base64
import json
import subprocess
import sys
from pathlib import Path
import io
import os
import tarfile
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from plumb.contracts.lab import LabAuthorization
from plumb.executor.base import ExecutorError
from plumb.kernel.ids import IdSequencer
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.store import KernelStore
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.persistence.write_gate import RepositoryBusy
from plumb.service import lab as lab_service
from plumb.service.lab import LabService
from plumb.service import material_index
from plumb.service.lab_effects import (
    LabEffect, RUNTIME_OBSERVATION, SHARED_OR_UNKNOWN, SOURCE_READ, fixed_read_plan,
    operation_effect, run_effect)
from plumb.service.lab_resources import LabCallContext
from plumb.workflow.prerequisites import environment_epoch
from plumb.kernel.retry_receipts import mutation_receipts, recovery_blocker
from plumb.adapters import lab_runner
from plumb.service.tool_runtime import HostTools


class LabEffectTest(unittest.TestCase):
    def test_fixed_read_commands_use_the_shared_effect(self):
        for command in (
            'sha256sum /product/app.jar',
            'sha256sum -- /product/app.jar',
            'wc -c /product/app.jar',
            'wc -c -- /product/app.jar',
            'stat -c %s /product/app.jar',
            'stat -c %s -- /product/app.jar',
            'grep -n needle /product/logs/server.log',
            'grep -i -E "needle other" /product/logs/server.log',
            'grep -n needle',
        ):
            with self.subTest(command):
                effect = run_effect(command)
                self.assertTrue(effect.source_read)
                self.assertEqual(effect.classification, SOURCE_READ)

    def test_shell_mutations_and_unknown_shapes_stay_exclusive(self):
        for command in (
            'touch /product/new-file',
            'sha256sum /product/app.jar; touch /product/new-file',
            'sha256sum /product/app.jar && cat /product/other.jar',
            'sha256sum /product/app.jar > /tmp/hash',
            'sha256sum $(cat /product/path-list)',
            'sha256sum /product/app.jar | sha256sum',
            'sha256sum relative/app.jar',
            'sha256sum /product/../secret',
            'sha256sum /product/app.jar /product/*',
            'sha256sum --tag /product/app.jar',
            'sha256sum /product/app.jar "" --check /product/other',
            'sha256sum',
        ):
            with self.subTest(command):
                effect = run_effect(command)
                self.assertTrue(effect.shared_or_unknown)
                self.assertEqual(effect.classification, SHARED_OR_UNKNOWN)

    def test_fixed_host_read_tools_are_source_reads_and_bad_arguments_stay_unknown(self):
        for name in ('plumb_lab_read', 'plumb_lab_inspect', 'plumb_lab_material',
                     'plumb_session_read'):
            with self.subTest(name):
                self.assertTrue(operation_effect(name, {}).source_read)
        for arguments in (None, {}, {'command': 'sha256sum /product/app.jar'}):
            with self.subTest(arguments):
                self.assertTrue(operation_effect('plumb_lab_run', arguments).source_read
                                if isinstance(arguments, dict) and 'command' in arguments
                                else operation_effect('plumb_lab_run', arguments).shared_or_unknown)

    def test_source_read_commands_emulate_a_exact_fixed_argv_plan(self):
        cases = {
            'sha256sum /a /b': {'program': 'sha256sum', 'paths': ['/a', '/b']},
            'sha256sum -- /a': {'program': 'sha256sum', 'paths': ['/a']},
            'wc -c /a': {'program': 'wc', 'paths': ['/a']},
            'stat -c %s /a': {'program': 'stat', 'paths': ['/a']},
            'grep -i -n needle /a': {'program': 'grep', 'pattern': 'needle', 'path': '/a',
                                     'flags': ['-i', '-n']},
        }
        for command, expected in cases.items():
            with self.subTest(command):
                self.assertEqual(fixed_read_plan(command), expected)
        self.assertIsNone(fixed_read_plan('touch /a'))

    def test_fixed_read_scripts_are_source_reads_with_exact_plans(self):
        actual_sca_script = r"""set -o pipefail
ARCHIVE=/home/product/task-29-6075260321f8/sessions/sess-523/out/akana.tar.gz
printf '%s\n' '--- runtime release/version files ---'
tar -tzf "$ARCHIVE" | grep -E '(^|/)(release|VERSION|version|\.version|manifest\.mf|pom\.(xml|properties))$' | grep -v '/man/' | sort
printf '%s\n' '--- product instance selected metadata ---'
tar -tzf "$ARCHIVE" | grep -E '^opt/akana_sw/sm8/instances/akana-pm/.*\.properties$' | sort
"""
        actual_api_script = (
            "tar -tzf /home/product/task-28-0f946b8ab17e/sessions/sess-477/out/target.tar.gz | "
            "grep -Ei '\\.jar$' | grep -Ei '(http|web|servlet|console|service)' | sort")
        for command in (actual_sca_script, actual_api_script):
            with self.subTest(command.splitlines()[0]):
                effect = run_effect(command)
                self.assertTrue(effect.source_read)
                plan = fixed_read_plan(command)
                self.assertEqual(plan['version'], 1)
                self.assertEqual(plan['program'], 'fixed_script')
                self.assertTrue(plan['commands'])
                self.assertTrue(all(isinstance(argv, list) for pipeline in plan['commands'] for argv in pipeline))

        self.assertIsInstance(fixed_read_plan(actual_sca_script)['pipefail'], bool)

    def test_script_mutations_and_unknown_shell_shapes_stay_exclusive(self):
        for command in (
            "set -o pipefail\ntouch /product/new-file",
            "printf '%s\\n' label > /tmp/label",
            "ARCHIVE=/product/archive.tar.gz\ntar -xzf \"$ARCHIVE\"",
            "sh -c 'tar -tzf /product/archive.tar.gz'",
            "ARCHIVE=/product/archive.tar.gz\ntar -tzf $ARCHIVE",
            "printf '%s\\n' label; touch /product/new-file",
            "printf '%s\\n' `cat /product/label`",
            "tar -tzf /product/archive.tar.gz | grep -E x < /product/input",
        ):
            with self.subTest(repr(command)):
                effect = run_effect(command)
                self.assertTrue(effect.shared_or_unknown)
                self.assertEqual(effect.classification, SHARED_OR_UNKNOWN)
                self.assertIsNone(fixed_read_plan(command))

    def test_lab_run_passes_the_fixed_argv_plan_to_the_transport(self):
        service = LabService.__new__(LabService)
        captured = {}

        class FixtureTransport:
            def run(self, command, cwd, **kwargs):
                captured.update(command=command, cwd=cwd, **kwargs)
                return {'status': 'succeeded', 'stdout': '', 'stderr': '', 'exit_code': 0}

        def perform(_grant, _node, operation, request, invoke, **_kwargs):
            self.assertEqual(operation, 'run')
            invoke(FixtureTransport(), 'operation')
            return {'status': 'succeeded'}

        service._grant = lambda *_: (SimpleNamespace(
            task_id='task', remote_paths=('/product',), workdir='/product',
          receipt_path=lambda operation_id, session_id=None: '/tmp/lab/operation.json',
            node={'product_dir': '/product'}, allow_setup=True), SimpleNamespace())
        service._perform = perform
        service.run('task', 'sha256sum /product/app.jar')
        self.assertEqual(captured['source_read'],
                         {'program': 'sha256sum', 'paths': ['/product/app.jar']})
        self.assertEqual(captured['execution_timeout_s'],
                         lab_service.DEFAULT_LAB_EXECUTION_TIMEOUT_SECONDS)
        captured.clear()
        service.run('task', 'touch /product/change')
        self.assertNotIn('source_read', captured)
        self.assertEqual(captured['execution_timeout_s'],
                         lab_service.DEFAULT_LAB_EXECUTION_TIMEOUT_SECONDS)

    def test_shared_held_context_cannot_execute_unknown_operations(self):
        service = LabService.__new__(LabService)
        service._perform_owned = lambda *_args, **_kwargs: {'status': 'succeeded'}
        grant, node = LabAuthorization('task', {}, ()), SimpleNamespace()
        command, effect = 'touch /product/change', run_effect('touch /product/change')
        shared = LabCallContext('task', 'work', 'agent', 'session',
                                resource_held=True, resource_lock='shared')
        with self.assertRaises(ValueError):
            LabService._perform(service, grant, node, 'run', {'command': command}, None,
                                context=shared, effect=effect)
        exclusive = LabCallContext('task', 'work', 'agent', 'session',
                                   resource_held=True, resource_lock='exclusive')
        self.assertEqual(LabService._perform(service, grant, node, 'run', {'command': command}, None,
                                            context=exclusive, effect=effect), {'status': 'succeeded'})

    def test_fixed_source_read_runner_uses_an_exact_argv_not_shell(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'source.bin'
            source.write_bytes(b'fixture')
            plan = {'program': 'wc', 'paths': [str(source)]}
            process = lab_runner.source_read_process(plan, directory, {})
            stdout, stderr = process.communicate(timeout=10)
        self.assertEqual(process.returncode, 0, stderr)
        self.assertEqual(stdout.decode().strip().split()[0], str(7))

    def test_execution_deadline_terminates_the_command_process_group(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory) / 'workspace'
            (workspace / 'logs').mkdir(parents=True, mode=0o700)
            process = subprocess.Popen(['sleep', '5'], start_new_session=True,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            request = {'command': 'sleep 5', 'cwd': directory, 'execution_timeout_s': 0.05,
                       'runtime': {'workspace': str(workspace), 'session_id': 'session',
                                   'operation_id': 'operation'}}
            with patch.object(lab_runner, 'watch_input', lambda *_args, **_kwargs: None):
                outcome = lab_runner.execute(process, request, execution_timeout_s=0.05)

        self.assertTrue(outcome['timed_out'])
        self.assertEqual(outcome['error_code'], 'command_timeout')
        self.assertIn('execution deadline', outcome['error'])
        self.assertEqual(outcome['effective_execution_timeout_s'], 0.05)
        self.assertLess(outcome['elapsed_s'], 5)
        self.assertTrue(outcome['cleanup_confirmed'])
        self.assertIsNotNone(process.poll())
        self.assertNotEqual(process.poll(), 0)

    def test_indexed_material_scan_uses_module_deadline_constant(self):
        captured = {}

        class FixtureTransport:
            def run(self, command, cwd, **kwargs):
                captured.update(kwargs)
                return {'status': 'failed'}

        def perform(_grant, _node, operation, _request, invoke, **_kwargs):
            self.assertEqual(operation, 'material_index')
            invoke(FixtureTransport(), 'operation')
            return {'status': 'failed'}

        lab = SimpleNamespace(
            store=SimpleNamespace(),
            _receipt_path=lambda *_args: '/tmp/lab/receipt.json',
            _cancelled=lambda *_args: (lambda: False),
            _perform=perform,
        )
        grant = SimpleNamespace(task_id='task', workdir='/product')
        node = SimpleNamespace(python='python3')
        context = SimpleNamespace(task_id='task', session_id='session')

        with patch.object(material_index, 'source_revision', lambda *_args: 1), \
             patch.object(material_index, 'resolve_index',
                          lambda *_args, **_kwargs: ('index', '/tmp/index.sqlite')):
            result = material_index.inspect_indexed(
                lab, grant, node, '/product/archive.tar.gz', None, 0, None,
                scan_profile='bounded', cancelled=None, on_output=None, context=context)

        self.assertEqual(result, {'status': 'failed'})
        self.assertEqual(captured['execution_timeout_s'],
                         lab_service.DEFAULT_LAB_EXECUTION_TIMEOUT_SECONDS)

    def test_invalid_execution_timeouts_are_refused_before_submission(self):
        for timeout in (-1, 0, 0.001, 3601, '15', True):
            with self.subTest(repr(timeout)):
                with self.assertRaisesRegex(ValueError, 'execution_timeout_s'):
                    lab_service._validated_execution_timeout_seconds(timeout)

    def test_fixed_source_read_runner_executes_when_sent_as_python_c(self):
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory) / 'inline-runner.tar.gz'
            with tarfile.open(archive, 'w:gz') as source:
                payload = io.BytesIO(b'fixture text')
                info = tarfile.TarInfo('opt/akana/alpha.txt')
                info.size = len(payload.getvalue())
                source.addfile(info, payload)

            command = rf"""set -o pipefail
printf '%s\n' '--- python -c runner ---'
tar -tzf {archive} | grep -E '\.txt$' | sort
"""
            plan = fixed_read_plan(command)
            receipt_path = Path(directory) / 'receipt.json'
            envelope = {
                'runner_protocol': lab_runner.PROTOCOL,
                'operation_id': 'inline-python-c',
                'receipt_path': str(receipt_path),
            }
            request = {'command': command, 'cwd': directory, 'source_read': plan}
            runner_source = Path(lab_runner.__file__).read_text(encoding='utf-8')
            process = subprocess.Popen(
                [sys.executable, '-u', '-c', runner_source, json.dumps(envelope)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            process.stdin.write((json.dumps(request) + '\n').encode('utf-8'))
            process.stdin.flush()
            lines = []
            for _ in range(20):
                line = process.stdout.readline()
                if not line:
                    break
                lines.append(line)
                if json.loads(line).get('event') == 'finished':
                    break
            process.stdin.close()
            stderr = process.stderr.read()
            stdout = b''.join(lines)
            returncode = process.wait(timeout=20)
            events = [json.loads(line) for line in stdout.splitlines() if line]
            output = b''.join(base64.b64decode(event['data'])
                              for event in events if event.get('event') == 'stdout')
            receipt_body = json.loads(receipt_path.read_text(encoding='utf-8'))

        self.assertEqual(returncode, 0, stderr.decode('utf-8', 'replace'))
        self.assertIn(b'--- python -c runner ---', output)
        self.assertIn(b'opt/akana/alpha.txt', output)
        self.assertEqual(receipt_body['runner_protocol'], lab_runner.PROTOCOL)
        self.assertEqual(receipt_body['operation_id'], 'inline-python-c')
        self.assertEqual(receipt_body['event'], 'finished')
        self.assertEqual(receipt_body['exit_code'], 0)
        self.assertTrue(receipt_body['cleanup_confirmed'])

    def test_fixed_source_read_runner_executes_a_tar_pipeline_without_shell(self):
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory) / 'fixture.tar.gz'
            with tarfile.open(archive, 'w:gz') as source:
                for name, content in (
                        ('opt/akana/alpha.txt', b'fixture text'),
                        ('opt/akana/beta.py', b'print("disabled")')):
                    payload = io.BytesIO(content)
                    info = tarfile.TarInfo(name)
                    info.size = len(content)
                    source.addfile(info, payload)
            command = rf"""set -o pipefail
ARCHIVE={archive}
printf '%s\n' '--- selected files ---'
tar -tzf "$ARCHIVE" | grep -E '\.txt$' | sort
"""
            plan = fixed_read_plan(command)
            self.assertEqual(plan['program'], 'fixed_script')
            process = lab_runner.source_read_process(plan, directory, {})
            stdout, stderr = process.communicate(timeout=20)
        self.assertEqual(process.returncode, 0, stderr)
        self.assertIn(b'--- selected files ---', stdout)
        self.assertIn(b'opt/akana/alpha.txt', stdout)
        self.assertNotIn(b'opt/akana/beta.py', stdout)

    def test_runtime_paths_binds_session_suffix_to_the_submission_root(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory) / 'workspace'
            runtime = {'workspace': str(workspace), 'session_id': 'sess-1164',
                       'operation_id': 'operation'}
            paths = lab_runner.runtime_paths(runtime)
            self.assertEqual(paths['out'], str(workspace / 'out'))
            for name in ('work', 'out'):
                alias = workspace / f'{name}-sess-1164'
                self.assertTrue(alias.is_symlink())
                self.assertEqual(os.readlink(alias), name)
                self.assertTrue((workspace / name).is_dir())
            output = workspace / 'out-sess-1164' / 'report.md'
            output.write_text('fixture', encoding='utf-8')
            self.assertEqual((workspace / 'out' / 'report.md').read_text(encoding='utf-8'),
                             'fixture')

            # Repeated host setup is idempotent and does not replace the existing alias.
            lab_runner.runtime_paths(runtime)
            self.assertEqual(os.readlink(workspace / 'out-sess-1164'), 'out')

    def test_runtime_paths_rejects_a_conflicting_session_alias(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory) / 'workspace'
            workspace.mkdir()
            (workspace / 'out').mkdir(mode=0o700)
            conflicting = workspace / 'out-sess-1164'
            conflicting.mkdir()
            with self.assertRaisesRegex(ValueError, 'session_output_layout_conflict'):
                lab_runner.runtime_paths({'workspace': str(workspace),
                                           'session_id': 'sess-1164',
                                           'operation_id': 'operation'})
            self.assertTrue(conflicting.is_dir())

            wrong_link = workspace / 'work-sess-1164'
            (workspace / 'work').mkdir(mode=0o700, exist_ok=True)
            wrong_link.unlink(missing_ok=True)
            wrong_link.symlink_to('elsewhere', target_is_directory=True)
            with self.assertRaisesRegex(ValueError, 'session_output_layout_conflict'):
                lab_runner.runtime_paths({'workspace': str(workspace),
                                           'session_id': 'sess-1164',
                                           'operation_id': 'operation'})
            self.assertEqual(os.readlink(wrong_link), 'elsewhere')

    def test_runtime_paths_rejects_a_non_directory_submission_root(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory) / 'workspace'
            workspace.mkdir(parents=True)
            submission_root = workspace / 'out'
            submission_root.write_text('not a directory', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'session_output_layout_conflict'):
                lab_runner.runtime_paths({'workspace': str(workspace),
                                           'session_id': 'sess-1164',
                                           'operation_id': 'operation'})
            self.assertEqual(submission_root.read_text(encoding='utf-8'), 'not a directory')

    def test_runtime_paths_rejects_host_injected_session_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory) / 'workspace'
            workspace.mkdir()
            for session_id in ('', '../escape'):
                with self.subTest(repr(session_id)):
                    with self.assertRaisesRegex(ValueError, 'session_output_layout_conflict'):
                        lab_runner.runtime_paths({'workspace': str(workspace),
                                                  'session_id': session_id,
                                                  'operation_id': 'operation'})

    def test_source_read_initializes_private_output_paths_without_unrestricted_runtime(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory) / 'workspace'
            request = {'command': 'wc -c /product/a',
                       'cwd': str(workspace / 'work'),
                       'runtime': {'workspace': str(workspace), 'session_id': 'session',
                                   'operation_id': 'operation'},
                       'source_read': {'program': 'wc', 'paths': ['/product/a']}}
            with patch.object(lab_runner, 'runtime_environment') as unrestricted, \
                    patch.object(lab_runner, 'source_read_process', return_value=object()), \
                    patch.object(lab_runner, 'execute', return_value={}), \
                    patch.object(lab_runner, 'receipt'):
                lab_runner.run(request)
                self.assertFalse(unrestricted.called)
            self.assertTrue((workspace / 'logs').is_dir())
            self.assertTrue((workspace / 'tmp').is_dir())
            for name in ('work', 'out'):
                self.assertEqual(os.readlink(workspace / f'{name}-session'), name)
            environment = lab_runner.source_read_environment(request['runtime'])
            self.assertEqual(environment['PATH'], lab_runner.SOURCE_READ_PATH)
            self.assertEqual(environment['TMPDIR'], str(workspace / 'tmp'))
            self.assertNotIn('PLUMB_SESSION_ID', environment)

    def test_source_read_run_does_not_begin_a_material_generation_change(self):
        host = object.__new__(HostTools)
        request = SimpleNamespace(task_id='task')
        effect = run_effect('sha256sum /product/app.jar')
        self.assertEqual(HostTools._begin_change(host, request, 'plumb_lab_run', {}, 42, effect), 42)

    def test_resource_uses_shared_for_source_read_and_exclusive_for_unknown(self):
        host = object.__new__(HostTools)
        request = SimpleNamespace(is_cancelled=lambda: False)
        grant = {'node': {'node_id': 'fixture'}}
        owner = LabCallContext('task', 'work', 'agent', 'session')
        observed = []

        @contextmanager
        def fake_owned_resource(_self, _owner, name, exclusive, cancelled, on_wait=None):
            observed.append((name, exclusive, bool(cancelled())))
            yield owner

        with patch.object(HostTools, '_owned_resource', fake_owned_resource):
            for command, expected in (
                    ('sha256sum /product/app.jar', False),
                    ('touch /product/change', True)):
                effect = run_effect(command)
                with HostTools._resource(host, request, grant, 'plumb_lab_run', owner, effect):
                    pass
        self.assertEqual([(name, exclusive, False) for name, exclusive, _ in observed], [
            ('plumb_lab_run', False, False), ('plumb_lab_run', True, False)])

    def test_finish_call_records_environment_only_for_unknown_lab_runs(self):
        host = object.__new__(HostTools)
        host.environment = SimpleNamespace(observations=[], observe_result=(
            lambda task_id, work, name, result, evidence_id, generation, *, store=None, arguments=None:
            host.environment.observations.append(name)))
        host._owner = lambda _request: LabCallContext('task', 'work', 'agent', 'session')
        host._work = lambda _request: SimpleNamespace(expert_id='expert', work_order_id='work')
        host._raise_node_dependency = lambda result: None
        host.ids = IdSequencer()
        request = SimpleNamespace(task_id='task', session_dir='/sessions/session',
                                  publish_runtime=None)

        with tempfile.TemporaryDirectory() as directory:
            host.store = KernelStore(Repository(Path(directory) / 'store.db'))
            for command, expected_count in (
                    ('sha256sum /product/app.jar', 0),
                    ('touch /product/change', 1)):
                with self.subTest(command):
                    effect = run_effect(command)
                    host._record = lambda task_id, name, args, result, **kwargs: (
                        'evidence', {**result, 'host_observation_id': kwargs['observation_id']},
                        {'call_id': 'call', 'kind': 'host_tool',
                                                 'evidence_id': 'evidence'})
                    host.store._repo.save('host_tool_calls', f'record-{expected_count}', {
                        'task_id': 'task', 'work_order_id': 'work', 'agent_id': 'agent',
                        'session_id': 'session', 'call_id': 'call', 'name': 'plumb_lab_run',
                        'arguments': {'command': command}, 'status': 'running',
                        'operation_effect': effect.as_dict()}, 0)
                    host.environment.observations.clear()
                    result = {'status': 'succeeded', 'cleanup_confirmed': True}
                    HostTools._finish_call(
                        host, request, 'plumb_lab_run', {'command': command}, 'call',
                        f'record-{expected_count}', 7, result, True, effect)
                    self.assertEqual(len(host.environment.observations), expected_count)
                    self.assertEqual(result['cleanup_confirmed'], True)



class HostToolSettlementTest(unittest.TestCase):
    @staticmethod
    def _host(store, *, record_calls):
        host = object.__new__(HostTools)
        host.store = store
        host._owner = lambda _request: LabCallContext(
            'task', 'work', 'agent', 'session')
        host._work = lambda _request: SimpleNamespace(
            expert_id='cexpert', work_order_id='work')
        host.environment = SimpleNamespace(observations=[], observe_result=(
            lambda *_args, **_kwargs: None))
        host.ids = IdSequencer()
        host._raise_node_dependency = lambda _result: None

        def record(*_args, **_kwargs):
            record_calls.append(_args)
            observation_id = _kwargs['observation_id']
            return (observation_id, {'status': 'succeeded'},
                    {'call_id': 'call', 'kind': 'host_tool',
                     'evidence_id': observation_id})

        host._record = record
        return host

    @staticmethod
    def _request():
        return SimpleNamespace(task_id='task',
                               session_dir='/sessions/session', publish_runtime=None)

    @staticmethod
    def _running_row():
        owner = LabCallContext('task', 'work', 'agent', 'session').ownership()
        return {**owner, 'call_id': 'call',
                'name': 'plumb_observations', 'arguments': {'evidence_id': 'evidence'},
                'status': 'running', 'environment_generation': 7,
                'operation_effect': operation_effect(
                    'plumb_observations', {'evidence_id': 'evidence'}).as_dict()}

    def test_finish_uses_the_current_running_revision_and_replays_repeated_finalize(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            row = self._running_row()
            store._repo.save('host_tool_calls', 'record', row, 0)
            # Simulate a call intent advanced by another persisted update. The original
            # implementation hard-coded expected_revision=1 and lost this receipt.
            store._repo.save('host_tool_calls', 'record', row, 1)
            record_calls = []
            host = self._host(store, record_calls=record_calls)
            effect = operation_effect('plumb_observations', {'evidence_id': 'evidence'})
            result = HostTools._finish_call(
                host, self._request(), 'plumb_observations', {'evidence_id': 'evidence'},
                'call', 'record', 7, {'status': 'succeeded'}, True, effect)

            _, revision = store._repo.load('host_tool_calls', 'record')
            self.assertEqual(revision, 3)
            self.assertEqual(result['evidence_ids'], ['host-observation-1'])
            self.assertEqual(len(record_calls), 1)

            replay = HostTools._finish_call(
                host, self._request(), 'plumb_observations', {'evidence_id': 'evidence'},
                'call', 'record', 7, {'status': 'succeeded'}, True, effect)
            self.assertEqual(replay, result)
            self.assertEqual(len(record_calls), 1)
            self.assertEqual(store._repo.load('host_tool_calls', 'record')[1], 3)

    def test_missing_call_intent_cannot_be_upserted(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            record_calls = []
            host = self._host(store, record_calls=record_calls)
            effect = operation_effect('plumb_observations', {'evidence_id': 'evidence'})
            with self.assertRaisesRegex(ExecutorError, '(?i)host tool call intent'):
                HostTools._finish_call(
                    host, self._request(), 'plumb_observations',
                    {'evidence_id': 'evidence'}, 'call', 'record', 7,
                    {'status': 'succeeded'}, True, effect)
            self.assertEqual(record_calls, [])

    def test_repeated_finalize_rejects_different_arguments(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            row = self._running_row()
            store._repo.save('host_tool_calls', 'record', row, 0)
            record_calls = []
            host = self._host(store, record_calls=record_calls)
            effect = operation_effect('plumb_observations', {'evidence_id': 'evidence'})
            HostTools._finish_call(
                host, self._request(), 'plumb_observations', {'evidence_id': 'evidence'},
                'call', 'record', 7, {'status': 'succeeded'}, True, effect)
            with self.assertRaises(ExecutorError):
                HostTools._finish_call(
                    host, self._request(), 'plumb_observations',
                    {'evidence_id': 'other'}, 'call', 'record', 7,
                    {'status': 'succeeded'}, True, effect)
            self.assertEqual(len(record_calls), 1)

    def test_finalize_persistence_busy_retries_without_a_second_tool_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            row = self._running_row()
            store._repo.save('host_tool_calls', 'record', row, 0)
            record_calls = []
            host = self._host(store, record_calls=record_calls)
            original_transaction = store.transaction
            attempts = []

            @contextmanager
            def transaction(*_args, **_kwargs):
                attempts.append('transaction')
                if len(attempts) == 1:
                    raise RepositoryBusy('fixture admission deadline')
                with original_transaction() as yielded:
                    yield yielded

            store.transaction = transaction
            effect = operation_effect('plumb_observations', {'evidence_id': 'evidence'})
            result = HostTools._finish_call(
                host, self._request(), 'plumb_observations', {'evidence_id': 'evidence'},
                'call', 'record', 7, {'status': 'succeeded'}, True, effect)

            self.assertEqual(result['evidence_ids'], ['host-observation-1'])
            self.assertEqual(len(record_calls), 1)
            self.assertEqual(store._repo.load('host_tool_calls', 'record')[0]['status'],
                             'finished')

    def test_finalize_rechecks_a_row_that_finished_after_the_outer_read(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            row = self._running_row()
            store._repo.save('host_tool_calls', 'record', row, 0)
            record_calls = []
            host = self._host(store, record_calls=record_calls)
            effect = operation_effect('plumb_observations', {'evidence_id': 'evidence'})
            expected = {'status': 'succeeded',
                        'evidence_ids': ['host-observation-1']}
            original_transaction = store.transaction

            @contextmanager
            def transaction(*_args, **_kwargs):
                with original_transaction() as yielded:
                    current, revision = yielded._repo.load('host_tool_calls', 'record')
                    yielded._repo.save('host_tool_calls', 'record', {
                        **current, 'status': 'finished', 'result': expected,
                        'raw_result': {'status': 'succeeded'}}, revision)
                    yield yielded

            store.transaction = transaction
            result = HostTools._finish_call(
                host, self._request(), 'plumb_observations', {'evidence_id': 'evidence'},
                'call', 'record', 7, {'status': 'succeeded'}, True, effect)

            self.assertEqual(result, expected)
            self.assertEqual(len(record_calls), 1)
            self.assertEqual(store._repo.load('host_tool_calls', 'record')[0]['status'],
                             'finished')
            self.assertEqual(store._repo.list_collection('events'), [])

    def test_cleanup_invalidation_joins_the_yielded_transaction_store(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            store._repo.save('lab_environments', 'task', {
                'task_id': 'task', 'status': 'ready', 'generation': 8,
                'verification': {'ready': True, 'checks': []}, 'blockers': [],
                'evidence_ids': [], 'material_ready': True,
                'material_preparation': {}, 'compatibility': {}}, 0)
            store._repo.save('host_tool_calls', 'record', self._running_row(), 0)
            record_calls = []
            host = self._host(store, record_calls=record_calls)
            host._record = lambda *_args, **_kwargs: (
                'host-observation-1', {'status': 'succeeded', 'cleanup_confirmed': False},
                {'call_id': 'call', 'kind': 'host_tool',
                 'evidence_id': 'host-observation-1'})

            with self.assertRaises(ExecutorError):
                HostTools._finish_call(
                    host, self._request(), 'plumb_observations', {'evidence_id': 'evidence'},
                    'call', 'record', 8, {'status': 'succeeded', 'cleanup_confirmed': False},
                    True, operation_effect('plumb_observations', {'evidence_id': 'evidence'}))

            environment, _ = store._repo.load('lab_environments', 'task')
            call, _ = store._repo.load('host_tool_calls', 'record')
            self.assertEqual(environment['status'], 'blocked')
            self.assertEqual(call['status'], 'finished')

    def test_concurrent_finalize_replays_the_committed_attempt_for_same_execution(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            row = {**self._running_row(), 'execution_id': 'exec-1'}
            store._repo.save('host_tool_calls', 'record', row, 0)
            record_calls = []
            host = self._host(store, record_calls=record_calls)
            host.ids.mint('host-observation')  # The committed attempt owns observation 1;
                                              # this late finalize will mint observation 2.
            effect = operation_effect('plumb_observations', {'evidence_id': 'evidence'})
            expected = {'status': 'succeeded',
                        'evidence_ids': ['host-observation-1']}
            original_transaction = store.transaction

            @contextmanager
            def transaction(*_args, **_kwargs):
                with original_transaction() as yielded:
                    current, revision = yielded._repo.load('host_tool_calls', 'record')
                    yielded._repo.save('host_tool_calls', 'record', {
                        **current, 'status': 'finished', 'raw_result': {'status': 'succeeded', 'external_cost_usd': None,
                               'billing_status': 'unknown'},
                        'execution_id': 'exec-1', 'result': expected}, revision)
                    yield yielded

            store.transaction = transaction
            result = HostTools._finish_call(
                host, self._request(), 'plumb_observations', {'evidence_id': 'evidence'},
                'call', 'record', 7, {'status': 'succeeded'}, True, effect, 'exec-1')
            self.assertEqual(result, expected)
            self.assertTrue(record_calls)
            self.assertEqual(store._repo.list_collection('events'), [])

    def test_finalize_rejects_a_different_execution_attempt(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            store._repo.save('host_tool_calls', 'record',
                             {**self._running_row(), 'execution_id': 'exec-1'}, 0)
            record_calls = []
            host = self._host(store, record_calls=record_calls)
            effect = operation_effect('plumb_observations', {'evidence_id': 'evidence'})
            with self.assertRaisesRegex(ExecutorError, 'conflicting host tool call identity'):
                HostTools._finish_call(
                    host, self._request(), 'plumb_observations',
                    {'evidence_id': 'evidence'}, 'call', 'record', 7,
                    {'status': 'succeeded'}, True, effect, 'exec-2')
            self.assertEqual(record_calls, [])

    def test_tokenized_finalize_requires_the_stored_execution_token(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            store._repo.save('host_tool_calls', 'record',
                             {**self._running_row(), 'execution_id': 'exec-1'}, 0)
            record_calls = []
            host = self._host(store, record_calls=record_calls)
            effect = operation_effect('plumb_observations', {'evidence_id': 'evidence'})
            with self.assertRaisesRegex(ExecutorError, 'stored host tool execution token'):
                HostTools._finish_call(
                    host, self._request(), 'plumb_observations',
                    {'evidence_id': 'evidence'}, 'call', 'record', 7,
                    {'status': 'succeeded'}, True, effect)
            self.assertEqual(record_calls, [])

    def test_tokenized_completion_requires_raw_result_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            row = {**self._running_row(), 'execution_id': 'exec-1'}
            store._repo.save('host_tool_calls', 'record', row, 0)
            record_calls = []
            host = self._host(store, record_calls=record_calls)
            effect = operation_effect('plumb_observations', {'evidence_id': 'evidence'})
            original_transaction = store.transaction

            @contextmanager
            def transaction(*_args, **_kwargs):
                with original_transaction() as yielded:
                    current, revision = yielded._repo.load('host_tool_calls', 'record')
                    yielded._repo.save('host_tool_calls', 'record', {
                        **current, 'status': 'finished', 'execution_id': 'exec-1'}, revision)
                    yield yielded

            store.transaction = transaction
            with self.assertRaisesRegex(ExecutorError, 'raw execution snapshot'):
                HostTools._finish_call(
                    host, self._request(), 'plumb_observations',
                    {'evidence_id': 'evidence'}, 'call', 'record', 7,
                    {'status': 'succeeded'}, True, effect, 'exec-1')
            self.assertTrue(record_calls)

    def test_repository_busy_before_start_is_cleanup_confirmed(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            host = self._host(store, record_calls=[])

            @contextmanager
            def transaction(*_args, **_kwargs):
                raise RepositoryBusy('fixture admission deadline')
                yield

            store.transaction = transaction
            with self.assertRaises(ExecutorError) as caught:
                host._retry_persistence(
                    lambda _store: None, phase='host_tool_admission',
                    execution_started=False, completion_observed=False)
            self.assertTrue(caught.exception.cleanup_confirmed)
            self.assertFalse(caught.exception.diagnostics['external_tool_started'])
            self.assertFalse(caught.exception.diagnostics['completion_observed'])

    def test_admission_busy_retries_before_the_external_tool_starts(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            store.create_task(Task('task', 'fixture', 'research', '/product', 'authorized',
                                   status='running'))
            store.create_work_order(WorkOrder('work', 'task', 'research', (), 'extractor',
                                               status='running'))
            store.create_session(Session('session', 'work', 'task', 'expert', status='running'))
            store._repo.save('host_tool_calls', 'record', self._running_row(), 0)
            host = object.__new__(HostTools)
            host.store = store
            host.ids = IdSequencer()
            host._authorize = lambda *_args, **_kwargs: ({'node': None}, False)
            host._begin_change = lambda *_args, **_kwargs: 7
            invocations = []
            host._invoke = lambda *_args, **_kwargs: invocations.append('invoke') or {
                'status': 'succeeded'}
            host._finish_call = lambda *_args, **_kwargs: {'status': 'succeeded'}

            original_transaction = store.transaction
            transactions = []

            @contextmanager
            def transaction(*_args, **_kwargs):
                transactions.append('admission')
                if len(transactions) == 1:
                    raise RepositoryBusy('fixture admission deadline')
                with original_transaction() as yielded:
                    yield yielded

            store.transaction = transaction
            request = SimpleNamespace(task_id='task', session_dir='/sessions/session',
                                      is_cancelled=lambda: False)
            effect = operation_effect('plumb_observations', {'evidence_id': 'evidence'})
            result = HostTools._call_owned(
                host, request, {'node': None}, 'plumb_observations',
                {'evidence_id': 'evidence'}, 'call', 'record',
                LabCallContext('task', 'work', 'agent', 'session'), effect, None)

            self.assertEqual(result, {'status': 'succeeded'})
            self.assertEqual(invocations, ['invoke'])
            # Two admission attempts are followed by the separate invocation-clock write.
            self.assertEqual(len(transactions), 3)
            self.assertIsNotNone(store._repo.load('host_tool_calls', 'record')[0]['invoked_at'])



class EffectPropagationTest(unittest.TestCase):
    @staticmethod
    def _session_store(effect):
        directory = tempfile.TemporaryDirectory()
        store = KernelStore(Repository(Path(directory.name) / 'store.db'))
        store.create_task(Task('task', 'fixture', 'research', '/product', 'authorized',
                               status='running'))
        store.create_work_order(WorkOrder('work', 'task', 'research', (), 'extractor',
                                           status='running'))
        store.create_session(Session('session', 'work', 'task', 'expert', status='running'))
        node = {'node_id': 'fixture', 'host': 'fixture', 'port': 22, 'remote_root': '/lab'}
        store._repo.save('lab_authorizations', 'task',
                         LabAuthorization('task', node, (), owner='fixture').as_dict(), 0)
        store._repo.save('lab_operations', 'running-op', {
            'operation_id': 'running-op', 'task_id': 'task', 'work_order_id': 'work',
            'session_id': 'session', 'agent_id': 'agent', 'node_id': 'fixture',
            'resource': ['fixture', 22], 'operation': 'run', 'status': 'running',
            'cleanup_confirmed': False, 'created_at': 1,
            'operation_effect': {'version': 1, 'classification': effect},
        }, 0)
        return store, node, directory

    def test_shared_reader_ignores_active_source_read_owner_only(self):
        store, node, directory = self._session_store('source_read')
        self.addCleanup(directory.cleanup)
        service = LabService.__new__(LabService)
        service.store = store
        owner = LabCallContext('task', 'work', 'agent', 'session')
        LabService._require_clean(service, SimpleNamespace(public=lambda: node), owner,
                                  shared=True)

    def test_shared_reader_stays_blocked_by_active_unknown_owner(self):
        store, node, directory = self._session_store('shared_or_unknown')
        self.addCleanup(directory.cleanup)
        service = LabService.__new__(LabService)
        service.store = store
        owner = LabCallContext('task', 'work', 'agent', 'session')
        with self.assertRaises(ExecutorError):
            LabService._require_clean(service, SimpleNamespace(public=lambda: node), owner,
                                      shared=True)

    def test_fixed_readiness_is_runtime_observation(self):
        effect = operation_effect('plumb_lab_verify', {'spec': {'service': {'kind': 'pid', 'pid': 1}}})
        self.assertEqual(effect.classification, RUNTIME_OBSERVATION)
        self.assertFalse(effect.shared_or_unknown)

    def test_environment_epoch_ignores_source_read_and_fixed_readiness_runs(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            store._repo.save('lab_authorizations', 'task',
                             LabAuthorization('task', {'node_id': 'fixture', 'host': 'fixture',
                                                       'port': 22, 'remote_root': '/lab'},
                                              (), owner='fixture').as_dict(), 0)
            store._repo.save('host_tool_calls', 'verify-call', {
                'task_id': 'task', 'name': 'plumb_lab_verify',
                'result': {'operation_id': 'readiness'},
            }, 0)
            for key, effect, created_at in (
                    ('read', 'source_read', 10),
                    ('runtime-observation', 'runtime_observation', 15),
                    ('readiness', 'shared_or_unknown', 30),
                    ('unknown', 'shared_or_unknown', 20)):
                store._repo.save('lab_operations', key, {
                    'operation_id': key, 'task_id': 'task', 'node_id': 'fixture',
                    'resource': ['fixture', 22], 'operation': 'run', 'created_at': created_at,
                    'operation_effect': {'version': 1, 'classification': effect},
                }, 0)
            self.assertEqual(environment_epoch(store, 'task'), 20)

    def test_recovered_lab_run_receipt_removes_stale_host_call_blocker(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            call = {
                'task_id': 'task', 'work_order_id': 'work', 'session_id': 'session',
                'call_id': 'call-1', 'name': 'plumb_lab_run', 'status': 'running',
                'arguments': {'command': 'tar -xzf product.tar.gz'},
                'operation_effect': {'version': 1, 'classification': 'shared_or_unknown'},
            }
            store._repo.save('host_tool_calls', 'call-1', call, 0)

            def operation(**changes):
                row = {
                    'task_id': 'task', 'work_order_id': 'work', 'session_id': 'session',
                    'operation': 'run', 'status': 'recovered', 'cleanup_confirmed': True,
                    'request': {'command': 'tar -xzf product.tar.gz'},
                }
                row.update(changes)
                return row

            store._repo.save('lab_operations', 'lab-1', operation(), 0)
            self.assertIsNone(recovery_blocker(store, 'task', 'work', {'session'}))

            store._repo.save('lab_operations', 'lab-1',
                             operation(request={'command': 'different command'}), 1)
            self.assertIsNotNone(recovery_blocker(store, 'task', 'work', {'session'}))

            store._repo.save('lab_operations', 'lab-1',
                             operation(request={'command': 'tar -xzf product.tar.gz'},
                                       cleanup_confirmed=False), 2)
            self.assertIsNotNone(recovery_blocker(store, 'task', 'work', {'session'}))

    def test_mutation_receipts_exclude_only_proved_read_only_run(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            rows = (
                ('read-run', 'plumb_lab_run', 'source_read'),
                ('unknown-run', 'plumb_lab_run', 'shared_or_unknown'),
                ('captcha-create', 'plumb_captcha_create', 'source_read'),
            )
            for key, name, effect in rows:
                store._repo.save('host_tool_calls', key, {
                    'task_id': 'task', 'work_order_id': 'work', 'session_id': 'session',
                    'name': name, 'operation_effect': {'version': 1, 'classification': effect},
                }, 0)
            visible = mutation_receipts(store, 'task', 'work', {'session'})
            self.assertEqual({row['name'] for row in visible},
                             {'plumb_lab_run', 'plumb_captcha_create'})
            self.assertTrue(all(row['name'] != 'plumb_lab_run'
                                or row.get('operation_effect', {}).get('classification') != 'source_read'
                                for row in visible))


class ArtifactReceiveRecoveryTest(unittest.TestCase):
    def _service(self, store, root):
        service = LabService.__new__(LabService)
        service.store = store
        service.evidence = EvidenceStore(Path(root) / 'evidence')
        service.ids = IdSequencer()
        service.transport_factory = lambda _node: (_ for _ in ()).throw(
            AssertionError('process-free artifact recovery must not open SSH'))
        return service

    @staticmethod
    def _row(operation_id, operation, **extra):
        return {
            'operation_id': operation_id, 'task_id': 'task', 'work_order_id': 'work',
            'session_id': 'session', 'agent_id': 'agent', 'node_id': 'fixture',
            'resource': ['fixture', 22], 'operation': operation, 'status': 'failed',
            'cleanup_confirmed': False, 'created_at': 1, 'receipt_path': '/tmp/no-receipt.json',
            'stdout': '', 'stderr': '', 'error': '[Errno 2] No such file',
            'intent_evidence_id': f'{operation_id}-intent', **extra,
        }

    def test_artifact_receive_recovery_settles_process_free_failures(self):
        with tempfile.TemporaryDirectory() as root:
            store = KernelStore(Repository(Path(root) / 'store.db'))
            service = self._service(store, root)
            row = self._row('artifact-plan', 'artifact_receive_plan')
            store._repo.save('lab_operations', 'artifact-plan', row, 0)

            recovered = service._recover(SimpleNamespace(task_id='task'), SimpleNamespace(), 'session')
            operation = store._repo.load('lab_operations', 'artifact-plan')[0]

            self.assertTrue(recovered['cleanup_confirmed'])
            self.assertTrue(operation['cleanup_confirmed'])
            self.assertEqual(operation['cleanup_scope'], 'process_free_artifact_transfer')
            self.assertEqual(operation['operation'], 'artifact_receive_plan')

    def test_capability_stage_recovers_as_a_process_free_transfer(self):
        with tempfile.TemporaryDirectory() as root:
            store = KernelStore(Repository(Path(root) / 'store.db'))
            service = self._service(store, root)
            row = self._row('capability-stage', 'capability_stage')
            store._repo.save('lab_operations', 'capability-stage', row, 0)

            recovered = service._recover(SimpleNamespace(task_id='task'), SimpleNamespace(), 'session')
            operation = store._repo.load('lab_operations', 'capability-stage')[0]

            self.assertTrue(recovered['cleanup_confirmed'])
            self.assertTrue(operation['cleanup_confirmed'])
            self.assertEqual(operation['cleanup_scope'], 'process_free_artifact_transfer')

    def test_runner_operations_still_require_a_final_receipt(self):
        with tempfile.TemporaryDirectory() as root:
            store = KernelStore(Repository(Path(root) / 'store.db'))
            service = self._service(store, root)
            transport = SimpleNamespace(read_receipt=lambda _path: None)

            @contextmanager
            def transport_factory(_node):
                yield transport
            service.transport_factory = transport_factory
            row = self._row('remote-run', 'run')
            store._repo.save('lab_operations', 'remote-run', row, 0)

            recovered = service._recover(SimpleNamespace(task_id='task'), SimpleNamespace(), 'session')
            operation = store._repo.load('lab_operations', 'remote-run')[0]

            self.assertFalse(recovered['cleanup_confirmed'])
            self.assertFalse(operation['cleanup_confirmed'])
            self.assertIn('No final remote process-group receipt', operation['error'])


class SharedNodeEnvironmentInvalidationTest(unittest.TestCase):
    def _store(self, root):
        store = KernelStore(Repository(Path(root) / 'store.db'))
        for task_id in ('task-current', 'task-other'):
            store.create_task(Task(task_id, 'fixture', 'research', '/product', 'authorized',
                                   status='running'))
            store._repo.save('task_capabilities', task_id, {
                'task_id': task_id,
                'node': {'node_id': 'fixture', 'host': 'fixture', 'port': 22,
                          'remote_root': '/lab'},
                'services': [],
            }, 0)
            store._repo.save('lab_environments', task_id, {
                'task_id': task_id, 'stage': 'deployment', 'status': 'ready',
                'generation': 0, 'material_generation': 0, 'material_ready': True,
                'evidence_ids': [], 'blockers': [], 'material': None,
                'material_preparation': None, 'compatibility': {}, 'verification': {},
            }, 0)
        return store

    def test_shared_node_without_hold_does_not_invalidate_independent_tasks(self):
        with tempfile.TemporaryDirectory() as root:
            store = self._store(root)
            host = object.__new__(HostTools)
            host.store = store
            host.ids = IdSequencer()
            host._invalidate_other_environments('task-current')
            row, _ = store._repo.load('lab_environments', 'task-other')
            self.assertEqual(row['status'], 'ready')
            self.assertEqual(row['generation'], 0)
            self.assertEqual(row['material_generation'], 0)
            self.assertTrue(row['material_ready'])

    def test_active_hold_limits_invalidation_to_recorded_consumers(self):
        with tempfile.TemporaryDirectory() as root:
            store = self._store(root)
            store.append_event('environment-hold-1', {
                'task_id': 'task-other', 'kind': 'environment_change_held',
                'hold_id': 'hold-1',
                'node': {'node_id': 'fixture', 'host': 'fixture', 'port': 22},
                'affected_consumers': [{'task_id': 'task-other', 'work_order_id': 'wo-1',
                                        'session_id': 'sess-1'}],
                'simulation': True,
            })
            host = object.__new__(HostTools)
            host.store = store
            host.ids = IdSequencer()
            host._invalidate_other_environments('task-current')
            row, _ = store._repo.load('lab_environments', 'task-other')
            self.assertEqual(row['status'], 'planned')
            self.assertEqual(row['generation'], 1)
            self.assertEqual(row['material_generation'], 1)
            self.assertFalse(row['material_ready'])


if __name__ == '__main__':
    unittest.main()


class ReadinessEffectPropagationTest(unittest.TestCase):
    def test_lab_run_honors_fixed_readiness_effect(self):
        service = LabService.__new__(LabService)
        grant, node = (SimpleNamespace(remote_paths=(), node={'product_dir': '/product'}, allow_setup=True),
                            SimpleNamespace(python='python'))
        service._grant = lambda task_id, recovery=False: (grant, node)
        service._require_setup = lambda _grant: None
        service._workspace = lambda _grant, _context: '/work'
        service._perform = (lambda _grant, _node, operation, request, invoke, *args,
                            cancelled=None, on_output=None, context=None, effect=None:
                            {'status': 'succeeded', 'cleanup_confirmed': True,
                             'operation': operation, 'effect': effect})
        readiness_effect = operation_effect('plumb_lab_verify', {'spec': {'service': {'kind': 'pid', 'pid': 1}}})
        result = service.run('task', 'command', '/', effect=readiness_effect)
        self.assertEqual(result['effect'].classification, RUNTIME_OBSERVATION)
        self.assertEqual(result['effect'], readiness_effect)
