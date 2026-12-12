"""An accepted repair is useful only for its exact request, gap and new observations."""

import json
from fnmatch import fnmatchcase

from plumb.contracts.environment import environment_for
from plumb.kernel.environment_repair import ROUTED, RESULT_KIND, route_request_current, routes
from plumb.kernel.environment_responsibility import bindings, binding_current
from plumb.kernel.observation_lineage import observation_source
from plumb.kernel.work_dependencies import accepted_dependency
from plumb.persistence.environment_state import host_observations

RESULT_FIELDS = frozenset(('binding_id', 'consumer_work_order_id', 'consumer_attempt', 'request_id',
                           'gap_id', 'instance_evidence_ref', 'outcome', 'evidence_refs', 'reason'))


def request_results(store, request):
    task_id = request['task_id']
    current_routes = [row for row in routes(store, task_id)
                      if row['consumer_work_order_id'] == request['work_order_id']
                      and row['request_id'] == request['request_id']
                      and row['consumer_attempt'] == request['attempt']]
    result = []
    for route in current_routes:
        result.extend(_route_results(store, route, current_routes))
    # Two purported resolutions of one gap are ambiguous; do not choose by recency.
    return result if len({row['gap_id'] for row in result}) == len(result) else []


def _route_results(store, route, current_routes):
    binding = next((row for row in bindings(store, route['task_id'])
                    if row['binding_id'] == route['binding_id']), None)
    allowed = {row['resolver_work_order_id'] for row in current_routes
               if row['binding_id'] == route['binding_id']}
    if not binding or not binding_current(store, binding, allowed_work_ids=allowed):
        return []
    work = store.load_work_order(route['resolver_work_order_id']).record
    delivery = accepted_dependency(store, route['task_id'], work.work_order_id)
    if not delivery or not _reviewed(store, work, delivery):
        return []
    output = delivery['output']
    results = _parsed_results(output)
    selected = []
    for gap_id in route['gap_ids']:
        matching = [(ref, row) for ref, row in results if _matches(row, route, gap_id)]
        if len(matching) != 1:
            continue
        reference, result = matching[0]
        if result['outcome'] not in ('repaired', 'no_change') or not _cited(output, reference):
            continue
        if not _new_observations(store, work, route, result, delivery['session_id']):
            continue
        selected.append({**result, 'result_evidence_ref': reference, 'route_id': route['route_id'],
            'repair_work_order_id': work.work_order_id, 'repair_attempt': work.attempts,
            'repair_delivery_id': delivery['delivery_id'],
            'source_delivery_id': delivery.get('source_delivery_id') or delivery['delivery_id'],
            'review_work_order_id': delivery.get('review_work_order_id', ''),
            'review_delivery_id': delivery.get('review_delivery_id', ''),
            'pure_chain': route['pure_source'] and _pure_repair(work, output, route, delivery.get('artifacts', ()))})
    return selected


def _reviewed(store, work, delivery):
    if any(row.get('kind') == 'expert_exit_review_settled' and row['accepted']
           and row['work_order_id'] == work.work_order_id and row['attempt'] == work.attempts
           and row['source_delivery_id'] == delivery.get('source_delivery_id')
           and row['review_work_order_id'] == delivery.get('review_work_order_id')
           and row['review_delivery_id'] == delivery.get('review_delivery_id')
           for row in store.list_events(work.task_id, kinds=('expert_exit_review_settled',))):
        return True
    # In PortBus mode, machine_only environment resolvers (deployment_engineer / env_doctor)
    # settle via L0 port gates without legacy expert_exit_review_settled events; objective host
    # plumb_lab_verify evidence is still strictly enforced downstream by _new_observations().
    from plumb.kernel.port_publication import has_port_bus

    return bool(
        has_port_bus(store, work.task_id)
        and work.expert_id in ('deployment_engineer', 'env_doctor')
        and delivery.get('disposition') == 'accepted'
        and delivery.get('attempt') == work.attempts
    )


def _parsed_results(output):
    results = []
    for item in output.get('evidence_produced', ()):
        if item['kind'] != RESULT_KIND:
            continue
        try:
            row = json.loads(item['content'])
        except (TypeError, ValueError):
            continue
        if not isinstance(row, dict) or set(row) != RESULT_FIELDS:
            continue
        if row['outcome'] not in ('repaired', 'no_change', 'unresolved'):
            continue
        if not isinstance(row['reason'], str) or not row['reason'].strip():
            continue
        refs = row['evidence_refs']
        if not isinstance(refs, list) or not refs or any(not isinstance(ref, str) for ref in refs):
            continue
        results.append((item['evidence_id'], row))
    return results


def _matches(result, route, gap_id):
    return all(result[key] == route[key] for key in
               ('binding_id', 'consumer_work_order_id', 'consumer_attempt', 'request_id', 'instance_evidence_ref')) \
        and result['gap_id'] == gap_id


def _cited(output, reference):
    return any(reference in row.get('evidence_ref', ()) for row in output.get('goal_coverage', ()))


def _new_observations(store, work, route, result, session_id):
    source_session_id = observation_source(store, work, session_id)
    if not source_session_id:
        return False
    calls = host_observations(store, work.task_id, successful=False)
    state = environment_for(store, work.task_id)
    events = store.list_events(work.task_id, kinds=('host_tool', ROUTED))
    positions = {(row.get('session_id'), row.get('call_id')): index
                 for index, row in enumerate(events) if row.get('kind') == 'host_tool'}
    route_position = next(index for index, row in enumerate(events)
                          if row.get('kind') == ROUTED and row['route_id'] == route['route_id'])
    for reference in result['evidence_refs']:
        call = calls.get(reference)
        if not call or call['work_order_id'] != work.work_order_id or call['session_id'] != source_session_id:
            return False
        if call['name'] not in ('plumb_lab_verify', 'plumb_lab_read', 'plumb_lab_observe', 'plumb_lab_inspect'):
            return False
        session = store.load_session(call['session_id']).record
        if session.work_order_id != work.work_order_id or call['result'].get('cleanup_confirmed') is not True:
            return False
        if call['result'].get('material_generation') != state['material_generation']:
            return False
        if positions.get((call['session_id'], call['call_id']), -1) <= route_position:
            return False
    binding = next((row for row in bindings(store, work.task_id) if row['binding_id'] == route['binding_id']), None)
    return bool(binding and any(calls[ref]['name'] == 'plumb_lab_verify'
                and calls[ref]['arguments']['spec'] == binding['instance_basis']['selector']
                for ref in result['evidence_refs']))


def review_observation_refs(store, work, output, session_id, references):
    own = [row for row in routes(store, work.task_id) if row['resolver_work_order_id'] == work.work_order_id]
    originals = []
    for reference, result in _parsed_results(output):
        if reference not in references:
            continue
        matching = [row for row in own if any(_matches(result, row, gap_id) for gap_id in row['gap_ids'])]
        if len(matching) == 1 and _new_observations(store, work, matching[0], result, session_id):
            originals.extend(result['evidence_refs'])
    return tuple(dict.fromkeys(originals))


def _pure_repair(work, output, route, artifacts=()):
    if any(output.get(key) for key in
           ('findings', 'runtime_prerequisite_gaps', 'external_input_requests', 'material_dependencies',
            'host_control_waits')):
        return False
    results = _parsed_results(output)
    if len(results) != len(output.get('evidence_produced', ())):
        return False
    if any(not any(_matches(row, route, gap_id) for gap_id in route['gap_ids']) for _, row in results):
        return False
    if work.expert_id not in ('deployment_engineer', 'env_doctor', 'predeploy_planner'):
        return False
    patterns = [*work.artifact_contract.get('required_paths', ()),
                *work.artifact_contract.get('conditional_paths', ())]
    if any(not any(fnmatchcase(row['relative_path'], pattern) for pattern in patterns) for row in artifacts):
        return False
    permitted = set(work.inputs) | {ref for ref, _ in results}
    permitted.update(ref for _, row in results for ref in row['evidence_refs'])
    cited = {ref for row in output.get('goal_coverage', ()) for ref in row['evidence_ref']}
    cited.update(ref for row in output.get('exit_gate_coverage', ()) for ref in row['evidence_refs'])
    cited.update(ref for row in artifacts for ref in row['evidence_refs'])
    return cited <= permitted


def repair_delivery_problem(store, work, delivery, evidence=None, *, session_id=''):
    # Steered live facts do not amend an already-claimed Delivery. Their exact
    # unresolved duties are handed over after that logical submission settles.
    own = [route for route in routes(store, work.task_id)
           if route['resolver_work_order_id'] == work.work_order_id and not route['live_owner']
           and route_request_current(store, route)]
    if not own or delivery.status.strip().lower() not in (
            'complete', 'completed', 'done', 'pass', 'passed', 'balanced', 'success', 'succeeded', 'ok'):
        return ''
    output = delivery.as_dict()
    results = _parsed_results(output)
    for route in own:
        for gap_id in route['gap_ids']:
            matching = [(ref, row) for ref, row in results if _matches(row, route, gap_id)]
            if len(matching) != 1 or not _cited(output, matching[0][0]):
                return 'The delegated repair needs one cited environment-gap-result for every exact assigned gap.'
            if not _new_observations(store, work, route, matching[0][1], session_id):
                return 'Repair disposition requires new original observations of the current instance after routing.'
    return ''
