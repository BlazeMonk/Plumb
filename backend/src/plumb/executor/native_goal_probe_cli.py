"""Explicit native-goal observations are separate from production capability admission."""

from datetime import datetime, timezone
import json
import math
from pathlib import Path
import tempfile
from types import SimpleNamespace

from plumb.executor.capability_cli import configured_probe_options
from plumb.executor.base import ExecutorError
from plumb.executor.capability_config import config_identity_matches
from plumb.executor.tool_profiles import binary_identity, capability_path, config_identity
from plumb.executor.provider import provider_catalog_identity

PROBE_KIND = 'native_goal_lifecycle'
RECEIPT_VERSION = 2
RECEIPT_NAME = 'executor-native-goal.json'


def add_goal_probe_parsers(commands):
    descriptions = {'goal-probe': 'Observe isolated native goal behavior without research.',
                    'goal-status': 'Read native goal observations without execution.',
                    'goal-check': 'Verify the production native goal adapter using an isolated fixture.'}
    for name, description in descriptions.items():
        parser = commands.add_parser(name, help=description)
        parser.add_argument('--executable', help='Override the configured Codex binary for this probe.')
        parser.add_argument('--model', help='Override the configured model for this probe.')
        if name != 'goal-check':
            parser.add_argument('--receipt', type=Path, help='Separate native-goal observation file.')
        if name == 'goal-status':
            parser.add_argument('--runtime', action='store_true', help='Read production adapter acceptance.')
        if name in ('goal-check', 'goal-status'):
            parser.add_argument('--lab-observation', action='store_true',
                                help='Select the separate target-free fixed observation runtime contract.')
            parser.add_argument('--no-network-access', action='store_true',
                                help='Select the network-disabled native goal runtime contract.')
        if name == 'goal-check':
            parser.add_argument('--observe-seconds', type=_positive_seconds, default=180.0,
                                help='Window per isolated acceptance session; not a research budget.')
        if name == 'goal-probe':
            parser.add_argument('--phase', choices=('ordering', 'lifecycle', 'control', 'all'), default='all')
            parser.add_argument('--observe-seconds', type=_positive_seconds, default=90.0,
                                help='Window for each lifecycle observation; not a research budget.')
            parser.add_argument('--rpc-timeout', type=_positive_seconds, default=30.0,
                                help='Protocol acknowledgment deadline in seconds.')


def _positive_seconds(value):
    import argparse

    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError('Seconds must be positive and finite.')
    return number


def _configured_options(args):
    options = configured_probe_options(SimpleNamespace(
        workspace=args.workspace, transport='app-server', executable=args.executable,
        model=args.model, profile='structured', dynamic_tools=None,
        documentation_search=False, subagents=False,
        no_network_access=bool(getattr(args, 'no_network_access', False)),
        lab_observation=bool(getattr(args, 'lab_observation', False))), default_transport='app-server')
    return options


def _identity(options):
    provider = options['provider']
    return {'binary': binary_identity(options['executable']), 'model': options['model'],
            'provider_id': provider.provider_id if provider else None,
            'provider_base_url': provider.base_url if provider else None,
            'provider_catalog': provider_catalog_identity(provider),
            'config_identity': config_identity(options['workspace'], secret_env_names=options.get('secret_env_names', ())),
            'transport': 'app-server',
            'probe_kind': PROBE_KIND, 'receipt_version': RECEIPT_VERSION}


def _receipt_path(args, options):
    from plumb.executor.native_goal_capability import receipt_path

    path = (args.receipt or options['workspace'] / RECEIPT_NAME).expanduser().resolve()
    ordinary = {capability_path(), (options['workspace'] / 'executor-capabilities.json').resolve()}
    if path in ordinary:
        raise ValueError('Native goal observations must not overwrite ordinary capability receipts.')
    runtime_paths = {receipt_path(workspace=options['workspace'], network_access=enabled).resolve()
                     for enabled in (False, True)}
    runtime_paths.add(receipt_path(workspace=options['workspace'], lab_observation_mode=True).resolve())
    if path in runtime_paths:
        raise ValueError('Primitive observations must not overwrite production goal acceptance.')
    return path


def run_goal_probe(args, *, out):
    from plumb.executor.native_goal_probe import probe_native_goal

    options = _configured_options(args)
    path = _receipt_path(args, options)
    identity = _identity(options)
    result = probe_native_goal(
        executable=options['executable'], model=options['model'], provider=options['provider'],
        workspace=options['workspace'], phase=args.phase, observation_seconds=args.observe_seconds,
        protocol_timeout_s=args.rpc_timeout, denied_read_paths=options['denied_read_paths'],
        secret_env_names=options['secret_env_names'])
    result = {**result, **identity, 'production_enabled': False, 'runtime_ready': False,
              'recorded_at': datetime.now(timezone.utc).isoformat()}
    _save(path, result)
    print(json.dumps(_summary(result, path), ensure_ascii=False, indent=2), file=out, flush=True)
    return 0 if result['status'] == 'observed' and result.get('cleanup_confirmed') else 1


def run_goal_status(args, *, out):
    if getattr(args, 'lab_observation', False) and not getattr(args, 'runtime', False):
        raise ValueError('Lab observation goal status requires --runtime; primitive observations do not admit it.')
    if getattr(args, 'runtime', False):
        from plumb.executor.native_goal_runtime_cli import run_runtime_status

        return run_runtime_status(args, out=out)
    options = _configured_options(args)
    path = _receipt_path(args, options)
    if not path.is_file():
        result = {'status': 'missing', 'reason': 'No native goal probe receipt has been recorded.'}
    else:
        result = json.loads(path.read_text())
        try:
            result = _identity_status(result, options)
        except ExecutorError as error:
            if error.diagnostics.get('probe_failure_code') != 'capability_identity_unreadable':
                raise
            result = {'status': 'unreadable', 'reason': str(error),
                      'failure_code': 'capability_identity_unreadable', 'process_started': False,
                      'provider_request_started': False}
    print(json.dumps(_summary(result, path), ensure_ascii=False, indent=2), file=out)
    return 0 if result['status'] == 'observed' and result.get('cleanup_confirmed') else 1


def _identity_status(result, options):
    mismatched = []
    for key, value in _identity(options).items():
        matches = (config_identity_matches(result.get(key), value, 'app-server')
                   if key == 'config_identity' else result.get(key) == value)
        if not matches:
            mismatched.append(key)
    if mismatched:
        return {'status': 'mismatch', 'mismatched_fields': mismatched,
                'recorded_at': result.get('recorded_at'),
                'reason': 'Native goal observations do not match the configured executor.'}
    return result


def _save(path, result):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(result, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
            stream.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def _summary(result, path):
    fields = ('status', 'phase', 'reason', 'failure_code', 'recorded_at', 'cleanup_confirmed',
              'process_started', 'provider_request_started', 'mismatched_fields', 'cases',
              'provider_observations', 'integration_ready', 'not_verified', 'observer_error',
              'process_cleanup_confirmed', 'goal_state_cleanup_confirmed',
              'retained_thread_ids', 'archived_thread_ids', 'probe_directory')
    return {**{key: result[key] for key in fields if key in result},
            'receipt': str(path), 'production_enabled': False, 'runtime_ready': False}
