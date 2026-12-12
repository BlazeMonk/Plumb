"""Keep runtime supervision tied to the brief a Lead actually received."""

from plumb.kernel.format_recovery import FORMATS
from plumb.persistence.supervision import context_snapshot, report_inputs

OBSERVED = 'lead_supervision_observed'
INPUT_KINDS = frozenset(('supervision_report', 'supervision_overdue'))


def supervise_active(conductor, task_id):
    """Do not steer a live expert turn toward a phase report.

    Runtime ``turn/steer`` is control traffic, but current model providers may treat the
    phase-report request as the latest user instruction and end the active turn after the
    report. That creates ``interim_only`` deliveries even though the expert had enough input
    to produce its final result. Until provider turns can prove that a phase report cannot
    end the turn, preserve substantive delivery as the only live-turn route.
    """
    return


def planning_context(store, session, now, interval_s):
    with store.transaction() as transaction:
        if session.repair_of_session_id:
            state = transaction._repo.load(FORMATS, session.logical_delivery_id)[0]
            # Old repairs have no proof of observing any runtime supervision.
            return state.get('planning_supervision', {
                'pending_requests': [], 'reports': [], 'overdue_request_ids': []})
        snapshot = context_snapshot(transaction, session.task_id, now, interval_s)
        seen = observed_inputs(transaction, session.task_id)
        # Keep the complete brief; these identities focus attention without treating a
        # progress label as proof of no impact or discarding a late report.
        return {**snapshot,
            'new_report_ids': [row['report_id'] for row in snapshot['reports']
                               if ('supervision_report', row['report_id']) not in seen],
            'new_overdue_request_ids': [identifier for identifier in snapshot['overdue_request_ids']
                                       if ('supervision_overdue', identifier) not in seen]}


def snapshot_inputs(snapshot):
    return frozenset({('supervision_report', row['report_id']) for row in snapshot['reports']}
                     | {('supervision_overdue', identifier)
                        for identifier in snapshot['overdue_request_ids']})


def remember_observation(store, ids, session, snapshot, outcome, *, review_only=False):
    saved = store._repo.load(FORMATS, session.logical_delivery_id)
    if saved and not session.repair_of_session_id and 'planning_supervision' not in saved[0]:
        state, revision = saved
        store._repo.save(FORMATS, session.logical_delivery_id,
                        {**state, 'planning_supervision': snapshot}, revision)
    if review_only or outcome.interrupted or outcome.waiting or outcome.execution_failed:
        return
    inputs = snapshot_inputs(snapshot)
    if not inputs:
        return
    # Observation is not plan acceptance. Rejected replies still saw this brief;
    # their existing bounded correction flow owns any subsequent retry.
    store.append_event(ids.mint('evt'), {
        'kind': OBSERVED, 'task_id': session.task_id, 'lead_session_id': session.session_id,
        'source_session_id': session.repair_of_session_id or session.session_id,
        'inputs': [list(item) for item in sorted(inputs)],
        'simulation': True,
    })


def observed_inputs(store, task_id):
    event = next(iter(reversed(store.list_events(task_id, kinds=(OBSERVED,)))), None)
    return frozenset(tuple(item) for item in event['inputs']) if event else frozenset()


def unplanned_inputs(conductor, store, task_id):
    from plumb.workflow.conductor.lead_format import lead_format_block
    from plumb.workflow.conductor.plan_correction import correction_block_reason

    blocked = lead_format_block(store, task_id)
    if correction_block_reason(store, task_id) or blocked and blocked['state'] == 'exhausted':
        return frozenset()  # A new stage report cannot reset the protocol correction limit.
    return report_inputs(store, task_id, conductor._kernel._clock.now(),
                         conductor._supervision_interval_s) - observed_inputs(store, task_id)
