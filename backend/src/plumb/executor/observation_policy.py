"""Keep explicitly bounded SSH collection on the existing host-tool transport."""

from dataclasses import replace


OBSERVATION_TOOLS = frozenset((
    'plumb_session_read', 'plumb_observations', 'plumb_lab_observe', 'plumb_artifact_submit',
))


def restrict_request(request):
    """Apply the frozen task mode before attaching capabilities or repairing a result."""
    if not request.lab_observation_mode:
        return request
    from plumb.executor.tool_profiles import profile_for

    return replace(request, network_access=False, documentation_search=False,
                   tool_profile=profile_for(request))


def validate_request(request, transport):
    if not request.lab_observation_mode:
        return
    from plumb.executor.tool_profiles import capability_error, profile_for

    profile = profile_for(request)
    expected = 'lead' if request.role == 'lead' else 'structured'
    capability = request.capability_request
    reason = None
    if transport != 'app-server':
        reason = 'requires the app-server host-tool transport; native exec is not authorized.'
    elif request.role not in ('lead', 'expert') or profile not in (expected, 'format_repair'):
        reason = 'requires its lead, structured expert or isolated format-repair profile.'
    elif request.network_access or request.documentation_search:
        reason = 'does not authorize executor networking or documentation search.'
    elif capability and (capability.transport not in (None, 'app-server')
                         or capability.profile not in (None, profile)):
        reason = 'cannot substitute a different requested transport or profile.'
    elif capability and 'subagents' in (*capability.features.required, *capability.features.optional):
        reason = 'does not authorize required or optional subagents.'
    elif profile == 'format_repair' and (request.dynamic_tools or request.call_tool is not None):
        reason = 'does not give format repair research tools.'
    elif profile == 'lead' and not _planning_only(request.dynamic_tools):
        reason = 'does not give planning research execution tools.'
    elif profile == 'structured' and any(tool['name'] not in OBSERVATION_TOOLS for tool in request.dynamic_tools):
        reason = 'contains a tool outside the fixed observation contract.'
    if reason:
        raise capability_error('Lab observation mode ' + reason)


def require_subagents_allowed(request):
    if request.lab_observation_mode:
        from plumb.executor.tool_profiles import capability_error

        raise capability_error('Lab observation mode does not authorize subagent creation.')


def _planning_only(tools):
    from plumb.executor.lead_tools import names

    return all(tool['name'] in names() for tool in tools)
