"""Read existing capability evidence without starting an executor or a probe."""

from dataclasses import replace

from plumb.executor.base import ExecutorError
from plumb.executor.capability_selection import transport_problem
from plumb.executor.observation_policy import restrict_request
from plumb.executor.tool_profiles import capability_error, profile_for, require_capability


def compatible_host_request(original, attached, *, supports_host_tools):
    if original.lab_observation_mode or attached.lab_observation_mode:
        # Hiding host tools would turn a bounded reader into an unrestricted native-read request.
        return restrict_request(replace(attached, lab_observation_mode=True))
    if (not supports_host_tools and attached.dynamic_tools
            and all(tool['name'] in ('plumb_session_read', 'plumb_artifact_submit',
                                    'plumb_artifact_submit_batch', 'plumb_docs_read')
                    for tool in attached.dynamic_tools)):
        # Exec can perform local reads and documentation search without a host-tool transport.
        return replace(attached, dynamic_tools=(), call_tool=None, prompt=original.prompt)
    return attached


def require_preflight(executor, request, transport):
    from plumb.executor.native_goal_capability import native_goal_requested

    request = replace(request, tool_profile=profile_for(request), capability_receipt=None)
    if reason := transport_problem(request.tool_profile, request.dynamic_tools, transport):
        raise capability_error(reason, failure_code='unsupported_transport')
    try:
        if native_goal_requested(request):
            return _goal_preflight(executor, request, transport)
        return require_capability(request, executor.executable, request.model or executor.model,
                                  executor.provider, transport)
    except OSError as error:
        # No Session exists yet to classify local identity-file failures at this boundary.
        raise capability_error('Executor capability preflight could not read local identity: ' + str(error),
                               state='unreadable', failure_code='capability_identity_unreadable') from error


def _goal_preflight(executor, request, transport):
    from plumb.executor.observation_policy import validate_request
    from plumb.executor.native_goal_capability import ordinary_request, require_native_goal, validate_native_goal
    from plumb.executor.tool_profiles import _require_ordinary_capability

    validate_request(request, transport)
    validate_native_goal(request, transport)
    model = request.model or executor.model
    ordinary = profile_for(request)
    reads = ((ordinary, lambda: _require_ordinary_capability(
        ordinary_request(request), executor.executable, model, executor.provider, transport)),
        ('native_goal', lambda: require_native_goal(request, executor.executable, model, executor.provider)))
    receipts, failures = {}, []
    for profile, read in reads:
        try:
            receipts[profile] = read()
        except (ExecutorError, OSError) as error:
            if isinstance(error, OSError):
                error = capability_error('Executor capability preflight could not read local identity: ' + str(error),
                                         state='unreadable', failure_code='capability_identity_unreadable')
            failures.append(_failure(request, error, profile=profile))
    if error := capability_failure(failures):
        raise error
    base, goal = receipts[ordinary], receipts['native_goal']
    return {**base, 'features': [*base.get('features', []), 'native_goal'],
            'parameters': [*base.get('parameters', []), 'native_goal_objective'], 'native_goal_runtime': goal}


def _failure(request, error, *, profile=None, work_order_id=None, logical_delivery_id=None):
    return {'profile': profile or profile_for(request), 'role': request.role,
            'work_order_id': work_order_id, 'logical_delivery_id': logical_delivery_id,
            'reason': str(error), 'diagnostics': error.diagnostics}


def check_requests(requests, *, work_order_id=None, logical_delivery_id=None):
    failures = []
    for executor, request in requests:
        if preflight := getattr(executor, 'preflight', None):
            try:
                preflight(request)
            except ExecutorError as error:
                parts = error.diagnostics.get('capability_failures', [_failure(request, error)])
                failures.extend({**part, 'work_order_id': work_order_id,
                                 'logical_delivery_id': logical_delivery_id} for part in parts)
    return capability_failure(failures)


def capability_failure(failures):
    if not failures:
        return None
    reasons = list(dict.fromkeys(row['reason'] for row in failures))
    return ExecutorError('\n'.join(reasons), diagnostics={**failures[0]['diagnostics'],
        'capability_failures': failures, 'process_started': False, 'turn_start_attempted': False,
        'self_check_started': False})
