"""Carry only inputs assessed while their exact source wait was being classified."""

from plumb.persistence.leader_inputs import list_leader_inputs
from plumb.kernel.host_refusals import authority_basis, contract_basis


def start_input_window(store, task_id, existing_input_ids):
    excluded = set(existing_input_ids)
    excluded.update(row['input_id'] for row in list_leader_inputs(store, task_id)
                    if row['status'] != 'queued')
    return {'excluded_input_ids': sorted(excluded),
            'prior_plan_ids': [row['id'] for row in store.list_events(task_id, kinds=('plan',))]}


def close_input_window(store, task_id, binding, classification_id):
    window = binding['input_window']
    return {**window, 'classification_event_id': classification_id,
        'source_delivery_id': binding['source_delivery_id'],
        'contract': binding['contract'], 'authority': binding['authority'],
        'eligible_input_ids': [row['input_id'] for row in list_leader_inputs(store, task_id)
                              if row['input_id'] not in window['excluded_input_ids']]}


def classification_recheck_basis(store, task_id, request):
    window = request.get('classification_input_window')
    if not window:
        return []
    work = store.load_work_order(request['work_order_id']).record
    if (work.attempts != request['attempt'] or contract_basis(work) != window['contract']
            or authority_basis(store, task_id) != window['authority']):
        return []
    inputs = {row['input_id']: row for row in list_leader_inputs(store, task_id)
              if row['input_id'] in window['eligible_input_ids'] and row['status'] == 'assessed'}
    turns = {row['session_id']: row for row in store.list_events(task_id, kinds=('research_lead_turn',))}
    basis = {}
    for plan in store.list_events(task_id, kinds=('plan',)):
        if (plan['id'] in window['prior_plan_ids'] or plan.get('review_only')
                or plan.get('work_results', {}).get(request['work_order_id'], {}).get('delivery_id')
                   != window['source_delivery_id']):
            continue
        session = store.load_session(plan['lead_session_id']).record
        turn = turns.get(session.repair_of_session_id or session.session_id)
        if not turn or not any(row[0] == 'result' and row[1] == work.work_order_id
                               and row[-1] == window['source_delivery_id'] for row in turn['inputs']):
            continue
        for assessment in plan.get('input_assessments', ()):
            identifier = assessment['input_id']
            item = inputs.get(identifier)
            if (item is None or assessment['disposition'] not in ('accepted', 'partial')
                    or identifier not in plan['leader_input_ids']
                    or ['lead', identifier] not in turn['inputs']
                    or item['assessment'] != {key: assessment[key] for key in
                                              ('disposition', 'reason', 'next_step')}):
                continue
            basis[identifier] = {'input_id': identifier, 'text': item['text'],
                'classification_event_id': window['classification_event_id'],
                'source_delivery_id': window['source_delivery_id'], 'plan_id': plan['id'],
                'lead_session_id': plan['lead_session_id'], 'planning_turn_id': turn['id'],
                'assessment': assessment}
    return list(basis.values())
