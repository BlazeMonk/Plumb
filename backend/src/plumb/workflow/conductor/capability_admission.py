"""Declare the selected workflow's known capabilities before its first Lead call."""

from dataclasses import replace

from plumb.contracts.executor import CapabilityRequest, FeatureSet
from plumb.contracts.host_tools import tool_specs
from plumb.executor.preflight import compatible_host_request, check_requests
from plumb.kernel.artifact_staging import artifact_batch_submit_spec, artifact_submit_spec
from plumb.kernel.capability_admission import (
    block_capability as block_kernel_capability, candidate_problem,
)
from plumb.kernel.capability_requests import (
    base_request, candidate_requests as kernel_candidate_requests, correction_request,
    exit_review_request, task_grant,
)
from plumb.kernel.format_recovery import SUBSTANTIVE_FINALIZATION, substantive_finalization_request
from plumb.workflow.conductor.lead_format import latest_lead_format


def _author_tools(grant):
    artifact = artifact_submit_spec()
    if grant.get('lab_observation'):
        from plumb.contracts.observation_tools import inline_artifact_spec

        return (*tool_specs(grant), inline_artifact_spec(artifact))
    return (*tool_specs(grant), artifact, artifact_batch_submit_spec())


def _task_author(kernel, task, grant, base):
    author = base
    if kernel._host_tools is not None:
        author = compatible_host_request(base, replace(base,
            dynamic_tools=_author_tools(grant),
            documentation_search=bool(grant.get('documentation_search'))),
            supports_host_tools=getattr(kernel._executor, 'supports_host_tools', False))
    if task.goal_criteria:
        author = replace(author, capability_request=CapabilityRequest(transport='app-server',
            features=FeatureSet(required=('native_goal',), parameters=(
                ('native_goal_objective', 'Check the authorized task author contract before planning.'),))))
    return author


def task_requests(conductor, store, task_id, *, review_only=False):
    from plumb.kernel.research_contract import enabled
    from plumb.executor.capability_selection import selected_tools

    kernel = conductor._kernel
    task = store.load_task(task_id).record
    base = base_request(kernel, store, task)
    lead = replace(base, role='lead', tool_profile='lead',
        dynamic_tools=selected_tools('lead', workflow='adaptive' if enabled(store, task_id) else 'fixed'))
    state = latest_lead_format(store, task_id)
    if state and state['state'] in ('pending', 'running'):
        lead_base = replace(base, role='lead')
        if state.get('mode') == SUBSTANTIVE_FINALIZATION:
            resumed = substantive_finalization_request(store, state, lead_base)
            if resumed is not None:
                yield conductor._executor, resumed
                return
        yield conductor._executor, correction_request(lead_base)
        return
    yield conductor._executor, lead
    # Correction is part of this workflow, even before a malformed reply needs it.
    yield conductor._executor, correction_request(replace(base, role='lead'))
    if review_only:
        return
    author = _task_author(kernel, task, task_grant(store, task), base)
    yield kernel._executor, author
    review = exit_review_request(kernel, base)
    if review != author:
        yield kernel._executor, review
    yield kernel._executor, correction_request(base)


def candidate_requests(conductor, store, work):
    return kernel_candidate_requests(conductor._kernel, store, work)


def capability_problem(conductor, store, task_id, *, candidate=None, review_only=False):
    if candidate is not None:
        return candidate_problem(conductor._kernel, store, candidate)
    state = latest_lead_format(store, task_id)
    repairing = state and state['state'] in ('pending', 'running')
    return check_requests(task_requests(conductor, store, task_id, review_only=review_only),
        work_order_id=state.get('work_order_id') if repairing else None,
        logical_delivery_id=state.get('logical_delivery_id') if repairing else None)


def block_capability(conductor, task_id, error):
    block_kernel_capability(conductor._kernel, task_id, error)
