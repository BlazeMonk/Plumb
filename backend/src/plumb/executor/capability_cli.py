"""Explicit self-check uses the same workspace model and tool configuration as Plumb."""

import argparse
import json
import os
from pathlib import Path
import sys

from plumb.config import resolve_workspace
from plumb.executor.factory import configured_executor
from plumb.executor.capability_observation import positive_seconds
from plumb.executor.tool_profiles import capability_path
from plumb.executor.capability_receipts import save_receipt
from plumb.executor.capability_selection import selected_tools
from plumb.executor.request_context import host_constraint_fields
from plumb.runtime_boot import configure_runtime


def configured_probe_options(args, *, default_transport='exec'):
    return _configured_options(args, default_transport)[1]


def _configured_options(args, default_transport):
    observation = bool(getattr(args, 'lab_observation', False))
    if observation:
        _validate_observation_args(args)
    workspace = resolve_workspace(args.workspace)
    if args.transport:
        os.environ['PLUMB_CODEX_TRANSPORT'] = args.transport
    config, default_transport = configure_runtime(workspace, default_transport)
    # Bind only this command's environment. No workspace or Codex configuration is edited.
    os.environ['PLUMB_WORKSPACE'] = str(workspace)
    executor = configured_executor(default=default_transport)
    transport = args.transport or os.environ.get('PLUMB_CODEX_TRANSPORT', default_transport)
    tools = json.loads(args.dynamic_tools.read_text()) if args.dynamic_tools else ()
    if observation:
        from plumb.executor.observation_probe import probe_specs

        tools = probe_specs() if args.profile == 'structured' else ()
    elif args.profile in ('structured', 'all') and not args.dynamic_tools:
        tools = configured_host_specs(config)
    if args.profile == 'dialogue':
        from plumb.contracts.dialogue import dialogue_tool

        if args.dynamic_tools or args.documentation_search or getattr(args, 'subagents', False):
            raise ValueError('Dialogue self-check uses only its fixed local assessment tool.')
        tools = (dialogue_tool(),)
    workflow = getattr(args, 'workflow', 'adaptive')
    if not observation:
        tools = selected_tools(args.profile, tools, workflow=workflow)
    network_access = not observation and not bool(getattr(args, 'no_network_access', False))
    return config, {'executable': args.executable or executor.executable, 'model': args.model or executor.model,
            'provider': executor.provider, 'profile': args.profile, 'dynamic_tools': tools,
            'transport': transport, 'workflow': workflow, 'documentation_search': args.documentation_search,
            'network_access': network_access,
            **({'lab_observation_mode': True} if observation else {}),
            'native_subagents': bool(getattr(args, 'subagents', False)),
            'workspace': workspace, **host_constraint_fields(config),
            **({'observe_seconds': args.observe_seconds} if hasattr(args, 'observe_seconds') else {})}


def _validate_observation_args(args):
    from plumb.executor.observation_probe import validate_selection

    if args.dynamic_tools:
        raise ValueError('Lab observation self-check cannot override its tool declarations.')
    validate_selection(args.profile, args.transport, documentation_search=args.documentation_search,
                       native_subagents=bool(getattr(args, 'subagents', False)))


def configured_host_specs(config):
    from plumb.contracts.host_tools import tool_specs
    from plumb.contracts.deployment_policy import policy_from_config
    from plumb.kernel.artifact_staging import artifact_batch_submit_spec, artifact_submit_spec

    node = config.compute_node_public()
    node = node if node and node['dedicated'] and node['authorized'] else None
    grant = {'node': node, 'services': config.research.get('external_services', []),
             'environment_workflow': bool(node), 'documentation_search': True, 'network_access': True}
    if node:
        grant['deployment_policy'] = policy_from_config(config.research.get('deployment'))
    # Register the configured union; the probe permits only assigned reads and isolated staging.
    # Production roles keep their narrower task-specific registration and authorization.
    return (*tool_specs(grant), artifact_submit_spec(), artifact_batch_submit_spec())


def add_probe_arguments(parser, *, all_profiles=False, output=True):
    parser.add_argument('--executable', help='Override the configured Codex executable.')
    parser.add_argument('--model', help='Override the configured model for this self-check.')
    profiles = ('structured', 'native_read', 'lead', 'format_repair', 'dialogue')
    parser.add_argument('--profile', choices=(*profiles, 'all') if all_profiles else profiles,
                        default='all' if all_profiles else None, required=not all_profiles,
                        help='Default: selected ordinary profiles; Goal and optional dialogue are checked separately.' if all_profiles
                        else 'Tool permission profile to verify.')
    parser.add_argument('--dynamic-tools', type=Path, help='Override the configured host tool declarations.')
    parser.add_argument('--transport', choices=('exec', 'app-server'))
    parser.add_argument('--workflow', choices=('adaptive', 'fixed'), default='adaptive',
                        help='Capability contract only: adaptive Lead requires app-server; fixed selects existing non-reform workflows.')
    parser.add_argument('--documentation-search', action='store_true')
    parser.add_argument('--no-network-access', action='store_true',
                        help='Verify capability profile with command networking disabled.')
    parser.add_argument('--lab-observation', action='store_true',
                        help='Verify a target-free fixed observation profile; requires explicit app-server/profile.')
    parser.add_argument('--subagents', action='store_true',
                        help='Verify Codex app-server native subagent tools.')
    if output:
        parser.add_argument('--observe-seconds', type=positive_seconds, default=90.0,
                            help='Total self-check window including observer/executor startup (default: 90 seconds).')
        parser.add_argument('--output', type=Path, help='Write this file; runtime readiness still uses its configured receipt.')


def configured_probe_plan(args, *, default_transport='exec'):
    config, options = _configured_options(args, default_transport)
    if args.profile != 'all':
        return [options]
    app_server = options['transport'] == 'app-server'
    base = {**options, 'dynamic_tools': (), 'documentation_search': False}
    reader = {**base, 'profile': 'structured' if app_server else 'native_read',
              'dynamic_tools': options['dynamic_tools'] if app_server else ()}
    lead = {**base, 'profile': 'lead',
            'dynamic_tools': selected_tools('lead', workflow=options['workflow'])}
    plan = [lead, reader, {**base, 'profile': 'format_repair'}]
    plan.append({**reader, 'documentation_search': True})
    if app_server and not options.get('native_subagents'):
        from plumb.contracts.dialogue import dialogue_tool

        plan.append({**base, 'profile': 'dialogue', 'dynamic_tools': (dialogue_tool(),)})
    return plan


def run_checks(args, *, out, default_transport='exec'):
    plan = configured_probe_plan(args, default_transport=default_transport)
    return _run_plan(plan, args.output or capability_path(), out)


def _run_plan(plan, output, out):
    from plumb.executor.capability_probe import probe_capabilities
    from plumb.executor.capability_diagnostics import receipt_diagnostics
    from plumb.executor.capability_status import plan_status, receipt_status

    output = output.expanduser().resolve()
    passed = True
    for index, options in enumerate(plan):
        result = save_receipt(output, probe_capabilities(**options))
        runtime = receipt_status(options)
        summary = {name: result[name] for name in ('profile', 'transport', 'workflow', 'documentation_search', 'lab_observation_mode',
            'status', 'reason', 'failure_code', 'cleanup_confirmed', 'recorded_at',
            'process_started', 'observation_window', 'executor_result', 'provider_metrics') if name in result}
        ready = result['status'] == 'verified' and runtime['state'] == 'verified'
        summary.update(receipt=str(output), runtime_receipt=runtime['runtime_receipt'],
                       runtime_state=runtime['state'], runtime_ready=ready,
                       self_check_started=result.get('process_started') is not False, **receipt_diagnostics(result))
        if runtime.get('reason'):
            summary['runtime_reason'] = runtime['reason']
        passed = passed and ready
        # An environment failure affects every profile; unknown cleanup must not start another process.
        stopped = not result['cleanup_confirmed'] or result.get('failure_code') == 'capability_observer_unavailable'
        if index == len(plan) - 1 or stopped:
            batch = plan_status(plan)
            summary.update(batch_runtime_ready=batch['runtime_ready'], batch_status=batch,
                           runtime_ready=ready and batch['runtime_ready'])
            passed = passed and batch['runtime_ready']
        print(json.dumps(summary, ensure_ascii=False), file=out, flush=True)
        if stopped:
            break
    return 0 if passed else 1


def main():
    parser = argparse.ArgumentParser(description='Explicit target-free configured executor capability probe')
    parser.add_argument('--workspace', help='Workspace root (default: $PLUMB_WORKSPACE).')
    add_probe_arguments(parser)
    args = parser.parse_args()
    return _run_plan([configured_probe_options(args)], args.output or capability_path(), sys.stdout)
