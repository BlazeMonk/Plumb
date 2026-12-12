"""Runtime supervision requests and the stage reports they elicit.

Supervision is host control traffic, so it lives beside session receipts rather than in
conversation messages.  A request can be delivered through the executor's existing steer
channel while the expert is still running; the report is merely context for the Lead and
never counts as a Delivery or evidence of acceptance.
"""

import json
import re

REQUESTS = 'supervision_requests'
REPORTS = 'supervision_reports'
REPORT_PROTOCOL = 'plumb-phase-report/v1'
_REPORT_MARKER = re.compile(r'\[plumb-phase-report:([^\]\r\n]+)\]')


def _rows(store, collection, task_id, session_id=None, *, status=None):
    rows = (store._repo.list_collection(collection, task_id=task_id, status=status)
            if status is not None else store._repo.list_collection(collection, task_id=task_id))
    return [body for _identifier, body, _revision in rows
            if session_id is None or body.get('session_id') == session_id]


def _running_requests(store, task_id):
    requests = [row for row in _rows(store, REQUESTS, task_id)
                if row.get('status') in ('queued', 'delivered') and not row.get('report_id')]
    if not requests:
        return []
    # All pending requests in this assembly see the same session state. A later
    # assembly queries again, so a newly finished session never stays cached as live.
    running = {body.get('session_id') for _identifier, body, _revision in
               store._repo.list_collection('sessions', task_id=task_id, status='running')}
    return [row for row in requests if row['session_id'] in running]


def open_request(store, task_id, session_id):
    """Return the unanswered request for one live session, if any."""
    rows = [row for row in _rows(store, REQUESTS, task_id, session_id)
            if row.get('status') in ('queued', 'delivered') and not row.get('report_id')]
    return max(rows, key=lambda row: row['created_at']) if rows else None


def request_phase_report(store, ids, task_id, session_id, work_order_id, created_at):
    """Queue one correlated request, explicitly replacing only unversioned requests."""
    with store.transaction() as transaction:
        previous = open_request(transaction, task_id, session_id)
        if previous is not None and 'report_protocol' in previous:
            return None
        identifier = ids.mint('sup')
        request = {
            'request_id': identifier, 'task_id': task_id, 'session_id': session_id,
            'work_order_id': work_order_id, 'kind': 'phase_report', 'status': 'queued',
            'created_at': created_at, 'report_protocol': REPORT_PROTOCOL,
            'reason': 'Lead needs a current phase report before deciding whether this route should continue.',
        }
        if previous is not None:
            request['supersedes_request_id'] = previous['request_id']
            _supersede_request(transaction, ids, previous, identifier, created_at)
        transaction._repo.save(REQUESTS, identifier, request, 0)
        transaction.append_event(ids.mint('evt'), {
            'kind': 'supervision_requested', 'task_id': task_id, 'session_id': session_id,
            'work_order_id': work_order_id, 'request_id': identifier, 'simulation': True,
        })
        return identifier


def _supersede_request(store, ids, previous, successor, created_at):
    identifier = previous['request_id']
    _body, revision = store._repo.load(REQUESTS, identifier)
    store.append_event(ids.mint('evt'), {
        'kind': 'supervision_request_superseded', 'task_id': previous['task_id'],
        'session_id': previous['session_id'], 'request_id': identifier,
        'successor_request_id': successor, 'previous_request': previous,
        'superseded_at': created_at, 'simulation': True,
    })
    store._repo.save(REQUESTS, identifier, {
        **previous, 'status': 'superseded', 'successor_request_id': successor,
        'superseded_at': created_at,
    }, revision)


def pending_requests(store, task_id, session_id):
    return sorted((row for row in _rows(store, REQUESTS, task_id, session_id, status='queued')
                   if row.get('status') == 'queued' and not row.get('report_id')
                   and row.get('report_protocol') == REPORT_PROTOCOL
                   and not row.get('delivery_attempt')),
                  key=lambda row: row['created_at'])


def _request_row(store, request_id, task_id, session_id):
    row = store._repo.load(REQUESTS, request_id)
    if row is None:
        return None
    body, _revision = row
    if (body.get('task_id') != task_id or body.get('session_id') != session_id
            or body.get('report_protocol') != REPORT_PROTOCOL
            or body.get('status') not in ('queued', 'delivered') or body.get('report_id')):
        return None
    return row


def _source_present(source):
    return (all(isinstance(source.get(key), str) and source[key]
                for key in ('id', 'uri_or_blob_ref'))
            and type(source.get('sequence')) is int)


def _identity_present(event, *, item=False):
    keys = ('thread_id', 'turn_id', 'item_id') if item else ('thread_id', 'turn_id')
    return all(isinstance(event.get(key), str) and event[key] for key in keys)


def record_steer(store, ids, task_id, session_id, event, source, at):
    """Bind one send and confirm only its matching acknowledgement, after archiving it."""
    message_id = event.get('message_id', '')
    if (event.get('phase') != 'input_steer' or not message_id.startswith('supervision:')
            or not _identity_present(event) or not _source_present(source)):
        return None
    with store.transaction() as transaction:
        row = _request_row(transaction, message_id.removeprefix('supervision:'), task_id, session_id)
        if row is None:
            return None
        request, revision = row
        attempt = _steer_attempt(request.get('delivery_attempt'), event, source, at)
        if attempt is None:
            return None
        request = {**request, 'delivery_attempt': attempt}
        if attempt['status'] == 'acknowledged':
            request.update(status='delivered', delivered_at=at)
            if request.get('report_candidate'):
                return _promote_report(transaction, ids, request, revision)
        transaction._repo.save(REQUESTS, request['request_id'], request, revision)
        return None


def _steer_attempt(attempt, event, source, at):
    if event.get('event') == 'sending':
        # A request ID names one send, so a failed send's late reply cannot join a retry.
        if attempt is not None:
            return None
        return {'attempt_id': source['id'], 'status': 'sending', 'sent_at': at,
                'thread_id': event['thread_id'], 'turn_id': event['turn_id'],
                'sending_source': source}
    if (attempt is None or attempt['status'] != 'sending'
            or event.get('attempt_id') != attempt['attempt_id']
            or any(event[key] != attempt[key] for key in ('thread_id', 'turn_id'))
            or source['sequence'] <= attempt['sending_source']['sequence']):
        return None
    if event.get('event') == 'failed':
        return {**attempt, 'status': 'failed', 'failed_at': at, 'failed_source': source}
    if event.get('event') == 'acknowledged':
        matched = event.get('ack_turn_id') == attempt['turn_id']
        return {**attempt, 'status': 'acknowledged' if matched else 'unconfirmed',
                'acknowledged_at': at, 'acknowledged_source': source,
                'ack_turn_id': event.get('ack_turn_id')}
    return None


def _report_request_id(event):
    text = event.get('text')
    if (event.get('kind') != 'message' or event.get('event') != 'completed'
            or event.get('message_phase') == 'final_answer' or not isinstance(text, str)):
        return None
    header, separator, body = text.partition('\n')
    marker = _REPORT_MARKER.fullmatch(header.removesuffix('\r'))
    return marker[1] if marker and separator and body.strip() else None


def _candidate_allowed(request, event, source):
    attempt = request.get('delivery_attempt')
    first_seen = source.get('first_seen_sequence')
    return (attempt is not None and attempt['status'] in ('sending', 'acknowledged')
            and not request.get('report_candidate') and type(first_seen) is int
            and attempt['sending_source']['sequence'] < first_seen <= source['sequence']
            and all(event[key] == attempt[key] for key in ('thread_id', 'turn_id')))


def _source_used(store, task_id, event, source, *, request_id=None):
    candidates = [row['report_candidate'] for row in _rows(store, REQUESTS, task_id)
                  if row.get('report_candidate') and row['request_id'] != request_id]
    for row in candidates + _rows(store, REPORTS, task_id):
        if (all(row.get(key) == event[key] for key in ('thread_id', 'turn_id', 'item_id'))
                or row.get('source', {}).get('id') == source['id']):
            return True
    return False


def record_report(store, ids, task_id, session_id, event, source, at):
    """Retain an exact reply as a candidate; only an acknowledged send makes a report."""
    request_id = _report_request_id(event)
    if request_id is None or not _identity_present(event, item=True) or not _source_present(source):
        return None
    with store.transaction() as transaction:
        row = _request_row(transaction, request_id, task_id, session_id)
        if row is None:
            return None
        request, revision = row
        if (not _candidate_allowed(request, event, source)
                or _source_used(transaction, task_id, event, source)):
            return None
        candidate = {key: event.get(key) for key in
                     ('text', 'thread_id', 'turn_id', 'item_id', 'message_phase')}
        candidate.update(source=source, reported_at=at)
        request = {**request, 'report_candidate': candidate}
        if request['delivery_attempt']['status'] == 'acknowledged':
            return _promote_report(transaction, ids, request, revision)
        transaction._repo.save(REQUESTS, request_id, request, revision)
        return None


def _promote_report(store, ids, request, revision):
    candidate = request['report_candidate']
    if _source_used(store, request['task_id'], candidate, candidate['source'],
                    request_id=request['request_id']):
        store._repo.save(REQUESTS, request['request_id'], request, revision)
        return None
    report_id = ids.mint('sup-report')
    store._repo.save(REPORTS, report_id, {
        **candidate, 'report_id': report_id, 'request_id': request['request_id'],
        'task_id': request['task_id'], 'session_id': request['session_id'],
        'work_order_id': request['work_order_id'], 'kind': 'phase_report',
        'report_protocol': REPORT_PROTOCOL, 'delivery_attempt': request['delivery_attempt'],
    }, 0)
    store._repo.save(REQUESTS, request['request_id'], {
        **request, 'status': 'answered', 'report_id': report_id, 'reported_at': candidate['reported_at'],
    }, revision)
    store.append_event(ids.mint('evt'), {
        'kind': 'supervision_reported', 'task_id': request['task_id'],
        'session_id': request['session_id'], 'work_order_id': request['work_order_id'],
        'request_id': request['request_id'], 'report_id': report_id, 'simulation': True,
    })
    return report_id


def reports(store, task_id):
    return sorted(_rows(store, REPORTS, task_id), key=lambda row: row['reported_at'])


def interim_messages(store, task_id, session_id, thread_id, turn_id):
    """Expose previously authenticated control identities, not a second text classifier."""
    messages = []
    for request in _rows(store, REQUESTS, task_id, session_id):
        candidate = request.get('report_candidate')
        if (candidate is None or candidate['thread_id'] != thread_id
                or candidate['turn_id'] != turn_id):
            continue
        # A failed acknowledgement cannot turn an already correlated interim candidate
        # into a Delivery. Only the separate report_id proves confirmed report delivery.
        messages.append({'item_id': candidate['item_id'], 'request_id': request['request_id'],
                         'report_id': request.get('report_id'),
                         'delivery_status': request['delivery_attempt']['status'],
                         'source': candidate['source']})
    return tuple(messages)


def report_inputs(store, task_id, now, interval_s):
    """Return durable planning inputs for new reports and overdue unanswered requests."""
    inputs = set()
    for row in reports(store, task_id):
        inputs.add(('supervision_report', row['report_id']))
    for row in _running_requests(store, task_id):
        if now - row['created_at'] >= interval_s:
            inputs.add(('supervision_overdue', row['request_id']))
    return frozenset(inputs)


def _pending_context(row):
    body = {key: row.get(key) for key in
            ('request_id', 'session_id', 'work_order_id', 'status', 'created_at',
             'delivered_at', 'reason')}
    # Absence in historical requests proves neither a send nor its failure.
    body.update({key: row[key] for key in ('report_protocol', 'delivery_attempt') if key in row})
    return body


def context_snapshot(store, task_id, now=None, interval_s=None):
    """Freeze the requests and reports shown together in one Lead brief."""
    requests = _running_requests(store, task_id)
    return {
        'pending_requests': [_pending_context(row) for row in requests],
        'reports': reports(store, task_id),
        'overdue_request_ids': ([row['request_id'] for row in requests
                                 if now - row['created_at'] >= interval_s]
                                if now is not None and interval_s is not None else []),
    }


def context_line(store, task_id, now=None, interval_s=None, *, snapshot=None):
    body = context_snapshot(store, task_id, now, interval_s) if snapshot is None else snapshot
    return 'runtime_supervision: ' + json.dumps(body, ensure_ascii=False)
