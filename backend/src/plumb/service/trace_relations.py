"""Keep causal links only where a durable record names both ends."""


def trace_relations(works, sessions, events):
    relations, planners, reused = [], {}, {}
    for event in events:
        if event.get('kind') != 'plan':
            continue
        lead, reference = event['lead_session_id'], event.get('id')
        for work_id in event.get('materialized_work_order_ids', []):
            planners[work_id] = lead
            relations.append(_link('planned', 'session', lead, 'work_order', work_id, reference))
        for work_id in event.get('reused_work_order_ids', []):
            reused.setdefault(work_id, []).append(lead)
            relations.append(_link('reused', 'session', lead, 'work_order', work_id, reference))
        for result in event.get('work_results', {}).values():
            if delivery_id := result.get('delivery_id'):
                relations.append(_link('observed_result', 'delivery', delivery_id, 'session', lead, reference))
    for work in works.values():
        relations.extend(_work_links(work))
    for session in sessions:
        identifier = session['session_id']
        if session['work_order_id'] in works:
            relations.append(_link('attempt_of', 'work_order', session['work_order_id'],
                                   'session', identifier, identifier))
        if repair := session.get('repair_of_session_id'):
            relations.append(_link('repair_of', 'session', repair, 'session', identifier, identifier))
    return relations, planners, reused


def work_view(work, planners, reused):
    return {
        'work_order_id': work.work_order_id, 'expert_id': work.expert_id, 'goal': work.goal,
        'status': work.status, 'attempts': work.attempts, 'research_stage': work.research_stage,
        'depends_on': list(work.depends_on), 'exit_review_for': work.exit_review_for or None,
        'exit_review_delivery': work.exit_review_delivery or None,
        'parent_delivery': work.parent_delivery, 'replacement_of': work.replacement_of or None,
        'replacement_reason': work.replacement_reason,
        'planned_by_session_id': planners.get(work.work_order_id),
        'planning_link_state': 'recorded' if work.work_order_id in planners else 'unknown',
        'reused_by_session_ids': reused.get(work.work_order_id, []),
    }


def _work_links(work):
    identifier = work.work_order_id
    links = [_link('depends_on', 'work_order', source, 'work_order', identifier, identifier)
             for source in work.depends_on]
    for kind, source_type, source in (
            ('review_of', 'work_order', work.exit_review_for),
            ('review_delivery', 'delivery', work.exit_review_delivery),
            ('replacement_of', 'work_order', work.replacement_of),
            ('parent_delivery', 'delivery', work.parent_delivery)):
        if source:
            links.append(_link(kind, source_type, source, 'work_order', identifier, identifier))
    return links


def _link(kind, source_type, source_id, target_type, target_id, reference):
    return {'kind': kind, 'source_type': source_type, 'source_id': source_id,
            'target_type': target_type, 'target_id': target_id, 'source_ref': reference}
