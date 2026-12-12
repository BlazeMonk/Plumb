"""Production goal acceptance has its own receipt; primitive observations cannot admit it."""

from datetime import datetime, timezone
import json

from plumb.executor.base import ExecutorError
from plumb.executor.native_goal_capability import receipt_path, receipt_problem, runtime_identity
from plumb.executor.native_goal_probe_cli import _configured_options, _save


def run_goal_check(args, *, out):
    from plumb.executor.native_goal_check import check_native_goal

    options = _configured_options(args)
    path = _runtime_path(options)
    result = check_native_goal(options, observation_seconds=args.observe_seconds)
    result['recorded_at'] = datetime.now(timezone.utc).isoformat()
    _save(path, result)
    return _report(result, options, path, out)


def run_runtime_status(args, *, out):
    if args.receipt is not None:
        raise ValueError('Runtime readiness reads its configured receipt; omit --receipt.')
    options = _configured_options(args)
    path = _runtime_path(options)
    result = json.loads(path.read_text()) if path.is_file() else {'status': 'missing'}
    return _report(result, options, path, out)


def _runtime_path(options):
    return receipt_path(workspace=options['workspace'], network_access=options.get('network_access', False),
                        lab_observation_mode=options.get('lab_observation_mode', False))


def _report(result, options, path, out):
    try:
        identity = runtime_identity(options['executable'], options['model'], options['provider'],
                                    cwd=options['workspace'], network_access=options.get('network_access', False),
                                    lab_observation_mode=options.get('lab_observation_mode', False),
                                    secret_env_names=options.get('secret_env_names', ()))
    except ExecutorError as error:
        if error.diagnostics.get('probe_failure_code') != 'capability_identity_unreadable':
            raise
        summary = {'status': 'unreadable', 'reason': str(error), 'receipt': str(path),
                   'failure_code': 'capability_identity_unreadable', 'runtime_ready': False,
                   'ordinary_capability_required': True, 'product_acceptance': False, 'self_check_started': False}
        print(json.dumps(summary, ensure_ascii=False, indent=2), file=out, flush=True)
        return 1
    problem = receipt_problem(result, identity)
    if not isinstance(result, dict):
        result = {'status': 'unreadable'}
    summary = {key: result[key] for key in ('status', 'recorded_at', 'failure_code', 'checks',
               'cleanup_confirmed', 'probe_directory', 'lab_observation_mode') if key in result}
    # Ordinary profile admission remains a separate prerequisite at dispatch time.
    summary.update(receipt=str(path), runtime_ready=problem is None,
                   ordinary_capability_required=True, product_acceptance=False)
    if problem:
        summary['reason'] = problem
    print(json.dumps(summary, ensure_ascii=False, indent=2), file=out, flush=True)
    return 0 if problem is None else 1
