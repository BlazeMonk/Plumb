"""Freeze resolved packets for one Session while preserving the work's original selectors."""

from plumb.contracts.io_registry import EXPERT_IO_REGISTRY
from plumb.kernel.material_input_contract import resolve_material_inputs, uses_port_inputs

BOUND = 'session_material_inputs_bound'


def freeze_session_material_inputs(store, ids, work, session):
    if (session.repair_of_session_id or work.exit_review_for or work.expert_id not in EXPERT_IO_REGISTRY
            or not uses_port_inputs(store, work)):
        return
    slots, missing = resolve_material_inputs(store, work)
    if missing:
        raise ValueError('Session material claim changed: ' + '; '.join(missing))
    store.append_event(ids.mint('evt'), {'kind': BOUND, 'task_id': work.task_id,
        'work_order_id': work.work_order_id, 'session_id': session.session_id,
        'selectors': dict(work.port_bindings), 'slots': slots, 'simulation': True})


def session_material_inputs(store, work, session):
    source = session.repair_of_session_id or session.session_id
    event = next((row for row in reversed(store.list_events(work.task_id, kinds=(BOUND,)))
                  if row['session_id'] == source), None)
    if event is not None:
        return event['slots']
    # Already-open historical Sessions predate this event; their explicit selectors
    # remain authoritative. New claims always record the snapshot before dispatch.
    slots, missing = resolve_material_inputs(store, work)
    if missing:
        raise ValueError('Historical Session materials are unavailable: ' + '; '.join(missing))
    return slots


def mounted_session_snapshot(store, session_dir, slots):
    from pathlib import Path

    session = store.load_session(Path(session_dir).name) if store and hasattr(store, 'load_session') else None
    if session is None:
        return False
    events = store.list_events(session.record.task_id, kinds=(BOUND,))
    source = session.record.repair_of_session_id or session.record.session_id
    event = next((row for row in reversed(events) if row['session_id'] == source), None)
    if event is None:
        return False
    if slots != event['slots']:
        raise ValueError('Mounting must use this Session frozen material snapshot.')
    if session.record.repair_of_session_id:
        return True
    for packets in slots.values():
        for packet in packets:
            current = store._repo.load('port_packets', packet['packet_id'])
            if current is None or current[0]['status'] == 'stale':
                raise ValueError('A frozen Session material source was explicitly invalidated.')
    # Supersession selects the next Session's source; it does not revoke an already
    # claimed immutable artifact. Explicit stale marks still fence active research.
    return True
