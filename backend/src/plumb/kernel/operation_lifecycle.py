"""Explain recorded operation ownership without granting or probing execution."""

from plumb.kernel.clock import SystemClock
from plumb.kernel.pause import pause_details
from plumb.kernel.runtime_failures import execution_failures


def operation_lifecycles(store, operations, *, now=None, failures=None):
    now = SystemClock().now() if now is None else now
    known_failures = dict(failures or {})
    owners, sessions = {}, {}
    for row in operations:
        task_id = row['task_id']
        if task_id not in owners:
            task = store.load_task(task_id)
            task = task.record if task else None
            if task_id not in known_failures:
                known_failures[task_id] = execution_failures(store, task_id, now=now) if task else []
            owners[task_id] = (task, stopping_cause(store, task), known_failures[task_id])
        session_id = row.get('session_id')
        if session_id and session_id not in sessions:
            stored = store.load_session(session_id)
            sessions[session_id] = stored.record if stored else None
    return [{'operation': row, **_classify(row, owners[row['task_id']],
                                          sessions.get(row.get('session_id')), now)}
            for row in operations]


def stopping_cause(store, task):
    if task is None:
        return None
    if task.status in ('pausing', 'paused'):
        return {'cause': 'pause', 'reason': pause_details(store, task)['reason']}
    stopped = any(row.get('by') == 'operator' and row.get('disposition') == 'stopped'
                  for row in store.list_decisions(task.task_id))
    if stopped:
        return {'cause': 'operator_stop', 'reason': '已记录用户停止请求；执行清理仍待确认。'}
    return None


def _classify(operation, owner, session, now):
    task, stopping, failures = owner
    if operation.get('cleanup_confirmed') is True:
        return {'state': 'settled', 'cause': '', 'reason': ''}
    if stopping:
        return {'state': 'stopping', **stopping}
    failed = any(row['session_id'] == operation.get('session_id')
                 and row['retry_state'] not in ('resolved', 'superseded') for row in failures)
    if failed or operation['status'] == 'failed':
        return {'state': 'failed_cleanup', 'cause': 'execution_failure',
                'reason': '执行故障后的清理尚未确认；没有用户停止请求记录。'}
    if task and task.status in ('cancelling', 'cancelled'):
        return {'state': 'stopping', 'cause': 'unconfirmed',
                'reason': '执行正在停止，清理尚未确认；记录未说明停止来源。'}
    if _active_owner(operation, task, session, now):
        return {'state': 'active', 'cause': 'node_occupied',
                'reason': '节点操作正在执行，等待原操作返回。'}
    return {'state': 'ownership_unknown', 'cause': 'ownership_unknown',
            'reason': '执行归属或清理结果尚待核对；现有记录不能确定故障原因。'}


def _active_owner(operation, task, session, now):
    # A valid lease explains recorded ownership, not remote process liveness. Operator
    # calls have no Session lease here and therefore remain unknown until a receipt arrives.
    return bool(operation['status'] == 'running' and task and task.status == 'running'
                and session and session.task_id == operation['task_id']
                and session.work_order_id == operation.get('work_order_id')
                and session.status == 'running' and session.lease_owner
                and session.lease_expires_at is not None and now <= session.lease_expires_at)
