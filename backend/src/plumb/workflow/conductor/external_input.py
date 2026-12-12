"""A new user input can justify a recheck; it cannot certify the missing condition."""

import json
from dataclasses import replace

from plumb.kernel.external_input import pending_requests
from plumb.kernel.runtime_prerequisites import gap_brief
from plumb.kernel.store import Stored
from plumb.kernel.wait_classification_inputs import classification_recheck_basis
from plumb.persistence.leader_inputs import list_leader_inputs
from plumb.workflow.conductor.repair_resolution import repair_brief


def input_brief(store, task_id, *, evidence=None):
    from plumb.kernel.host_waits import host_wait_brief, pending_host_waits
    from plumb.kernel.runtime_prerequisites import pending_gap_requests
    from plumb.workflow.conductor.repair_resolution import repair_candidates

    requests = pending_requests(store, task_id)
    requests = {key: {**request, 'classification_recheck_basis': classification_recheck_basis(store, task_id, request)}
                for key, request in requests.items()}
    gaps = pending_gap_requests(store, task_id)
    host_waits = pending_host_waits(store, task_id)
    lines = [
        *(host_wait_brief(store, task_id) if requests or gaps or host_waits else ()),
        *(gap_brief(store, task_id) if gaps else ()),
        'external_input_waits: ' + json.dumps(list(requests.values()), ensure_ascii=False),
    ]
    if gaps:
        lines.append(
            'runtime_gap_policy: Route every runtime_prerequisite_wait without an active resolver via '
            'gap_assignments:[{gap_id,consumer_work_order_id,work_order_index,reason}]. '
            'Runtime-gap resolvers are associated by gap_assignments; leave rebind_dependents=[] for '
            'runtime-gap resolvers.'
        )
    if requests:
        lines.extend((
            'wait_classification_policy: plumb_request_wait_classification may ask the original author '
            'to classify an eligible frozen external wait against its typed HostWait source.',
            'external_input_policy: Return input_resolutions:[{work_order_id,request_id,input_ids,reason}] '
            'only when queued/accepted user inputs provide a concrete basis to recheck external_input_waits; '
            'otherwise return input_resolutions=[].',
        ))
    candidates = repair_candidates(store, task_id, evidence=evidence)
    if candidates:
        lines.extend(repair_brief(store, task_id, evidence=evidence))
    elif gaps:
        lines.append('repair_recheck_candidates: []')
        lines.append(
            'runtime_gap_resolution_status: No eligible independently-verified repair candidates '
            'exist for current waits yet; return repair_resolutions=[] and runtime_gap_resolutions=[]. '
            'Do not repeat rejected resolution proposals; either route an authorized resolver/independent '
            'verification or advance an alternative research branch.'
        )
    return tuple(lines)


def resolution_available(store, task_id, input_ids):
    if store.load_task(task_id).record.status != 'running':
        return False
    visible = _visible_inputs(store, task_id) & set(input_ids)
    for work_id, request in pending_requests(store, task_id).items():
        if not (visible.difference(request['existing_input_ids'])
                or classification_recheck_basis(store, task_id, request)):
            continue
        work = store.load_work_order(work_id).record
        if work.status == 'waiting' and work.waiting_for == 'external_input':
            return True
    return False


def resolution_problem(store, task_id, plan, input_ids, *, review_only=False, immutable_inputs=False,
                       observed_results=None):
    if not plan.input_resolutions:
        return ''
    if immutable_inputs:
        return 'External input rechecks are not allowed in fixed-input planning; return input_resolutions=[].'
    if review_only or store.load_task(task_id).record.status != 'running':
        return 'External input rechecks require an active ordinary planning turn.'
    requests = pending_requests(store, task_id)
    if not requests:
        return ('No external-input request is pending; return input_resolutions=[]. '
                'Internal dependencies belong in next_work_orders[].depends_on, not input_resolutions.')
    visible = _visible_inputs(store, task_id)
    assessed = {row['input_id'] for row in plan.input_assessments
                if row['disposition'] in ('accepted', 'partial')}
    seen = set()
    for row in plan.input_resolutions:
        work_id = row['work_order_id']
        request = requests.get(work_id)
        if not request:
            return ('input_resolutions.work_order_id must identify a pending external-input request; '
                    'use next_work_orders[].depends_on for internal dependencies.')
        if work_id in seen:
            return 'Each external-input request may appear in input_resolutions at most once.'
        if row['request_id'] != request['request_id']:
            return 'input_resolutions.request_id must match the current request for its work_order_id.'
        work = store.load_work_order(work_id).record
        if work.status != 'waiting' or work.waiting_for != 'external_input':
            return 'Only work waiting for this external input can be requeued.'
        carried = {item['input_id'] for item in classification_recheck_basis(store, task_id, request)}
        if set(row['input_ids']).intersection(carried) and (
                (observed_results or {}).get(work_id, {}).get('delivery_id') != request['request_id']):
            return 'Classification input rechecks require this turn to observe the exact retained request delivery.'
        if problem := _input_problem(row, request, set(input_ids), visible, assessed, carried):
            return problem
        seen.add(work_id)
    return ''


def _visible_inputs(store, task_id):
    return {row['input_id'] for row in list_leader_inputs(store, task_id) if row['status'] == 'queued'}


def _input_problem(row, request, snapshot, visible, assessed, carried=()):
    supplied = set(row['input_ids'])
    if not supplied:
        return 'External input rechecks require at least one new user input ID.'
    if supplied.intersection(request['existing_input_ids']):
        return 'External input rechecks require user inputs supplied after the current request.'
    current = supplied.difference(carried)
    if not current <= snapshot:
        return ('input_resolutions.input_ids must come from this planning snapshot; '
                'internal work/delivery IDs and later user inputs are not eligible.')
    if not current <= visible:
        return 'input_resolutions.input_ids must still be queued user inputs for this task.'
    if not current <= assessed:
        return 'Every recheck input must be assessed accepted or partial in this plan.'
    return ''


def apply_resolutions(store, ids, task_id, session_id, plan):
    from plumb.kernel.delivery_waits import refresh_wait_state

    # Validation and all plan mutations share the caller's transaction, including pause fencing.
    for row in plan.input_resolutions:
        request = pending_requests(store, task_id)[row['work_order_id']]
        basis = [item for item in classification_recheck_basis(store, task_id, request)
                 if item['input_id'] in row['input_ids']]
        store.append_event(ids.mint('evt'), {
            'kind': 'external_input_recheck_requested', 'task_id': task_id, 'session_id': session_id,
            **row, **({'classification_recheck_basis': basis} if basis else {}), 'simulation': True,
        })
        refresh_wait_state(store, row['work_order_id'])
