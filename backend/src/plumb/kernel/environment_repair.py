"""Route explicit delegated gaps and aggregate all current gaps before one recheck."""

from dataclasses import replace
import json

from plumb.contracts.environment import environment_for
from plumb.kernel.dialogue_admission import input_wait_reason
from plumb.kernel.environment_responsibility import bindings, binding_current
from plumb.kernel.execution import execution_block_reason
from plumb.kernel.research_contract import enabled
from plumb.kernel.repair_graph import blocking_edges, path_between
from plumb.kernel.runtime_prerequisites import ASSIGNED, RECHECK, pending_gap_requests, pending_runtime_gaps
from plumb.kernel.store import Stored

ROUTED = 'environment_gap_routed'
RECHECK_GRANTED = 'environment_recheck_granted'
RESULT_KIND = 'environment-gap-result'


def routes(store, task_id):
    rows = store.list_events(task_id, kinds=(ROUTED,))
    superseded = {row['supersedes'] for row in rows if row.get('supersedes')}
    return [row for row in rows if row['route_id'] not in superseded]


def route_request_current(store, route, *, pending=None):
    pending = pending_gap_requests(store, route['task_id']) if pending is None else pending
    request = pending.get(route['consumer_work_order_id'])
    consumer = store.load_work_order(route['consumer_work_order_id']).record
    return bool(request and request['request_id'] == route['request_id']
                and request['attempt'] == route['consumer_attempt'] == consumer.attempts)


def advance_repairs(store, ids, evidence, task_id):
    if not enabled(store, task_id):
        return ()
    if not routes(store, task_id) and not pending_gap_requests(store, task_id):
        return ()
    with store.transaction() as transaction:
        if execution_block_reason(transaction, task_id) or input_wait_reason(transaction, task_id):
            return ()
        created = list(settle_repair_routes(transaction, ids, evidence, task_id))
        created.extend(_route_requests(transaction, ids, evidence, task_id))
        return tuple(created)


def settle_repair_routes(store, ids, evidence, task_id):
    """Use the caller's settlement transaction before another attempt can be claimed."""
    if (not enabled(store, task_id) or execution_block_reason(store, task_id)
            or input_wait_reason(store, task_id)):
        return ()
    _recheck_requests(store, ids, task_id)
    return tuple(_handover_live_routes(store, ids, evidence, task_id))


def _route_requests(store, ids, evidence, task_id):
    current = pending_runtime_gaps(store, task_id)
    prior = routes(store, task_id)
    groups = {}
    for gap in current:
        identity = gap['consumer_work_order_id'], gap['request_id'], gap['gap_id']
        if gap['resolver_work_order_id'] or any(_route_matches(row, identity) for row in prior):
            continue
        owners = [row for row in bindings(store, task_id)
                  if row['instance_evidence_ref'] == gap['target_instance_ref']
                  and gap['condition_kind'] in row['condition_kinds'] and binding_current(store, row)]
        if len(owners) != 1:
            continue
        owner = owners[0]
        groups.setdefault((identity[0], identity[1], owner['binding_id']), (owner, []))[1].append(gap)
    created = [_create_route(store, ids, evidence, owner, gaps) for owner, gaps in groups.values()]
    return [identifier for identifier in created if identifier]


def _route_matches(route, identity):
    return (route['consumer_work_order_id'], route['request_id']) == identity[:2] and identity[2] in route['gap_ids']


def _create_route(store, ids, evidence, binding, gaps, *, supersedes=''):
    consumer_id, request_id = gaps[0]['consumer_work_order_id'], gaps[0]['request_id']
    consumer = store.load_work_order(consumer_id).record
    source = store.load_work_order(binding['source_work_order_id']).record
    source_request = pending_gap_requests(store, consumer.task_id)[consumer_id]
    live = _live_owner(store, source, binding)
    reuse = source.status == 'pending' and _same_contract(source, binding)
    if live or reuse:
        edges = blocking_edges(store, consumer.task_id, pending_runtime_gaps(store, consumer.task_id))
        if path_between(edges, source.work_order_id, consumer_id):
            return None
    route_id = ids.mint('environment-route')
    state = environment_for(store, consumer.task_id)
    route = {'kind': ROUTED, 'task_id': consumer.task_id, 'route_id': route_id,
             'binding_id': binding['binding_id'], 'consumer_work_order_id': consumer_id,
             'consumer_attempt': consumer.attempts, 'request_id': request_id,
             'gap_ids': [row['gap_id'] for row in gaps], 'gaps': gaps,
             'instance_evidence_ref': binding['instance_evidence_ref'],
             'material_generation': state['material_generation'],
             'environment_generation': state['generation'], 'supersedes': supersedes, 'simulation': True}
    resolver_id = source.work_order_id if live or reuse else ids.mint('wo')
    route.update(resolver_work_order_id=resolver_id, resolver_session_id=live,
                 pure_source=pure_gap_source(store, source_request), live_owner=bool(live))
    if not live:
        _create_successor(store, evidence, source, binding, route)
    store.append_event(ids.mint('evt'), route)
    for gap in gaps:
        store.append_event(ids.mint('evt'), {**route, 'kind': ASSIGNED,
            'gap_id': gap['gap_id'], 'reason': 'Current gap matched the frozen Lead delegation.'})
    return resolver_id


def _live_owner(store, source, binding):
    if source.status != 'running' or not _same_contract(source, binding):
        return ''
    sessions = [item.record for item in store.list_inflight_sessions()
                if item.record.work_order_id == source.work_order_id and not item.record.repair_of_session_id]
    return sessions[0].session_id if len(sessions) == 1 else ''


def _same_contract(source, binding):
    return source.goal == binding['goal'] and list(source.acceptance) == binding['acceptance']


def _handover_live_routes(store, ids, evidence, task_id):
    pending = pending_gap_requests(store, task_id)
    created = []
    for route in routes(store, task_id):
        if not route['live_owner'] or not route_request_current(store, route, pending=pending):
            continue
        source = store.load_work_order(route['resolver_work_order_id']).record
        if _source_still_settling(store, source, route):
            continue
        owner = next((row for row in bindings(store, task_id) if row['binding_id'] == route['binding_id']), None)
        if not owner or not binding_current(store, owner, allowed_work_ids=(source.work_order_id,)):
            continue
        identifier = _create_route(store, ids, evidence, owner, route['gaps'], supersedes=route['route_id'])
        if identifier:
            created.append(identifier)
    return created


def _source_still_settling(store, source, route):
    from plumb.kernel.format_recovery import FORMATS
    from plumb.kernel.observation_lineage import observation_source

    session = store.load_session(route['resolver_session_id']).record
    if session.status == 'running' or source.status == 'paused':
        return True
    formats = [row for _, row, _ in store._repo.list_collection(FORMATS, work_order_id=source.work_order_id)]
    if any(row['source_session_id'] == session.session_id and row['state'] in ('pending', 'running')
           for row in formats):
        return True
    if source.waiting_for not in ('exit_gate_review', 'exit_review_format_blocked'):
        return source.status == 'waiting'
    deliveries = store.list_deliveries_for_work_order(source.work_order_id)
    return bool(deliveries and deliveries[-1]['attempt'] == source.attempts
                and observation_source(store, source, deliveries[-1]['session_id']) == session.session_id)


def _create_successor(store, evidence, source, binding, route):
    reference = route['route_id'] + '-assignment'
    body = {'binding': binding, 'assignment': route, 'result_contract': result_contract()}
    evidence.put(source.task_id, reference, json.dumps(body, ensure_ascii=False).encode(),
                 kind='environment-repair-assignment')
    inputs = tuple(dict.fromkeys([reference, *[ref for gap in route['gaps'] for ref in gap['evidence_refs']]]))
    if route['resolver_work_order_id'] == source.work_order_id:
        # A pending retry can receive the exact assignment before its next claim;
        # duplicating its unchanged contract would create two competing owners.
        fresh = store.load_work_order(source.work_order_id)
        updated = replace(fresh.record, inputs=tuple(dict.fromkeys((*fresh.record.inputs, *inputs))))
        store.save_work_order(Stored(updated, fresh.revision))
        return
    work = replace(source, work_order_id=route['resolver_work_order_id'], goal=binding['goal'],
        acceptance=tuple(binding['acceptance']), status='pending', attempts=0,
        inputs=inputs, dependency_inputs=(), depends_on=(), parent_delivery=None,
        waiting_for='', wait_reason='', wait_generation=None, material_dependencies=(),
        material_requirements=(), prerequisite_request_ids=(), replacement_of='', replacement_reason='',
        research_questions=(), research_subjects=(), research_required_inputs=())
    store.create_work_order(work)


def result_contract():
    return ('For every assigned gap, produce evidence_produced with kind=environment-gap-result '
        'and content a JSON object {binding_id,consumer_work_order_id,consumer_attempt,request_id,gap_id,'
        'instance_evidence_ref,outcome,evidence_refs,reason}. outcome is repaired, no_change or unresolved. '
        'Cite new original host observations from this resolver attempt, not receipt of the assignment. '
        'Cite this result evidence ID in goal_coverage, so the independent reviewer receives it. '
        'Keep the full original role outputs and independent exit review. No result marks a consumer '
        'criterion met. Include unrelated research findings only as findings; mixed results wait for Lead.')


def pure_gap_source(store, request):
    source = next((row for row in store.list_deliveries_for_work_order(request['work_order_id'])
                   if row['delivery_id'] == request['request_id']), None)
    output = source and source.get('output') or {}
    return bool(output.get('runtime_prerequisite_gaps') and not any(output.get(key) for key in
        ('findings', 'artifacts', 'artifact_refs', 'evidence_produced', 'material_dependencies',
         'external_input_requests', 'host_control_waits'))
        and all(row['verdict'] != 'met' for row in output.get('goal_coverage', ())))


def _recheck_requests(store, ids, task_id):
    from plumb.kernel.delivery_waits import refresh_wait_state
    from plumb.kernel.external_input import legacy_runtime_recheck_id
    from plumb.kernel.repair_results import request_results

    for consumer_id, request in pending_gap_requests(store, task_id).items():
        consumer = store.load_work_order(consumer_id)
        if consumer.record.status != 'waiting':
            continue
        resolved = request_results(store, request)
        if not resolved or {row['gap_id'] for row in resolved} != {row['gap_id'] for row in request['gaps']}:
            continue
        row = {'kind': RECHECK_GRANTED, 'task_id': task_id, 'work_order_id': consumer_id,
               'request_id': request['request_id'], 'consumer_attempt': consumer.record.attempts,
               'recheck_attempt': consumer.record.attempts + 1, 'gap_results': resolved,
               'material_generation': environment_for(store, task_id)['material_generation'],
               'environment_generation': environment_for(store, task_id)['generation'], 'simulation': True}
        store.append_event(ids.mint('evt'), row)
        store.append_event(ids.mint('evt'), {**row, 'kind': RECHECK,
            'legacy_external_input_request_id': legacy_runtime_recheck_id(store, task_id, request),
            'reason': 'All current gaps have exact independently accepted evidence; recheck the unchanged contract.'})
        refresh_wait_state(store, consumer_id)
