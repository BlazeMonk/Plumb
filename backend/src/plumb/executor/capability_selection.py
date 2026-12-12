"""Select a declared capability contract without changing the research workflow."""


def selected_tools(profile, tools=(), *, workflow='adaptive'):
    if workflow not in ('adaptive', 'fixed'):
        raise ValueError('Capability workflow must be adaptive or fixed.')
    if profile == 'lead' and workflow == 'adaptive' and not tools:
        from plumb.executor.lead_tools import specifications

        return specifications()
    return tuple(tools)


def transport_problem(profile, tools, transport):
    if transport != 'exec' or not tools:
        return ''
    if profile == 'lead':
        return ('This Lead coordination contract requires app-server. Select '
                'PLUMB_CODEX_TRANSPORT=app-server for adaptive research and '
                '--transport app-server for its executor check. --workflow fixed checks '
                'only existing fixed/non-reform capabilities; it does not change a Task.')
    return 'Configured research tools require PLUMB_CODEX_TRANSPORT=app-server.'
