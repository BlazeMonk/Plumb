"""Project current successor and review ownership without changing historical results."""

from plumb.service.work_execution import effective_work_status


def linked_work_status(store, work, phase, reason, execution, *, successor=None):
    if successor:
        target = _latest_successor(store, successor)
        state = _current_state(store, target, execution)
        current = target.work_order_id
        message = (f'已由显式替代工单 {successor} 替代；当前后继 {current}：{_label(state["phase"])}。'
                   + state['wait_reason'] + ' 本单原结论保留为历史。')
        return {'phase': 'replaced', 'wait_reason': message,
                'successor_work_order_id': current, 'successor_phase': state['phase'],
                'successor_wait_reason': state['wait_reason'], 'delivery_historical': True}
    if work.waiting_for not in ('exit_gate_review', 'exit_review_format_blocked'):
        return {'phase': phase, 'wait_reason': reason}
    reviews = [row.record for row in store.list_work_orders(work.task_id)
               if row.record.exit_review_for == work.work_order_id
               and row.record.exit_review_attempt == work.attempts]
    if not reviews:
        return {'phase': phase, 'wait_reason': reason}
    replaced = {review.replacement_of for review in reviews if review.replacement_of}
    reviews = [review for review in reviews if review.work_order_id not in replaced]
    review = reviews[-1]
    state = _current_state(store, review, execution)
    active = state['phase'] in ('planned', 'running', 'format_repair', 'format_repair_running')
    message = (f'原交付机械检查已通过；独立审核 {review.work_order_id} 当前：{_label(state["phase"])}。'
               + state['wait_reason'] + ' 作者原交付尚未获得独立验收结论。')
    if work.wait_reason.startswith('独立审核协议恢复未排队：'):
        message += ' ' + work.wait_reason
    return {'phase': 'reviewing' if active else 'blocked', 'wait_reason': message,
            'review_work_order_id': review.work_order_id, 'review_phase': state['phase'],
            'review_wait_reason': state['wait_reason'], 'delivery_historical': True}


def _latest_successor(store, identifier):
    work = store.load_work_order(identifier).record
    successors = {row.record.replacement_of: row.record for row in store.list_work_orders(work.task_id)
                  if row.record.replacement_of}
    while work.work_order_id in successors:
        work = successors[work.work_order_id]
    return work


def _current_state(store, work, execution):
    from plumb.service.work_status import current_delivery, work_phase

    deliveries = store.list_deliveries_for_work_order(work.work_order_id)
    delivery = current_delivery(work, deliveries[-1] if deliveries else None)
    phase = work_phase(work, delivery)
    reason = work.wait_reason or (delivery or {}).get('reason', '')
    return effective_work_status(execution, work, phase, reason)


def _label(phase):
    return {'planned': '等待领取', 'running': '执行中', 'reviewing': '审核中',
            'format_repair': '等待格式纠正', 'format_repair_running': '格式纠正中',
            'format_blocked': '回复协议阻塞', 'blocked': '阻塞', 'paused': '暂停',
            'pausing': '暂停清理中', 'cancelled': '已停止', 'cancelling': '停止清理中',
            'cleanup_pending': '等待清理确认', 'completed': '结果待结算',
            'accepted': '审核完成', 'partial': '未通过', 'failed': '失败'}.get(phase, phase)
