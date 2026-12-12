"""Concise research contract and target material authority lines for Conductor."""

import json

from plumb.contracts.environment import environment_for
from plumb.contracts.host_tools import grant_for
from plumb.kernel.direct_materials import target_source
from plumb.kernel.research_contract import contract_for, enabled


def research_lines(store, task_id):
    if not enabled(store, task_id):
        return ()
    contract = contract_for(store, task_id)
    lines = []
    if environment_for(store, task_id) is not None:
        from plumb.kernel.environment_responsibility import responsibility_brief

        lines.extend(responsibility_brief(store, task_id))
    lines.extend((
        _material_authority(store, task_id),
        'research_outcomes: ' + json.dumps(contract['outcome_criteria'], ensure_ascii=False),
        'research_contract: Each work order owns a cohesive subquestion with concise goal-level '
        'acceptance. Use depends_on only for upstream whole-order dependencies; Blackboard port '
        'artifacts mount automatically via PortBus. If binding direct_material_authority in '
        'material_requirements, set "request_id":"" and "source_refs":["<source_ref>"], '
        '"access":"direct", "representation":"files", "coverage":[] (or omit material_requirements '
        'when PortBus/targets suffice; never invent a request_id).',
    ))
    return tuple(lines)


def _material_authority(store, task_id):
    grant = grant_for(store, task_id) or {}
    task = store.load_task(task_id).record
    return 'direct_material_authority: ' + json.dumps({
        'source_ref': target_source(task_id),
        'remote_target': grant.get('remote_target'),
        'authorized_local_read_roots': list(task.read_roots),
    }, ensure_ascii=False)
