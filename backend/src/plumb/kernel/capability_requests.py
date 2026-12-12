"""Project frozen candidate contracts before ownership, without preparing a Session."""

from dataclasses import replace

from plumb.contracts.executor import SessionRequest
from plumb.contracts.host_tools import grant_for, session_read_spec
from plumb.executor.observation_policy import restrict_request
from plumb.executor.preflight import compatible_host_request
from plumb.executor.request_context import project_host_constraints
from plumb.kernel.delivery_identity import session_contract
from plumb.kernel.expert_policy import expert_subagents_enabled
from plumb.kernel.format_recovery import (
    FORMATS,
    SUBSTANTIVE_FINALIZATION,
    substantive_finalization_request,
)
from plumb.kernel.native_goals import attach_native_goal
from plumb.kernel.records import Session
from plumb.kernel.review_scope import assigned_evidence_review
from plumb.kernel.session_requests import attach_subagents_capability


def task_grant(store, task):
    grant = grant_for(store, task.task_id) or {'services': []}
    policy = grant.get('lab_observation') or task.lab_observation
    if not policy:
        return grant
    # A pre-binding check still uses the observation boundary frozen by the Task.
    return {**grant, 'lab_observation': policy,
            'node': grant.get('node') or {'node_id': policy['node_id']}}


def base_request(kernel, store, task, *, role='expert'):
    grant = task_grant(store, task)
    directory = store.sessions_root / kernel._product_id / task.task_id / 'capability-preflight'
    request = SessionRequest(task.task_id, str(directory), '', '', role=role, scope=task.scope,
        allowed_read_roots=(str(directory),), network_access=bool(grant.get('network_access')),
        lab_observation_mode=bool(task.lab_observation or grant.get('lab_observation')))
    return restrict_request(project_host_constraints(request, getattr(kernel._host_tools, 'config', None)))


def correction_request(base):
    return replace(base, tool_profile='format_repair', tool_contract_version=2, thread_id=None,
                   dynamic_tools=(), call_tool=None, documentation_search=False,
                   pending_input=None, input_delivered=None)


def exit_review_request(kernel, base):
    if kernel._host_tools is None or base.role != 'expert':
        return base
    return compatible_host_request(base, replace(base,
        dynamic_tools=(session_read_spec(),), documentation_search=False),
        supports_host_tools=getattr(kernel._executor, 'supports_host_tools', False))


def pending_repair(store, work):
    rows = [body for _, body, _ in store._repo.list_collection(FORMATS, work_order_id=work.work_order_id)
            if body['state'] in ('pending', 'running')]
    return rows[-1] if rows else None


def candidate_requests(kernel, store, work):
    if work.operation not in ('read', 'research') or getattr(kernel._executor, 'preflight', None) is None:
        return
    task = store.load_task(work.task_id).record
    base = base_request(kernel, store, task, role=kernel._work_role(work))
    from plumb.kernel.limited_report import request_for_work

    from plumb.kernel.goal_review import is_goal_review, restrict_request

    limited_report = request_for_work(store, work) is not None
    if is_goal_review(work):
        base = restrict_request(base)
    if limited_report:
        base = replace(base, network_access=False, documentation_search=False)
    if repair := pending_repair(store, work):
        if repair.get('mode') == SUBSTANTIVE_FINALIZATION:
            resumed = substantive_finalization_request(store, repair, base)
            if resumed is not None:
                yield kernel._executor, resumed
                return
        yield kernel._executor, correction_request(base)
        return
    if work.exit_review_for:
        request = exit_review_request(kernel, base)
    else:
        session = Session('capability-preflight', work.work_order_id, work.task_id, base.role,
                          **session_contract(work))
        request = _author_request(kernel, store, task, work, session, base)
        if limited_report or is_goal_review(work):
            yield kernel._executor, request
            yield kernel._executor, correction_request(base)
            return
        repair_or_review = bool(
            work.exit_review_for
            or getattr(work, 'acceptance_scope', 'research') == 'delivery_repair'
            or work.expert_id.startswith('review_')
            or work.research_stage.endswith(':challenge')
        )
        request = attach_subagents_capability(
            request,
            enabled=(not repair_or_review and _mounted_subagents_enabled(kernel, work)),
            supports_host_tools=bool(getattr(getattr(kernel, '_executor', None), 'supports_host_tools', False)),
            repair_or_review=repair_or_review,
        )
        request = attach_native_goal(store, session, request, work=work)
    yield kernel._executor, request
    yield kernel._executor, correction_request(base)


def _mounted_subagents_enabled(kernel, work) -> bool:
    mount_report = getattr(kernel, 'mount_report', None)
    if not callable(mount_report):
        return False
    try:
        report = mount_report(task_id=work.task_id)
    except Exception:
        return False
    entries = report.get('experts', ()) if isinstance(report, dict) else ()
    for entry in entries:
        if isinstance(entry, dict) and entry.get('expert_id') == work.expert_id and entry.get('path'):
            return expert_subagents_enabled(entry['path'])
    return False


def _author_request(kernel, store, task, work, session, base):
    if kernel._host_tools is None or base.role != 'expert':
        return base
    grant = task_grant(store, task)
    if assigned_evidence_review(store, work):
        grant = {'services': [], 'lab_observation': grant.get('lab_observation')}
    return compatible_host_request(base, replace(base,
        dynamic_tools=kernel._host_tools._specs(grant, work, session),
        documentation_search=bool(grant.get('documentation_search'))),
        supports_host_tools=getattr(kernel._executor, 'supports_host_tools', False))
