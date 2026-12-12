"""One public interpretation of current work, independent of historical tool errors."""


def current_delivery(work, delivery):
    if not delivery or delivery.get('attempt', work.attempts) != work.attempts:
        return None
    if delivery.get('disposition') == 'accepted' and work.status != 'completed':
        return None
    return delivery


def work_phase(work, delivery):
    if work.status in ('paused', 'cancelled', 'failed'):
        return work.status
    if work.waiting_for in ('format_repair', 'format_blocked'):
        return work.waiting_for
    if work.status == 'waiting' and work.waiting_for == 'exit_gate_review':
        return 'reviewing'
    if work.status == 'waiting' and work.waiting_for == 'runtime_prerequisite_gap':
        return 'runtime_prerequisite'
    if work.status == 'waiting' and work.waiting_for == 'host_control':
        return 'host_control'
    if work.status == 'waiting' and work.waiting_for == 'external_input':
        return 'external_input'
    if work.status == 'pending':
        if work.waiting_for in ('startup_retry', 'provider_retry'):
            return work.waiting_for
        if delivery and not (delivery.get('paused') or delivery.get('interrupted') or delivery.get('deferred')):
            return 'rework'
        return 'planned'
    if delivery and delivery.get('disposition') == 'accepted':
        return 'accepted'
    return work.status


def unresolved_delivery(work, delivery):
    delivery = current_delivery(work, delivery)
    if not delivery or delivery.get('paused') or delivery.get('interrupted') or delivery.get('deferred'):
        return []
    if delivery['disposition'] == 'review_required' or work.waiting_for == 'format_repair':
        return []
    reasons = [delivery['reason']] if delivery.get('reason') else []
    if delivery['disposition'] not in ('accepted', 'partial'):
        # Blocked protocol replies retain arbitrary rejected data, not a validated Delivery.
        return reasons
    open_items = (delivery.get('output') or {}).get('open_items', [])
    return list(dict.fromkeys((reasons if delivery['disposition'] == 'partial' else []) + open_items))


def prerequisite_details(store, work):
    from plumb.workflow.prerequisites import current, requests_for_work

    rows = []
    for row in requests_for_work(store, work):
        valid = current(store, row)
        if row['status'] == 'satisfied' and valid:
            continue
        item = {key: row.get(key) for key in ('request_id', 'status', 'producer_work_order_id', 'action_kind',
                'blocker_code', 'resume_condition', 'source_scope', 'consumer_criterion_ids', 'reason')}
        if not valid:
            item.update(status='stale', blocker_code='input_changed',
                        resume_condition='输入或运行环境已变化，需重新取得对应观测。')
        rows.append(item)
    return rows


def helper_facts_available(store, work):
    from plumb.contracts.prerequisite import PHASE
    from plumb.workflow.prerequisites import current

    if work.research_stage != PHASE:
        return False
    requests = [row for _, row, _ in store._repo.list_collection('prerequisite_requests', task_id=work.task_id)
                if row['producer_work_order_id'] == work.work_order_id and not row.get('superseded_by')]
    return bool(requests) and all(row['status'] == 'satisfied' and current(store, row) for row in requests)


def outstanding_work(store, work, delivery, *, stage, failure=None, successor=None, execution=None):
    from plumb.kernel.external_input import pending_requests
    from plumb.kernel.host_waits import pending_host_waits
    from plumb.kernel.host_refusals import current_refusals
    from plumb.kernel.runtime_prerequisites import pending_gap_requests
    from plumb.kernel.research_admission import work_admission
    from plumb.service.work_execution import effective_work_status, work_execution_context
    from plumb.service.work_links import linked_work_status

    delivery = current_delivery(work, delivery)
    phase = work_phase(work, delivery)
    reason = work.wait_reason or (failure or {}).get('reason', '') or (delivery or {}).get('reason', '')
    admission = work_admission(store, work)
    if admission:
        phase = 'paused' if work.status == 'paused' else 'research_input'
        reason = admission['reason']
    if phase == 'reviewing':
        reason = '机械检查已通过，等待独立审核。'
    if helper_facts_available(store, work):
        phase, reason = 'stage_recorded', '前置事实已取得；本专家报告仍按原准出验收。'
        if delivery and delivery['disposition'] not in ('accepted', 'review_required'):
            reason += ' 报告问题：' + delivery.get('reason', '')
    execution = execution or work_execution_context(store, work.task_id)
    linked = linked_work_status(store, work, phase, reason, execution, successor=successor)
    effective = {**linked, **effective_work_status(execution, work, linked['phase'],
                                                  linked['wait_reason'], admission=admission)}
    return {'work_order_id': work.work_order_id, 'expert_id': work.expert_id, 'stage': stage,
            'status': work.status, **effective, 'delivery_reason': (delivery or {}).get('reason', ''),
            'superseded_by': successor, 'admission': admission,
            'upstream_work_order_ids': list(work.depends_on),
            'external_input': pending_requests(store, work.task_id).get(work.work_order_id),
            'runtime_prerequisite': pending_gap_requests(store, work.task_id).get(work.work_order_id),
            'host_control': pending_host_waits(store, work.task_id).get(work.work_order_id),
            'host_refusals': current_refusals(store, work.task_id, work_order_id=work.work_order_id),
            'prerequisites': prerequisite_details(store, work)}
