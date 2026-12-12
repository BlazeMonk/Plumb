"""Explicit target-free native-goal experiments, with no production capability grant."""

from contextlib import ExitStack
from dataclasses import replace
import math
from pathlib import Path
import shutil
import tempfile

from plumb.executor.capability_proxy import observe_provider
from plumb.executor.native_goal_probe_cases import run_cases as _run_cases
from plumb.executor.native_goal_probe_runtime import PROBE_SCHEMA, PROBE_TOOL
from plumb.executor.provider import provider_catalog_identity
from plumb.executor.tool_contracts import schema_shape
from plumb.executor.tool_profiles import binary_identity, config_identity, inspect_catalog


PHASES = ('ordering', 'lifecycle', 'control', 'all')
REQUIRED_CHECKS = {
    'ordering': ('initial_goal_absent', 'set_get_roundtrip', 'set_active_started_turn', 'clear_readback'),
    'lifecycle': ('paused_goal_readback', 'activated_while_first_turn_held', 'automatic_second_turn',
                  'fixture_read_in_each_turn', 'native_complete', 'automatic_final_json'),
    'control': ('interruptible_fixture_call', 'interrupt_stopped_turn', 'host_pause_readback', 'resume_preserved_paused_goal',
                'resume_preserved_usage', 'paused_resume_window', 'reactivation_started_turn', 'idle_suppression'),
}


def probe_native_goal(*, executable, model, provider=None, workspace=None, phase='ordering',
                      observation_seconds=10.0, protocol_timeout_s=30.0, publish=None,
                      denied_read_paths=(), secret_env_names=()):
    _validate_options(phase, observation_seconds, protocol_timeout_s)
    receipt = _new_receipt(executable, model, phase, observation_seconds, protocol_timeout_s,
                           secret_env_names, provider=provider)
    if provider is None:
        receipt.update(failure_code='explicit_provider_required',
                       reason='A fixed explicit Responses provider is required for request observation.')
        return receipt
    receipt['provider_id'] = provider.provider_id
    with ExitStack() as resources:
        try:
            observer, url = resources.enter_context(observe_provider(provider.base_url))
        except OSError as error:
            receipt.update(failure_code='capability_observer_unavailable',
                observer_error={'type': type(error).__name__, 'errno': error.errno},
                reason='Loopback observer could not start; no executor or model was started.')
            return receipt
        provider.validate_for_run(model)
        root = _probe_directory(workspace)
        options = {'executable': executable, 'model': model, 'provider': replace(provider, base_url=url),
                   'protocol_timeout_s': protocol_timeout_s, 'publish': publish,
                   'denied_read_paths': tuple(denied_read_paths), 'secret_env_names': tuple(secret_env_names)}
        try:
            _run_cases(root, options=options, phase=phase, observation_seconds=observation_seconds,
                       observer=observer, receipt=receipt)
        finally:
            receipt['provider_request_started'] = bool(observer.catalogs or observer.http_statuses)
            receipt['provider_http_statuses'] = list(observer.http_statuses)
            receipt['catalogs'] = observer.catalogs
            receipt['request_shapes'] = getattr(observer, 'request_shapes', [])
            receipt['observer_errors'] = list(observer.errors)
    receipt['process_cleanup_confirmed'] = _process_cleanup(receipt)
    receipt['goal_state_cleanup_confirmed'] = not receipt.get('retained_thread_ids')
    receipt['cleanup_confirmed'] = (receipt['process_cleanup_confirmed']
        and receipt['goal_state_cleanup_confirmed'] and observer.cleanup_confirmed)
    if receipt['cleanup_confirmed']:
        shutil.rmtree(root)
    else:
        receipt['probe_directory'] = str(root)
    return summarize_probe(receipt)


def _validate_options(phase, observation_seconds, protocol_timeout_s):
    if phase not in PHASES:
        raise ValueError('Native goal probe phase must be ordering, lifecycle, control or all.')
    for name, value in (('observation_seconds', observation_seconds), ('protocol_timeout_s', protocol_timeout_s)):
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
            raise ValueError(name + ' must be a positive finite number.')


def _new_receipt(executable, model, phase, observation_seconds, protocol_timeout_s, secret_env_names=(),
                 *, provider=None):
    return {'probe': 'native_goal_lifecycle', 'probe_version': 2, 'status': 'unsupported',
            'transport': 'app-server', 'phase': phase, 'binary': binary_identity(executable),
            'model': model, 'config_identity': config_identity(secret_env_names=secret_env_names), 'production_enabled': False,
            'provider_catalog': provider_catalog_identity(provider),
            'integration_ready': False,
            'ordinary_capability_receipt_written': False, 'process_started': False,
            'provider_request_started': False, 'cleanup_confirmed': True, 'thread_ids': [],
            'process_events': [], 'cases': {}, 'observation_seconds': observation_seconds,
            'protocol_timeout_s': protocol_timeout_s,
            'limits_kind': 'target-free protocol observation windows, not research budgets',
            'token_budget_set': False}


def _probe_directory(workspace):
    parent = Path(workspace).resolve() if workspace is not None else Path('.plumb').resolve()
    parent.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix='native-goal-probe-', dir=parent))


def _process_cleanup(receipt):
    if receipt.get('cleanup_failed'):
        return False
    spawned = [row for row in receipt['process_events'] if row['phase'] == 'spawned']
    finished = [row for row in receipt['process_events'] if row['phase'] == 'finished']
    return len(spawned) == len(finished) and all(row.get('cleanup_confirmed') for row in finished)


def summarize_probe(receipt):
    """A successful RPC or quiet window never grants production goal capability."""
    receipt['provider_observations'] = _provider_observations(receipt)
    cases = receipt['cases']
    observed = any(case.get('sessions') for case in cases.values())
    receipt['status'] = 'partial' if observed or receipt['provider_request_started'] else 'unsupported'
    selected = tuple(REQUIRED_CHECKS) if receipt['phase'] == 'all' else (receipt['phase'],)
    provider = receipt['provider_observations']
    clean = (receipt['cleanup_confirmed'] and not receipt.get('observer_errors')
             and provider['catalogs_observed'] > 0
             and provider['fixture_reader_observed'] and provider['native_goal_tools_observed']
             and not provider['unexpected_tool_names'] and not provider['opaque_tool_names'])
    if clean and all(_case_observed(cases.get(name), name) for name in selected):
        receipt['status'] = 'observed'
    receipt['production_enabled'] = False
    receipt['integration_ready'] = False
    receipt['not_verified'] = [
        'Automatic continuation permissions and cwd require independent runtime evidence.',
        'A quiet interval is not a causal idle-suppression notification.',
        'Observed JSON validity does not establish outputSchema inheritance.',
        'Native goal completion does not accept a Plumb Delivery.',
    ]
    if not receipt['cleanup_confirmed']:
        receipt['status'] = 'partial'
        receipt['failure_code'] = 'cleanup_unconfirmed'
    return receipt


def _case_observed(case, name):
    if not case or case.get('status') != 'observed' or case.get('error') or case.get('stop_errors'):
        return False
    return all(case.get('checks', {}).get(check, {}).get('status') in ('passed', 'observed_within_window')
               for check in REQUIRED_CHECKS[name])


def _provider_observations(receipt):
    allowed = {PROBE_TOOL, 'create_goal', 'get_goal', 'update_goal', 'request_user_input'}
    catalogs = receipt.get('catalogs', [])
    parsed = [inspect_catalog(catalog, 'structured', (PROBE_TOOL,)) for catalog in catalogs]
    unknown = sorted({name for names, _ in parsed for name in names if name not in allowed})
    opaque = sorted({name for _, names in parsed for name in names})
    shapes = receipt.get('request_shapes', [])
    matches = [row.get('output_format', {}).get('schema') == schema_shape(PROBE_SCHEMA) for row in shapes]
    return {'catalogs_observed': len(catalogs), 'unexpected_tool_names': unknown,
            'opaque_tool_names': opaque, 'schema_shape_matches_by_request': matches,
            'schema_shape_only': True, 'schema_inheritance_verified': False,
            'fixture_reader_observed': any(PROBE_TOOL in names for names, _ in parsed),
            'native_goal_tools_observed': any('update_goal' in names for names, _ in parsed)}
