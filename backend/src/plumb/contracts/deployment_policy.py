"""Freeze task preferences without turning an available laboratory into a required workflow."""

MODES = ('container', 'emulation')
RESEARCH_ORDERS = ('adaptive', 'deployment_first', 'parallel_static')


def policy_from_config(value=None):
    value = {} if value is None else value
    if not isinstance(value, dict) or set(value) - {'allowed_modes', 'research_order'}:
        raise ValueError('research.deployment accepts allowed_modes and research_order only.')
    modes = value.get('allowed_modes', list(MODES))
    if (not isinstance(modes, list) or not modes or any(mode not in MODES for mode in modes)
            or len(set(modes)) != len(modes)):
        raise ValueError('research.deployment.allowed_modes must select container and/or emulation once each.')
    order = value.get('research_order', 'adaptive')
    if order not in RESEARCH_ORDERS:
        raise ValueError('research.deployment.research_order must be adaptive, deployment_first or parallel_static.')
    # deployment_first is a host-owned gate, not a Lead preference: it must create and complete
    # the persisted cloud-environment preparation chain before ordinary product research.
    version = 2 if order == 'deployment_first' else 3
    return {'version': version, 'allowed_modes': list(modes), 'research_order': order}


def policy_for(store, task_id):
    grant = store._repo.load('task_capabilities', task_id)
    return grant[0].get('deployment_policy') if grant else None


def isolated_planning(state):
    return bool(state and (state.get('deployment_policy') or {}).get('version') == 2)


def lead_managed(value):
    return bool(value and (value.get('deployment_policy') or {}).get('version') == 3)


def is_deployment_execution_work(work) -> bool:
    """Canonical check for live deployment_engineer execution work (both lab:environment:* and dag:* bootstrap).

    Preserves bare empty ``research_stage == ''`` legacy/synthetic unit fixtures while ensuring
    T=0 bootstrapped deployment work never loses its compact business directive, same-author
    finalization recovery, or shared-node cleanup admission checks.
    """
    if work is None or getattr(work, 'exit_review_for', ''):
        return False
    if getattr(work, 'expert_id', '') != 'deployment_engineer':
        return False
    stage = str(getattr(work, 'research_stage', '') or '')
    return stage.startswith('lab:environment:') or stage.startswith('dag:')
