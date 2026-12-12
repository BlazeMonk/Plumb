"""App-server uses the same filtered configuration home as its capability identity."""

import json
from pathlib import Path
import os
import tempfile
import tomllib
import unittest
from unittest import mock

from plumb.contracts.app_server import AppServerPolicy
from plumb.executor.app_server_transport import AppServerTransport
from plumb.runtime_config import RuntimeConfigError, apply_model_config, load_runtime_config


class AppServerPolicyTest(unittest.TestCase):
    def test_workspace_config_loads_protocol_policy_and_rejects_removed_home_switch(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            settings = {'initialize_timeout_s': 120, 'rpc_timeout_s': 45, 'max_starting': 5}
            path = workspace / 'plumb.json'
            path.write_text(json.dumps({'models': {'app_server': settings}}))
            config = load_runtime_config(workspace, environ={})
            environment = {}
            apply_model_config(config, environment)
            self.assertEqual(environment['PLUMB_CODEX_APP_SERVER_INITIALIZE_TIMEOUT_S'], '120')
            self.assertEqual(environment['PLUMB_CODEX_APP_SERVER_RPC_TIMEOUT_S'], '45')
            self.assertEqual(environment['PLUMB_CODEX_APP_SERVER_MAX_STARTING'], '5')
            self.assertEqual(AppServerPolicy.from_env(environment).as_dict(), settings)
            self.assertNotIn('PLUMB_CODEX_APP_SERVER_ISOLATED_CODEX_HOME', environment)
            path.write_text(json.dumps({'models': {'app_server': {
                **settings, 'isolated_codex_home': True}}}))
            with self.assertRaisesRegex(RuntimeConfigError, 'app_server accepts'):
                load_runtime_config(workspace, environ={})

    def test_transport_inherits_selected_home_and_filters_task_secrets(self):
        with tempfile.TemporaryDirectory() as directory:
            agent_dir = Path(directory) / 'agent-1'
            current_home = Path(directory) / 'codex-home'
            current_home.mkdir()
            request = mock.Mock(
                resource_lock_fd=None,
                session_dir=str(Path(directory) / 'sess-1'),
                agent_dir=str(agent_dir),
                secret_env_names=('PLUMB_SECRET_NOT_FOR_CHILD', 'PLUMB_TEST_TRANSPORT_KEY'),
            )
            transport = AppServerTransport(('codex', 'app-server'), request)
            transport._start_reader = mock.Mock()
            transport.publish = mock.Mock()
            transport.write = mock.Mock()
            original = {'CODEX_HOME': str(current_home),
                'PLUMB_CODEX_API_KEY_ENV': 'PLUMB_TEST_TRANSPORT_KEY',
                'PLUMB_TEST_TRANSPORT_KEY': 'controlled-transport-value',
                'PLUMB_SECRET_NOT_FOR_CHILD': 'not-forwarded',
            }
            with mock.patch.dict(os.environ, original, clear=True), mock.patch(
                'plumb.executor.app_server_transport.subprocess.Popen'
            ) as popen:
                transport.start()
                self.assertEqual(dict(os.environ), original)
            environment = popen.call_args.kwargs['env']
            self.assertEqual(environment['CODEX_HOME'], str(current_home.resolve()))
            self.assertNotIn('PLUMB_SECRET_NOT_FOR_CHILD', environment)
            self.assertEqual(environment['PLUMB_TEST_TRANSPORT_KEY'], 'controlled-transport-value')
            self.assertEqual(popen.call_args.kwargs['cwd'], request.session_dir)
            self.assertFalse((agent_dir / '.codex-runtime' / 'codex-home').exists())
            popen.assert_called_once()

    def test_inherited_home_mcp_entries_are_disabled_and_runtime_paths_stay_separate(self):
        from plumb.executor.app_server import _build_args

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            user = root / 'codex-home' / 'config.toml'
            project = root / 'project' / '.codex' / 'config.toml'
            for path, name in ((user, 'user_fixture'), (project, 'project_fixture')):
                path.parent.mkdir(parents=True)
                path.write_text(f'[mcp_servers.{name}]\ncommand = "controlled-never-run"\n')
            originals = {path: path.read_bytes() for path in (user, project)}
            environment = {'CODEX_HOME': str(user.parent)}
            with mock.patch.dict(os.environ, environment, clear=True), \
                    mock.patch.object(Path, 'is_file', lambda path: path in originals):
                args = _build_args('codex', ('/read/root',), 'expert', None,
                    runtime_dir=root / 'runtime', tool_profile='structured', cwd=project.parent.parent)
                self.assertEqual(dict(os.environ), environment)
            settings = dict(item for arg in args if '=' in arg for item in tomllib.loads(arg).items())
            self.assertEqual(settings['mcp_servers'], {
                'user_fixture': {'enabled': False}, 'project_fixture': {'enabled': False}})
            self.assertEqual(settings['sqlite_home'], str(root / 'runtime' / 'state'))
            self.assertEqual(settings['log_dir'], str(root / 'runtime' / 'logs'))
            self.assertIn('--strict-config', args)
            self.assertNotIn('--ignore-user-config', args)
            self.assertEqual({path: path.read_bytes() for path in originals}, originals)


    def test_missing_rollout_resumes_with_fresh_thread(self):
        from plumb.contracts import SessionRequest
        from plumb.executor.app_server import _Runtime
        from plumb.executor.app_server_transport import RpcError
        from plumb.executor.tool_profiles import tool_contract

        request = SessionRequest(
            task_id='task-1', session_dir='/tmp/plumb-session',
            taskpack_path='/tmp/plumb-session/taskpack.json', prompt='run',
            scope='test', allowed_read_roots=('/tmp/plumb-session',),
            thread_id='missing-thread', prior_tool_contract=tool_contract(SessionRequest(
                task_id='task-1', session_dir='/tmp/plumb-session',
                taskpack_path='/tmp/plumb-session/taskpack.json', prompt='run',
                scope='test', tool_profile='structured', dynamic_tools=(),
                capability_request=None)),
            agent_id='agent-1', tool_profile='structured',
        )
        runtime = _Runtime(mock.Mock(), request, 'model', enable_native_subagents=False)
        missing = RpcError('thread/resume', {
            'code': -32000, 'message': 'no rollout found for thread id missing-thread'})
        runtime._call = mock.Mock(side_effect=(missing, {'thread': {'id': 'new-thread'}}))
        runtime._thread()
        self.assertEqual([call.args[0] for call in runtime._call.call_args_list],
                         ['thread/resume', 'thread/start'])
        self.assertEqual(runtime.state.thread_id, 'new-thread')
        self.assertFalse(runtime.state.resumed_thread)
        self.assertIn('ephemeral', runtime._call.call_args_list[1].args[1])


if __name__ == '__main__':
    unittest.main()
