"""Explicit acceptance of the production native-goal adapter against a fixed provider."""

from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
import math
import shutil
import tempfile

from plumb.executor.base import ExecutorError
from plumb.executor.capability_proxy import observe_provider
from plumb.executor.native_goal_capability import REQUIRED_CHECKS, runtime_identity
from plumb.executor.native_goal_fixture import GoalFixture
from plumb.executor.native_goal_check_evidence import collect_checks, safe_events


def check_native_goal(options, *, observation_seconds=180.0, publish=None):
    if not math.isfinite(observation_seconds) or observation_seconds <= 0:
        raise ValueError('Observation seconds must be positive and finite.')
    if options.get('lab_observation_mode'):
        from plumb.executor.observation_probe import validate_selection

        validate_selection('structured', 'app-server', network_access=options.get('network_access', False),
            documentation_search=options.get('documentation_search', False),
            native_subagents=options.get('native_subagents', False))
    receipt = {**runtime_identity(options['executable'], options['model'], options['provider'],
                                 cwd=options['workspace'], network_access=options.get('network_access', False),
                                 lab_observation_mode=options.get('lab_observation_mode', False),
                                 secret_env_names=options.get('secret_env_names', ())),
               'status': 'unsupported', 'checks': {}, 'cleanup_confirmed': True,
               'research_started': False, 'token_budget_set': False}
    provider = options['provider']
    if provider is None:
        return {**receipt, 'failure_code': 'explicit_provider_required'}
    with ExitStack() as resources:
        try:
            observer, url = resources.enter_context(observe_provider(provider.base_url))
        except OSError as error:
            return {**receipt, 'failure_code': 'capability_observer_unavailable',
                    'observer_error': {'type': type(error).__name__, 'errno': error.errno}}
        provider.validate_for_run(options['model'])
        Path(options['workspace']).mkdir(parents=True, exist_ok=True)
        root = Path(tempfile.mkdtemp(prefix='native-goal-runtime-', dir=options['workspace']))
        fixture = GoalFixture(root, {**options, 'provider': replace(provider, base_url=url)},
                              observation_seconds, publish)
        _execute(fixture, receipt)
    collect_checks(fixture, observer, receipt)
    if all(receipt['checks'].get(name, {}).get('status') == 'passed' for name in REQUIRED_CHECKS):
        receipt['status'] = 'verified'
    elif fixture.events:
        receipt['status'] = 'partial'
    receipt['events'] = safe_events(fixture.events)
    receipt['provider_request_shapes'] = observer.request_shapes
    receipt['provider_http_statuses'] = observer.http_statuses
    receipt['provider_request_metrics'] = observer.metrics_snapshot()
    receipt['usage'] = [row['result'].usage.as_dict() for row in fixture.runs]
    receipt['session_stop_reasons'] = [row['result'].stop_reason for row in fixture.runs]
    if receipt['cleanup_confirmed']:
        shutil.rmtree(root)
    else:
        receipt['probe_directory'] = str(root)
    return receipt


def _execute(fixture, receipt):
    try:
        request, result = fixture.run(1)
        binding = next((event for event in reversed(fixture.events)
                        if event['phase'] == 'native-goal' and event['action'] == 'paused'
                        and event['cleanup_confirmed']), None)
        if result.stop_reason != 'cancelled' or binding is None:
            receipt['failure_code'] = 'measured_pause_not_observed'
            return
        _, result = fixture.run(2, binding=binding, previous_request=request)
        if result.stop_reason == 'cancelled':
            receipt['failure_code'] = 'acceptance_observation_ended'
    except ExecutorError as error:
        receipt.update(failure_code=error.diagnostics.get('error_kind', 'executor_error'),
                       error={'type': type(error).__name__, 'phase': error.diagnostics.get('phase')},
                       executor_cleanup_confirmed=error.cleanup_confirmed)
