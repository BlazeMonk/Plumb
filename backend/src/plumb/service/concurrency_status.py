"""Read-only projections of execution capacity and work waiting for it."""

from collections import Counter
from plumb.service.work_status import current_delivery, work_phase
from plumb.kernel.dialogue_admission import active_dialogues, input_wait_reason, reserved_capacity_reason
from plumb.kernel.provider_cooldown import capacity_limit
from plumb.kernel.research_admission import work_admission
from plumb.service.work_execution import effective_work_status, work_execution_context


def concurrency_status(store, task_id, policy, *, execution=None):
    execution = execution or work_execution_context(store, task_id)
    inflight = [row.record for row in store.list_inflight_sessions()]
    active = [row for row in inflight if row.task_id == task_id]
    dialogues = active_dialogues(store)
    owned_dialogues = [row for row in dialogues if row['task_id'] == task_id]
    works = {row.record.work_order_id: row.record for row in store.list_work_orders(task_id)}
    latest = store.latest_deliveries_for_task(task_id)
    provider_active = sum(row.provider_id in (policy.provider_id, 'default', 'unknown') for row in inflight)
    provider_active += sum(row['provider_id'] in (policy.provider_id, 'default', 'unknown') for row in dialogues)
    input_wait = input_wait_reason(store, task_id)
    capacity = (_capacity_reason(policy, len(inflight) + len(dialogues), len(active) + len(owned_dialogues), provider_active)
                or reserved_capacity_reason(store, task_id, policy, inflight, dialogues, capacity_limit(store, policy)))
    waiting = [_waiting(work, latest.get(work.work_order_id), capacity,
                        work_admission(store, work), execution, input_wait=input_wait)
               for work in works.values() if work.status in ('pending', 'waiting', 'paused')]
    try:
        wait_rows = store._repo.list_collection('session_resource_waits', task_id=task_id, status='waiting')
    except TypeError:
        wait_rows = store._repo.list_collection('session_resource_waits')
    waits = {row['session_id']: row for _, row, _ in wait_rows
             if row['task_id'] == task_id and row['status'] == 'waiting'}
    waiting.extend({'work_order_id': row.work_order_id, 'expert_id': works[row.work_order_id].expert_id,
                    'kind': 'resource', 'reason': '等待共享实验资源：' + waits[row.session_id]['tool']}
                   for row in active if row.session_id in waits and row.work_order_id in works)
    return {
        **policy.as_dict(), 'active_total': len(inflight) + len(dialogues),
        'active_task': len(active) + len(owned_dialogues), 'active_dialogues': owned_dialogues,
        'active_provider': provider_active, 'roles': dict(Counter(row.role for row in active)),
        'active_sessions': [_session(row, works) for row in active], 'waiting': waiting,
        'reviewing_count': sum(row['kind'] == 'exit_gate_review' for row in waiting),
        'rework_count': sum(_is_rework(work, latest.get(work.work_order_id)) for work in works.values()),
        'format_repair_count': sum(work.waiting_for == 'format_repair' for work in works.values()),
    }


def _session(session, works):
    work = works.get(session.work_order_id)
    return {'session_id': session.session_id, 'agent_id': session.agent_id,
            'work_order_id': session.work_order_id, 'role': session.role,
            'expert_id': work.expert_id if work else 'conductor'}


def _waiting(work, delivery, capacity, admission, execution, *, input_wait=''):
    kind, reason = work.waiting_for, work.wait_reason
    if work.status == 'paused' and admission:
        kind, reason = 'paused', admission['reason']
    if work.status == 'pending' and work.waiting_for not in ('startup_retry', 'provider_retry', 'format_repair'):
        rework = _is_rework(work, delivery)
        kind = 'rework' if rework else 'queued'
        reason = delivery['reason'] if rework else '等待调度。'
        if input_wait:
            kind, reason = 'capacity', input_wait
        elif admission:
            kind, reason = 'research_input', admission['reason']
        elif capacity:
            kind, reason = 'capacity', capacity
    effective = effective_work_status(execution, work, kind or 'dependency', reason, admission=admission)
    return {'work_order_id': work.work_order_id, 'expert_id': work.expert_id,
            'kind': effective['phase'], 'reason': effective['wait_reason'], 'admission': admission,
            **({'task_blocker': effective['task_blocker']} if 'task_blocker' in effective else {})}


def _is_rework(work, delivery):
    return work_phase(work, current_delivery(work, delivery)) == 'rework'


def _capacity_reason(policy, total, task, provider):
    if total >= policy.max_inflight:
        return '等待工作区并发容量。'
    if task >= policy.max_inflight_per_task:
        return '等待本任务并发容量。'
    if policy.provider_max_inflight is not None and provider >= policy.provider_max_inflight:
        return '等待模型服务商并发容量。'
    return ''
