"""Project each owned Session without promoting allocation into observed execution."""

import json


def sequence(identifier):
    suffix = identifier.rsplit('-', 1)[-1]
    return (0, int(suffix), identifier) if suffix.isdigit() else (1, 0, identifier)


def call_view(session, work, agent, facts, evidence):
    identifier = session['session_id']
    registered = _receipt(evidence, session, 'registered')
    result = _receipt(evidence, session, 'result')
    deliveries = facts['deliveries'].get(identifier, [])
    failure = facts['failures'].get(identifier)
    account = facts['accounting'].get(identifier)
    elapsed, elapsed_source = _elapsed(account, result)
    usage, usage_source = _usage(account, facts['usage'].get(identifier), result)
    attempt, attempt_source = _attempt(registered, deliveries, failure, facts['attempt_events'].get(identifier))
    refs = _receipt_refs(evidence, session)
    return {
        'session_id': identifier, 'work_order_id': session['work_order_id'],
        'agent_id': session.get('agent_id'), 'expert_id': _expert(session, work, agent),
        'role': session['role'], 'status': session['status'],
        'invocation_kind': 'model' if session['role'] in ('lead', 'expert') else 'mechanical',
        'attempt': attempt, 'attempt_source': attempt_source,
        'registered_at': registered.get('started_at') if registered else None,
        'elapsed_s': elapsed, 'elapsed_source': elapsed_source,
        'execution_state': _execution_state(session, deliveries, failure, account, result, refs),
        'usage': usage, 'usage_source': usage_source,
        'deliveries': [_delivery(row) for row in deliveries], 'failure': _failure(failure),
        'repair_of_session_id': session.get('repair_of_session_id') or None,
        'logical_delivery_id': session.get('logical_delivery_id') or None,
        'delivery_round': session.get('delivery_round'), 'format_revision': session.get('format_revision'),
        'thread_id': session.get('thread_id'), 'turn_id': session.get('turn_id'),
        'receipt_refs': refs,
    }


def _receipt(evidence, session, phase):
    identifier = f"{session['session_id']}-process-{phase}"
    if evidence is None or not evidence.exists(session['task_id'], identifier):
        return None
    return json.loads(evidence.read_bytes(session['task_id'], identifier))


def _receipt_refs(evidence, session):
    if evidence is None:
        return []
    identifiers = [f"{session['session_id']}-process-{phase}"
                   for phase in ('registered', 'spawned', 'input_submitted', 'result')]
    identifiers.extend((f"{session['session_id']}-events", f"{session['session_id']}-final"))
    return [identifier for identifier in identifiers if evidence.exists(session['task_id'], identifier)]


def _elapsed(account, result):
    for body, source in ((account, 'session_accounting'), (result, 'runtime_result')):
        if body is not None:
            # Settlement may deliberately keep a transport observation unknown.
            return body.get('elapsed_s'), source
    return None, None


def _usage(account, metered, result):
    for body, source in ((account, 'session_accounting'), (metered, 'usage_records'),
                         (result, 'runtime_result')):
        if body is not None:
            return body.get('usage'), source
    return None, None


def _attempt(registered, deliveries, failure, event):
    sources = [(registered, 'runtime_registered'), *[(row, 'delivery') for row in deliveries]]
    sources.extend(((failure, 'runtime_failure'), (event, 'session_event')))
    for body, source in sources:
        if body is not None and body.get('attempt') is not None:
            return body['attempt'], source
    # WorkOrder.attempts is the current counter, not the identity of an older Session.
    return None, None


def _expert(session, work, agent):
    if agent is not None:
        return agent['expert_id']
    if work is not None:
        return work.expert_id
    return 'conductor' if session['role'] == 'lead' else None


def _execution_state(session, deliveries, failure, account, result, refs):
    if session.get('turn_id') or f"{session['session_id']}-process-input_submitted" in refs:
        return 'observed'
    if any(row.get('output') is not None and not row.get('deferred') for row in deliveries):
        return 'observed'
    if ((account is not None and account.get('round_debited') is False)
            or (result is not None and result.get('stop_reason') == 'dependency_wait')
            or (failure is not None and failure.get('turn_start_attempted') is False)):
        return 'not_started'
    # Mechanical stages publish a result after executing, without a model turn or Delivery.
    if session['role'] not in ('lead', 'expert') and result is not None:
        return 'observed'
    return 'unknown'


def _delivery(row):
    fields = ('delivery_id', 'attempt', 'disposition', 'reason', 'stop_reason', 'deferred',
              'paused', 'interrupted', 'format_invalid', 'protocol_rejected', 'raw_event_archive')
    return {key: row[key] for key in fields if key in row}


def _failure(row):
    if row is None:
        return None
    fields = ('error_kind', 'reason', 'phase', 'attempt', 'created_at', 'cleanup_confirmed',
              'turn_start_attempted', 'retryable_startup', 'retryable_rate_limit', 'retry_at')
    return {key: row[key] for key in fields if key in row}
