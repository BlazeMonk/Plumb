"""Retire settled, terminal-peer, and idle-paused holds without resuming paused owners."""

from plumb.kernel.environment_responsibility import node_identity
from plumb.kernel.host_refusals import COLLECTION
from plumb.persistence.environment_state import invalidate
from plumb.service.environment_changes import (
    CHANGING_TOOLS, HELD, PARALLEL_SAFE_CLASSIFICATIONS, RELEASED, _TERMINAL_TASK_STATUSES,
    active_holds, release_finished_holds, _call_cleanup_confirmed,
    _operation_level_cleanup_confirmed, _owner_cleanup_confirmed, _same_resource,
)


def reconcile_holds(store, ids, task_id):
    """Settle owned final holds, terminal-peer holds, idle-paused holds, and settled call holds."""
    release_finished_holds(store, ids, task_id)
    reconcile_peer_finished_holds(store, ids, task_id)
    reconcile_paused_holds(store, ids, task_id)
    reconcile_completed_call_holds(store, ids, task_id)


def _target_node(store, task_id):
    node = node_identity(store, task_id)
    if node is not None:
        return node
    grant = store._repo.load('lab_authorizations', task_id)
    if grant and grant[0].get('node'):
        raw = grant[0]['node']
        if all(key in raw for key in ('node_id', 'host', 'port')):
            return {key: raw[key] for key in ('node_id', 'host', 'port')}
    return None


def _operator_stopped(store, task_id):
    return any(row.get('by') == 'operator' and row.get('disposition') == 'stopped'
               for row in store.list_decisions(task_id))


def reconcile_peer_finished_holds(store, ids, task_id):
    """Release holds left behind by terminal or operator-stopped peer tasks once clean."""
    node = _target_node(store, task_id)
    if node is None:
        return
    inflight_tasks = {row.record.task_id for row in store.list_inflight_sessions()}
    for hold in active_holds(store):
        owner_task_id = hold['task_id']
        if owner_task_id == task_id or not _same_resource(node, hold['node']):
            continue
        loaded_task = store.load_task(owner_task_id)
        if loaded_task is None:
            continue
        settled = (loaded_task.record.status in _TERMINAL_TASK_STATUSES
                   or _operator_stopped(store, owner_task_id))
        if not settled or owner_task_id in inflight_tasks:
            continue
        if (not _affected_consumers_clear(store, hold)
                or not _owner_cleanup_confirmed(store, hold)
                or not _known_resources_clear(store, hold)):
            continue
        store.append_event(ids.mint('evt'), {
            **hold,
            'kind': RELEASED,
            'reason_code': 'peer_task_settled',
            'reason': 'peer_task_settled: Peer owner task is terminal or stopped and all owned '
                      'and affected-consumer actions have confirmed cleanup.',
            'trigger_task_id': task_id,
        })


def reconcile_paused_holds(store, ids, task_id):
    """Use the caller's write transaction for the entire proof and release append."""
    node = _target_node(store, task_id)
    for hold in active_holds(store):
        if hold['task_id'] != task_id:
            if node is None or not _same_resource(node, hold['node']):
                continue
        if not _paused_and_clear(store, hold):
            continue
        refusal = _unsubmitted_refusal(store, hold)
        if refusal is not None and _owner_calls_uninvoked(store, hold):
            store.append_event(ids.mint('evt'), {
                **hold, 'kind': RELEASED,
                'reason_code': 'paused_unsubmitted_change_settled',
                'reason': 'Paused owner never admitted this change; the exact preexecution refusal '
                          'and all known cleanup records permit releasing only its unused hold.',
                'trigger_task_id': task_id, 'source_refusal_id': refusal['refusal_id'],
            })
            continue
        invalidate(store, ids, hold['task_id'],
                   '任务暂停且清理已确认，释放共享实验节点 hold；继续前需重新核验环境。')
        store.append_event(ids.mint('evt'), {
            **hold, 'kind': RELEASED,
            'reason_code': 'paused_owner_cleanup_settled',
            'reason': 'paused_owner_cleanup_settled: Paused owner has no inflight sessions and '
                      'all owned and affected-consumer actions have confirmed cleanup.',
            'trigger_task_id': task_id,
        })


def reconcile_completed_call_holds(store, ids, task_id):
    """Release operation-level holds whose call finished cleanly or never started remotely."""
    node = _target_node(store, task_id)
    for hold in active_holds(store):
        owner_task_id = hold['task_id']
        if owner_task_id != task_id:
            if node is None or not _same_resource(node, hold['node']):
                continue
        loaded_task = store.load_task(owner_task_id)
        if loaded_task is None or loaded_task.record.status in ('paused', 'pausing'):
            continue
        if not _affected_consumers_clear(store, hold):
            continue
        if not _operation_level_cleanup_confirmed(store, hold):
            continue
        calls = [row for _, row, _ in store._repo.list_collection(
                     'host_tool_calls', task_id=owner_task_id, work_order_id=hold['work_order_id'])
                 if row.get('work_order_id') == hold['work_order_id']]
        admitted = [row for row in store.list_events(owner_task_id, kinds=('environment_change_admitted',))
                    if row.get('kind') == 'environment_change_admitted'
                    and row['hold_id'] == hold['hold_id']]
        hold_call = next((row for row in calls if hold.get('call_id') and row.get('call_id') == hold['call_id']),
                         None)
        if admitted or (hold_call is not None and hold_call.get('status') == 'finished'
                        and _call_cleanup_confirmed(store, hold_call)):
            unstarted = (not admitted and hold_call is not None and _call_never_started(hold_call))
            code = 'unsubmitted_call_settled' if unstarted else 'operation_call_settled'
            reason = (
                'unsubmitted_call_settled: Held call never started remotely and no inflight '
                'mutating operations remain.'
                if unstarted else
                'operation_call_settled: Held call finished with confirmed cleanup and no '
                'inflight mutating operations remain.'
            )
            store.append_event(ids.mint('evt'), {
                **hold,
                'kind': RELEASED,
                'reason_code': code,
                'reason': reason,
                'trigger_task_id': task_id,
            })
            continue
        refusal = _unsubmitted_refusal(store, hold)
        if refusal is not None:
            store.append_event(ids.mint('evt'), {
                **hold,
                'kind': RELEASED,
                'reason_code': 'unsubmitted_call_settled',
                'reason': 'unsubmitted_call_settled: Preexecution refusal proved remote_call_started=False '
                          'and no inflight mutating operations remain.',
                'trigger_task_id': task_id,
                'source_refusal_id': refusal['refusal_id'],
            })


def _call_never_started(call):
    result = call.get('result') or {}
    return (call.get('remote_call_started') is False
            or result.get('remote_call_started') is False
            or ('invoked_at' in call and call['invoked_at'] is None))


def _unsubmitted_refusal(store, hold):
    identity = ('task_id', 'work_order_id', 'session_id', 'call_id', 'tool', 'arguments')
    if any(key not in hold for key in identity):
        return None  # A legacy hold without exact call provenance is not proof of nonexecution.
    stored = store._repo.load(COLLECTION, hold['session_id'] + '/' + hold['call_id'])
    if stored is None:
        return None
    refusal = stored[0]
    if (any(refusal[key] != hold[key] for key in identity)
            or refusal['code'] != 'consumer_cleanup_pending'
            or refusal['condition_refs'].get('hold_id') != hold['hold_id']
            or refusal.get('remote_call_started') is not False):
        return None
    # A hold may cover later calls. Its first refusal does not undo a subsequent admission.
    if any(row.get('kind') == 'environment_change_admitted'
           and row['hold_id'] == hold['hold_id']
           for row in store.list_events(hold['task_id'], kinds=('environment_change_admitted',))):
        return None
    return refusal


def _affected_consumers_clear(store, hold):
    for consumer in hold.get('affected_consumers', ()):
        loaded = store.load_session(consumer['session_id'])
        if loaded is not None and loaded.record.status == 'running':
            return False
    return True


def _paused_and_clear(store, hold):
    loaded_task = store.load_task(hold['task_id'])
    if loaded_task is None or loaded_task.record.status != 'paused':
        return False
    if any(row.record.task_id == hold['task_id'] for row in store.list_inflight_sessions()):
        return False
    if not _affected_consumers_clear(store, hold) or not _owner_cleanup_confirmed(store, hold):
        return False
    return _known_resources_clear(store, hold)


def _owner_calls_uninvoked(store, hold):
    previous = _settled_prior_calls(store, hold)
    calls = store._repo.list_collection('host_tool_calls', task_id=hold['task_id'],
                                        work_order_id=hold['work_order_id'])
    for _, row, _ in calls:
        if row['name'] not in CHANGING_TOOLS:
            continue
        if row.get('operation_effect', {}).get('classification') in PARALLEL_SAFE_CLASSIFICATIONS:
            continue
        if _previous_call(row, previous):
            continue
        if ('invoked_at' not in row or row['invoked_at'] is not None
                or row.get('remote_call_started') is True
                or row['result'].get('remote_call_started') is True
                or row.get('raw_result', {}).get('remote_call_started') is True
                or row['result'].get('cleanup_confirmed') is not True):
            return False
    return True


def _settled_prior_calls(store, hold):
    active, settled = {}, []
    for event in store.list_events(hold['task_id'], kinds=(HELD, 'environment_change_admitted', RELEASED)):
        identifier = event['hold_id']
        if event['kind'] == HELD:
            if identifier == hold['hold_id']:
                break
            active[identifier] = []
        elif event['kind'] == 'environment_change_admitted' and identifier in active:
            active[identifier].append(event)
        elif event['kind'] == RELEASED:
            settled.extend(active.pop(identifier, []))
    return settled


def _previous_call(row, previous):
    if row['result'].get('cleanup_confirmed') is not True:
        return False
    identity = {key: row[key] for key in ('task_id', 'work_order_id', 'session_id', 'call_id', 'arguments')}
    identity['tool'] = row['name']
    return any(all(event.get(key) == value for key, value in identity.items()) for event in previous)


def _scoped_task_ids(store, hold):
    task_ids = set()
    if hold.get('task_id'):
        task_ids.add(hold['task_id'])
    for item in hold.get('affected_consumers', ()):
        tid = item.get('task_id')
        if not tid and item.get('session_id'):
            loaded = store.load_session(item['session_id'])
            if loaded is not None:
                tid = loaded.record.task_id
        if tid:
            task_ids.add(tid)
    return sorted(task_ids)


def _known_resources_clear(store, hold):
    task_ids = _scoped_task_ids(store, hold)
    for tid in task_ids:
        for _, row, _ in store._repo.list_collection('lab_operations', task_id=tid, cleanup_confirmed=False):
            if _in_scope(store, hold, row):
                return False
        for _, row, _ in store._repo.list_collection('lab_operations', task_id=tid, status='running'):
            if _in_scope(store, hold, row):
                return False
        for _, row, _ in store._repo.list_collection('application_resources', task_id=tid):
            if (_in_scope(store, hold, row)
                    and (row.get('status') == 'running' or row.get('cleanup_confirmed') is not True)):
                return False
    for tid in task_ids:
        calls = store._repo.list_collection('host_tool_calls', task_id=tid)
        if any(_in_scope(store, hold, row) and not _call_cleanup_clear(store, row)
               for _, row, _ in calls):
            return False
    running = {row.record.session_id for row in store.list_inflight_sessions()}
    for tid in task_ids:
        waits = store._repo.list_collection('session_resource_waits', task_id=tid)
        if any(((row.get('status') == 'acquired' and row.get('session_id') in running)
                or (row.get('status') == 'waiting' and row.get('session_id') in running))
               and _in_scope(store, hold, row)
               for _, row, _ in waits):
            return False
    return True


def _call_cleanup_clear(store, row):
    if row['status'] != 'finished':
        return False
    if _call_cleanup_confirmed(store, row):
        return True
    receipts = [row.get('result') or {}, row.get('raw_result') or {}]
    if any('cleanup_confirmed' in receipt and receipt['cleanup_confirmed'] is not True
           for receipt in receipts):
        return False
    if row['name'].startswith(('plumb_lab_', 'plumb_prerequisite_')):
        return (row.get('result') or {}).get('cleanup_confirmed') is True
    return True  # Finished local reads have no external process to acknowledge.


def _in_scope(store, hold, row):
    """Return True iff ``row`` belongs to ``hold``'s owner task or frozen affected consumers.

    Unrelated peer tasks (such as a newer task running read-only material/read/inspect
    operations on the shared node) are not part of ``hold``'s settlement obligation and
    must never self-deadlock release of ``hold``.
    """
    _ = store
    if row.get('task_id') == hold['task_id']:
        return True
    for item in hold.get('affected_consumers', ()):
        if row.get('session_id') and row.get('session_id') == item.get('session_id'):
            return True
        if (not row.get('session_id')
                and (row.get('task_id'), row.get('work_order_id'))
                    == (item.get('task_id'), item.get('work_order_id'))):
            return True
    return False
