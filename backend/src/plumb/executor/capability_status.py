"""Read one receipt snapshot against identities that remain stable across the report."""

import json

from plumb.contracts.executor import SessionRequest, CapabilityRequest, FeatureSet
from plumb.contracts.subagent import SUBAGENT_FEATURE
from plumb.executor.base import ExecutorError
from plumb.executor.capability_config import receipt_config_identity
from plumb.executor.capability_receipts import read_snapshot
from plumb.executor.capability_selection import selected_tools, transport_problem
from plumb.executor.observation_policy import validate_request
from plumb.executor.tool_profiles import (
    capability_error, capability_identity, capability_path, require_ordinary_receipt,
)


def _status_request(options):
    return SessionRequest('executor-status',
        str(options['workspace'] / 'plumb.sessions' / 'capability-status'), '', '',
        tool_profile=options['profile'], dynamic_tools=selected_tools(options['profile'],
            options['dynamic_tools'], workflow=options.get('workflow', 'adaptive')),
        documentation_search=options['documentation_search'],
        denied_read_paths=options.get('denied_read_paths', ()),
        secret_env_names=options.get('secret_env_names', ()),
        network_access=options.get('network_access', False),
        lab_observation_mode=options.get('lab_observation_mode', False),
        role='lead' if options['profile'] in ('lead', 'dialogue') else 'expert',
        output_format='text' if options['profile'] == 'dialogue' else 'json',
        capability_request=(CapabilityRequest(features=FeatureSet(required=(SUBAGENT_FEATURE,)))
                            if options.get('native_subagents') else None))


def _error_status(error):
    return {'state': error.diagnostics['capability_state'], 'reason': str(error),
            'recorded_at': error.diagnostics.get('receipt_recorded_at'), 'self_check_started': False,
            **{key: error.diagnostics[key] for key in
               ('mismatched_fields', 'expected_binary', 'receipt_binary', 'probe_failure_code',
                'probe_failure_category', 'probe_missing_checks', 'probe_failed_checks',
                'probe_tool_argument_error') if key in error.diagnostics}}


def _sample_identity(options, request):
    try:
        validate_request(request, options['transport'])
        if reason := transport_problem(request.tool_profile, request.dynamic_tools, options['transport']):
            raise capability_error(reason, failure_code='unsupported_transport')
        identity = capability_identity(request, options['executable'], options['model'],
                                       options['provider'], options['transport'])
    except ExecutorError as error:
        return {'error': _error_status(error)}
    except OSError:
        error = capability_error('Executor capability status could not read local identity.',
                                 state='unreadable', failure_code='capability_identity_unreadable')
        return {'error': _error_status(error)}
    return {'identity': identity}


def _effective_sample(sample):
    if 'error' in sample:
        return sample
    identity = sample['identity']
    return {**identity, 'config_identity': receipt_config_identity(identity['config_identity'],
                                                                   identity['transport'])}


def _profile_status(options, request, sample, snapshot):
    status = {key: options[key] for key in ('profile', 'transport', 'model', 'documentation_search')}
    status.update(native_subagents=bool(options.get('native_subagents')),
                  workflow=options.get('workflow', 'adaptive'),
                  network_access=options.get('network_access', False), runtime_receipt=str(snapshot.path))
    if options.get('lab_observation_mode'):
        status['lab_observation_mode'] = True
    if 'error' in sample:
        return {**status, **sample['error']}
    try:
        receipt = require_ordinary_receipt(request, sample['identity'], snapshot=snapshot)
    except ExecutorError as error:
        return {**status, **_error_status(error)}
    return {**status, 'state': 'verified', 'recorded_at': receipt.get('recorded_at')}


def plan_status(plan):
    requests = [_status_request(options) for options in plan]
    before = [_sample_identity(options, request) for options, request in zip(plan, requests)]
    paths = [capability_path(request) for request in requests]
    snapshots = {path: read_snapshot(path) for path in dict.fromkeys(paths)}
    profiles = [_profile_status(options, request, sample, snapshots[path])
                for options, request, sample, path in zip(plan, requests, before, paths)]
    after = [_sample_identity(options, request) for options, request in zip(plan, requests)]
    stable = True
    for profile, initial, final in zip(profiles, before, after):
        if _effective_sample(initial) == _effective_sample(final):
            continue
        stable = False
        profile.update(checked_state=profile['state'], state='identity_changed',
                       self_check_started=False,
                       reason='Executor identity changed while reading capability status; inspect status again.')
    # This is one observation, not a lease on configuration; launch admission remains mandatory.
    return {'runtime_ready': stable and all(row['state'] == 'verified' for row in profiles),
            'identity_stable': stable, 'profiles': profiles}


def receipt_status(options):
    return plan_status([options])['profiles'][0]


def run_status(args, *, out, default_transport='app-server'):
    from plumb.executor.capability_cli import configured_probe_plan

    plan = configured_probe_plan(args, default_transport=default_transport)
    status = plan_status(plan)
    print(json.dumps({'workspace': str(plan[0]['workspace']), **status}, ensure_ascii=False, indent=2), file=out)
    return 0 if status['runtime_ready'] else 1
