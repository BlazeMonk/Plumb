"""Persist incomplete Delivery waits under their distinct recovery authorities."""

from dataclasses import replace

from plumb.kernel.store import Stored


def record_wait_request(store, ids, work, session_id, delivery_id, outcome):
    from plumb.kernel.wait_classification import record_classification

    classified = record_classification(store, ids, work, session_id, delivery_id, outcome)
    if outcome.runtime_prerequisite_gaps:
        from plumb.kernel.runtime_prerequisites import record_gap_request

        record_gap_request(store, ids, work, session_id, delivery_id, outcome)
    if outcome.external_input_requests:
        from plumb.kernel.external_input import record_request

        record_request(store, ids, work, session_id, delivery_id, outcome,
                       existing_input_ids=classified['existing_input_ids'] if classified else None,
                       classification_input_window=classified['classification_input_window'] if classified else None)
    if outcome.host_control_waits:
        from plumb.kernel.host_waits import record_wait

        record_wait(store, ids, work, session_id, delivery_id, outcome)


def settle_wait_request(store, fresh, outcome):
    waiting = ('runtime_prerequisite_gap' if outcome.runtime_prerequisite_gaps else
               'external_input' if outcome.external_input_requests else 'host_control')
    updated = replace(fresh.record, status='waiting', waiting_for=waiting,
                      wait_reason=outcome.reason, wait_generation=None)
    store.save_work_order(Stored(updated, fresh.revision))


def outstanding_wait(store, work):
    from plumb.kernel.external_input import pending_requests
    from plumb.kernel.runtime_prerequisites import pending_gap_requests
    from plumb.kernel.host_waits import pending_host_waits

    for kind, requests in (
        ('runtime_prerequisite_gap', pending_gap_requests(store, work.task_id)),
        ('external_input', pending_requests(store, work.task_id)),
        ('host_control', pending_host_waits(store, work.task_id)),
    ):
        if request := requests.get(work.work_order_id):
            return kind, request['reason']
    return '', ''


def refresh_wait_state(store, work_order_id):
    """Called only after an authorized resolution, in that same transaction."""
    fresh = store.load_work_order(work_order_id)
    work = fresh.record
    if (store.load_task(work.task_id).record.status != 'running' or work.status != 'waiting'
            or work.waiting_for not in ('external_input', 'runtime_prerequisite_gap', 'host_control')):
        return
    kind, reason = outstanding_wait(store, work)
    updated = replace(work, status='waiting' if kind else 'pending',
                      waiting_for=kind, wait_reason=reason, wait_generation=None)
    if updated != work:
        store.save_work_order(Stored(updated, fresh.revision))
