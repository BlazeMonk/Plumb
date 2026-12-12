"""Bounded new planning turns for typed, cleaned Lead tool-protocol failures."""

import json

from plumb.executor.lead_tools import names as lead_tool_names
from plumb.kernel.dialogue_admission import input_wait_reason
from plumb.kernel.execution import execution_block_reason
from plumb.kernel.replacement_failures import cleanup_problem
from plumb.kernel.runtime_failures import rearm_retry, retry_state
from plumb.workflow.conductor.planning_inputs import retry_inputs
from plumb.workflow.conductor.planning_status import continue_planning, record_problem

MAX_TOOL_PROTOCOL_REPAIRS = 10


def protocol_failure(store, task_id):
    failure = retry_state(store, task_id)
    if not failure or failure.get('resolved'):
        return None
    error = failure.get('tool_error') or {}
    identity = (failure['error_kind'], error.get('code'))
    invalid = identity == ('repeated_invalid_tool_arguments', 'invalid_tool_arguments')
    committed = (identity == ('repeated_tool_protocol_failure', 'impact_already_committed')
                 and error.get('tool') == 'plumb_plan_impact')
    if not (invalid or committed) or error.get('tool') not in lead_tool_names():
        return None
    session = store.load_session(failure['session_id']).record
    if (session.task_id != task_id or session.role != 'lead'
            or session.work_order_id != session.session_id
            or session.repair_of_session_id
            or store.load_work_order(session.work_order_id) is not None
            or failure.get('phase') != 'turn/stream'
            or failure.get('turn_start_attempted') is not True):
        return None
    return failure


def recover_protocol(store, ids, task_id, now):
    """Caller holds the planning transaction; the next normal claim owns execution."""
    failure = protocol_failure(store, task_id)
    if not failure or not _planning_allowed(store, task_id):
        return False
    previous = failure.get('tool_protocol_recovery') or {}
    chain = list(dict.fromkeys([*previous.get('source_session_ids', ()), failure['session_id']]))
    checked = {**failure, 'recovery_sessions': chain}
    if failure.get('cleanup_confirmed') is not True or cleanup_problem(store, checked):
        return False
    if failure['retry_at'] is not None:
        return bool(failure.get('retryable_tool_protocol'))
    recovery = _recovery_ledger(previous, retry_inputs(store, task_id), chain)
    if recovery['attempts'] >= MAX_TOOL_PROTOCOL_REPAIRS:
        return False
    record_problem(store, ids, task_id, failure['session_id'], failure['reason'], now,
                   kind='tool_protocol_failed')
    rearm_retry(store, task_id, None, now, tool_protocol=recovery)
    continue_planning(store, ids, task_id, now,
        reason='Confirmed Lead tool-protocol cleanup; retry with current frozen planning inputs.',
        supersede_corrections=False)
    store.append_event(ids.mint('evt'), {'kind': 'lead_tool_protocol_recovery_requested',
        'task_id': task_id, 'source_session_id': failure['session_id'],
        'error_kind': failure['error_kind'], 'tool_error': failure['tool_error'],
        'next_repair': recovery['attempts'] + 1, 'max_repairs': MAX_TOOL_PROTOCOL_REPAIRS,
        'basis': recovery['basis'], 'recorded_at': now, 'simulation': True})
    return True


def _planning_allowed(store, task_id):
    if execution_block_reason(store, task_id) or input_wait_reason(store, task_id):
        return False
    controls = {'approved', 'rejected', 'stopped', 'paused', 'cancelled', 'pending_approval'}
    control = next((row for row in reversed(store.list_decisions(task_id, author='operator'))
                    if row.get('disposition') in controls), None)
    if control and control['disposition'] != 'approved':
        return False
    return not any(row.record.role == 'lead'
                   and row.record.work_order_id == row.record.session_id
                   and row.record.task_id == task_id for row in store.list_inflight_sessions())


def _recovery_ledger(previous, current, chain):
    seen = frozenset(tuple(row) for row in previous.get('seen_inputs', ()))
    advanced = bool(current - seen)
    attempts = 0 if advanced else previous.get('attempts', 0)
    # Keep all seen inputs: removing and later restoring an old result is not progress.
    return {'attempts': attempts, 'max_repairs': MAX_TOOL_PROTOCOL_REPAIRS, 'pending': True,
        'basis': ([list(row) for row in sorted(current, key=repr)]
                  if advanced or not previous else previous['basis']),
        'seen_inputs': [list(row) for row in sorted(seen | current, key=repr)],
        'source_session_ids': chain}


def claim_ledger(store, task_id):
    failure = protocol_failure(store, task_id)
    recovery = (failure or {}).get('tool_protocol_recovery') or {}
    if not recovery.get('pending'):
        return None
    # A result may arrive while capacity is occupied. The actual claim belongs to its
    # current input basis, so that failed claim cannot subsequently become a free retry.
    return _recovery_ledger(recovery, retry_inputs(store, task_id), recovery['source_session_ids'])


def recovery_context(store, session):
    failure = protocol_failure(store, session.task_id)
    if not failure or failure.get('active_session_id') != session.session_id:
        return None
    recovery = failure.get('tool_protocol_recovery') or {}
    sources = {*recovery.get('source_session_ids', ()), failure['session_id']}
    impacts = [{'decision_id': row['id'], 'session_id': row['session_id'],
                'planning_turn_id': row['planning_turn_id']}
               for row in store.list_decisions(session.task_id)
               if row.get('kind') == 'research_plan_impact' and row['session_id'] in sources]
    return {'source_session_id': failure['session_id'], 'tool_error': failure['tool_error'],
            'prior_committed_impacts': impacts, 'automatic_repair': recovery.get('attempts'),
            'max_automatic_repairs': MAX_TOOL_PROTOCOL_REPAIRS}


def recovery_brief(store, session):
    context = recovery_context(store, session)
    if context is None:
        return ''
    return ('\nHost Lead tool-protocol recovery: ' + json.dumps(context, ensure_ascii=False)
        + '\nThis is a new planning Session and thread, not a replay or a format-only repair. '
          'Use the current frozen planning turn and complete its full plan. Correct the named '
          'argument fields; remove extra keys rather than emptying their values. Earlier impact '
          'decisions and wait-classification requests remain recorded: do not replay their calls '
          'or treat old impact as permission for new inputs. A committed impact ends that tool '
          'decision, not planning; continue with the full plan. Preserve original work acceptance '
          'and all submitted evidence.\n')
