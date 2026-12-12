"""Original observations keep their author while a logical Delivery is corrected."""

from plumb.kernel.format_recovery import FORMATS


def observation_source(store, work, session_id):
    stored = store.load_session(session_id)
    if stored is None:
        return ''
    session = stored.record
    if (session.task_id, session.work_order_id) != (work.task_id, work.work_order_id):
        return ''
    if not session.repair_of_session_id:
        return session.session_id
    loaded = store._repo.load(FORMATS, session.logical_delivery_id)
    if loaded is None or not _current_correction(loaded[0], session):
        return ''
    source = store.load_session(session.repair_of_session_id).record
    # A correction claim has its own physical attempt. Only its persisted logical
    # submission can lend observations; another research attempt cannot do so.
    fields = ('task_id', 'work_order_id', 'logical_delivery_id', 'delivery_round',
              'delivery_contract_version', 'acceptance_items')
    if source.repair_of_session_id or any(getattr(source, key) != getattr(session, key) for key in fields):
        return ''
    return source.session_id


def _current_correction(state, session):
    fields = ('task_id', 'work_order_id', 'logical_delivery_id', 'delivery_round', 'format_revision')
    return (state['state'] == 'resolved' and state['current_session_id'] == session.session_id
            and state['source_session_id'] == session.repair_of_session_id
            and all(state[key] == getattr(session, key) for key in fields))
