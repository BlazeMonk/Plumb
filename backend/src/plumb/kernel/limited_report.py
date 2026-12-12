"""Freeze one bounded reporting responsibility without settling the original research goal."""

from dataclasses import replace
import json

from plumb.kernel import statuses
from plumb.kernel.records import WorkOrder
from plumb.kernel.store import Stored

REQUESTED = 'limited_report_requested'
SETTLED = 'limited_report_settled'
STAGE = 'host:limited_report'
CRITERIA = (
    'Report the original goal, evidence-backed results and their exact source references.',
    'Separate accepted results, unaccepted partial work, unexecuted coverage and control failures.',
    'State the unresolved conditions and continuation responsibilities; do not claim the original goal achieved.',
)


def requests(store, task_id):
    return store.list_events(task_id, kinds=(REQUESTED,))


def family_ids(store, task_id):
    authors = {row['work_order_id'] for row in requests(store, task_id)}
    return authors | {row.record.work_order_id for row in store.list_work_orders(task_id)
                      if row.record.exit_review_for in authors}


def request_for_work(store, work):
    source_id = work.exit_review_for or work.work_order_id
    return next((row for row in requests(store, work.task_id)
                 if row['work_order_id'] == source_id), None)


def request_family_ids(store, request):
    source = request['work_order_id']
    return {source} | {row.record.work_order_id for row in store.list_work_orders(request['task_id'])
                       if row.record.exit_review_for == source}


def settlement(store, request):
    return next((row for row in store.list_events(request['task_id'], kinds=(SETTLED,))
                 if row['request_id'] == request['request_id']), None)


def source_basis(store, task_id, *, version=2):
    from plumb.contracts.io_registry import PortType
    from plumb.kernel.port_bus import list_packets
    from plumb.kernel.port_publication import current_dag_epoch
    from plumb.kernel.runtime_prerequisites import gap_routing_view
    from plumb.workflow.conductor.impact import validity_basis

    task = store.load_task(task_id).record
    excluded = _reporting_ids(store, task_id) if version >= 2 else family_ids(store, task_id)
    works = [row.record for row in store.list_work_orders(task_id)
             if row.record.work_order_id not in excluded]
    latest = store.latest_deliveries_for_task(task_id)
    return {'goal': task.goal, 'criteria': list(task.goal_criteria),
            **({'dag_epoch': current_dag_epoch(store, task_id)} if version >= 2 else {}),
            'authority': validity_basis(store, task_id),
            'work': [work.as_dict() for work in works],
            'runtime_gaps': gap_routing_view(store, task_id),
            # Publishing this report supersedes older report bundles, not research evidence.
            'ports': [[row.packet_id, row.status, row.delivery_id] for row in list_packets(store, task_id)
                      if row.work_order_id not in excluded
                      and row.port_type != PortType.PRODUCT_REPORT_BUNDLE.value],
            'deliveries': [[work.work_order_id, latest[work.work_order_id]['delivery_id'],
                            latest[work.work_order_id]['disposition']]
                           for work in works if work.work_order_id in latest]}


def _reporting_ids(store, task_id):
    excluded = family_ids(store, task_id)
    excluded.update(row.record.work_order_id for row in store.list_work_orders(task_id)
                    if row.record.expert_id in ('report_writer', 'report_compliance', 'report_reconciler')
                    or row.record.research_stage == 'host:goal_verification')
    excluded.update(row.record.work_order_id for row in store.list_work_orders(task_id)
                    if row.record.exit_review_for in excluded)
    return excluded


def current(store, request):
    source = store.load_work_order(request['work_order_id']).record
    contract = source.as_dict()
    return (source.expert_id == 'report_writer' and source.research_stage == STAGE
            and all(contract.get(key) == value for key, value in request['contract'].items())
            and request['basis'] == source_basis(store, request['task_id'],
                                                  version=request.get('basis_version', 1)))


def limited_report_eligible(store, task_id, *, work_order_id=None):
    if not work_order_id:
        return False
    stored = store.load_work_order(work_order_id)
    if stored is None or stored.record.task_id != task_id or stored.record.expert_id != 'report_writer':
        return False
    request = request_for_work(store, stored.record)
    return bool(request and not settlement(store, request) and current(store, request))


def family_current(store, work):
    request = request_for_work(store, work)
    return bool(request and not settlement(store, request) and current(store, request))


def _research_available(store, task_id):
    from plumb.kernel.environment_dispatch import dispatch_ready
    from plumb.kernel.lab_admission import admission_blockers, needs_node
    from plumb.kernel.research_admission import research_wait_refusal
    from plumb.workflow.conductor.material_index import static_baseline_gap

    excluded = family_ids(store, task_id)
    if any(row.record.task_id == task_id and row.record.work_order_id not in excluded
           for row in store.list_inflight_sessions()):
        return True
    blockers = admission_blockers(store, task_id)
    for row in store.list_pending_work_orders(task_id):
        work = row.record
        if (work.work_order_id in excluded or not dispatch_ready(store, work)
                or static_baseline_gap(store, task_id, candidate=work)
                or blockers and needs_node(store, work)):
            continue
        refusal = research_wait_refusal(store, work)
        if not refusal or refusal['automatic_wait']:
            return True
    return False


def ensure_request(store, ids, evidence, task_id, reason):
    """Called at an existing idle/block boundary, in its transaction; never executes work."""
    from plumb.kernel.research_contract import enabled
    from plumb.workflow.conductor.impact import hard_wait

    if evidence is None or not enabled(store, task_id) or hard_wait(store, task_id):
        return None
    basis = source_basis(store, task_id)
    previous = next((row for row in reversed(requests(store, task_id)) if row['basis'] == basis), None)
    if previous:
        return None if settlement(store, previous) else previous
    if _research_available(store, task_id):
        return None
    return _create_request(store, ids, evidence, task_id, reason, basis)


def _create_request(store, ids, evidence, task_id, reason, basis):
    request_id, work_id = ids.mint('limited-report'), ids.mint('wo')
    snapshot, references = _snapshot(store, evidence, task_id, reason, basis)
    reference = request_id + '-facts'
    evidence.put(task_id, reference, json.dumps(snapshot, ensure_ascii=False).encode(),
                 kind='limited-report-facts')
    work = WorkOrder(work_id, task_id,
        'Write a simulation-only limited report from the assigned frozen facts and archived evidence. '
        'This report closes a reporting responsibility, not the original research goal. '
        'Do not investigate the target, acquire new observations, or treat unexecuted work as negative results. '
        'Return findings=[] and evidence_produced=[]; report artifacts may cite the assigned originals. '
        'Keep the report_writer original artifact contract and cite source evidence. '
        'The host facts snapshot proves recorded process state only.',
        CRITERIA, 'report_writer', operation='read', inputs=(reference, *references),
        research_stage=STAGE, priority=0, port_bindings=_frozen_ports(store, task_id))
    store.create_work_order(work)
    contract = {key: work.as_dict()[key] for key in
                ('goal', 'acceptance', 'operation', 'inputs', 'targets', 'depends_on', 'port_bindings')
                if key in work.as_dict()}
    event = {'kind': REQUESTED, 'task_id': task_id, 'request_id': request_id, 'basis_version': 2,
             'work_order_id': work_id, 'reason': reason, 'basis': basis,
             'snapshot_ref': reference, 'contract': contract, 'simulation': True}
    store.append_event(ids.mint('evt'), event)
    store.append_decision(ids.mint('dec'), {'by': 'kernel', 'task_id': task_id,
        'work_order_id': work_id, 'disposition': 'accepted',
        'reason': 'Frozen limited reporting responsibility admitted; original goal remains unresolved.'})
    return event


def _frozen_ports(store, task_id):
    from plumb.contracts.io_registry import EXPERT_IO_REGISTRY
    from plumb.kernel.port_bus import list_packets

    packets = list_packets(store, task_id, allow_provisional=False)
    excluded = _reporting_ids(store, task_id)
    return {slot.name: [packet.packet_id for packet in packets
                        if packet.port_type == slot.port_type.value
                        and packet.work_order_id not in excluded]
            for slot in EXPERT_IO_REGISTRY['report_writer'].inputs}


def _snapshot(store, evidence, task_id, reason, basis):
    excluded, deliveries, references = _reporting_ids(store, task_id), [], set()
    for stored in store.list_work_orders(task_id):
        work = stored.record
        if work.work_order_id in excluded:
            continue
        references.update((*work.inputs, *work.dependency_inputs))
        for delivery in store.list_deliveries_for_work_order(work.work_order_id):
            deliveries.append({key: delivery.get(key) for key in
                ('delivery_id', 'work_order_id', 'attempt', 'disposition', 'reason', 'output', 'artifacts')})
            for row in delivery.get('artifacts', ()):
                references.add(row['artifact_ref'])
                references.update(row['evidence_refs'])
            references.update(_output_references(delivery))
    available = sorted(ref for ref in references if evidence.exists(task_id, ref))
    failures = [row for row in store.list_decisions(task_id)
                if row.get('disposition') == 'rejected' and row.get('session_id')]
    return ({'schema': 'limited-report-facts/v1', 'simulation': True, 'acceptance_effect': 'none',
             'original_goal_achieved': False, 'basis': basis, 'closure_reason': reason,
             'deliveries': deliveries, 'planning_failures': failures,
             'unavailable_historical_refs': sorted(references - set(available))}, tuple(available))


def _output_references(delivery):
    output = delivery.get('output') or {}
    if (not isinstance(output, dict) or delivery.get('format_invalid')
            or delivery.get('protocol_rejected')):
        return set()  # Rejected wire bytes are process facts, not an evidence inventory.
    references = {row['evidence_id'] for row in output.get('evidence_produced', ())}
    for field, key in (('goal_coverage', 'evidence_ref'), ('exit_gate_coverage', 'evidence_refs'),
                       ('runtime_prerequisite_gaps', 'evidence_refs'),
                       ('external_input_requests', 'evidence_refs')):
        for row in output.get(field, ()):
            references.update(row.get(key, ()))
    return references


def reviewed_delivery(store, work, delivery):
    """Only the accepted audit of this exact submitted Delivery proves report review."""
    if not delivery or delivery['disposition'] != 'accepted':
        return False
    source_id = delivery.get('source_delivery_id', delivery['delivery_id'])
    for event in store.list_events(work.task_id, kinds=('expert_exit_review_settled',)):
        if (not event.get('accepted') or event['work_order_id'] != work.work_order_id
                or event.get('source_delivery_id') != source_id
                or event.get('attempt') != delivery['attempt']):
            continue
        review = store.load_work_order(event['review_work_order_id']).record
        results = store.list_deliveries_for_work_order(review.work_order_id)
        if (review.expert_id == 'report_compliance' and review.exit_review_for == work.work_order_id
                and review.exit_review_delivery == source_id
                and review.exit_review_attempt == delivery['attempt']
                and review.status == statuses.COMPLETED
                and any(row['delivery_id'] == event['review_delivery_id']
                        and row['disposition'] == 'accepted' for row in results)):
            return True
    return _packet_reviewed(store, work, source_id)


def _packet_reviewed(store, work, source_id):
    from plumb.contracts.io_registry import PortType
    from plumb.kernel.port_bus import list_packets

    packets = {row.packet_id for row in list_packets(store, work.task_id, include_inactive=True)
               if row.work_order_id == work.work_order_id and row.delivery_id == source_id
               and row.port_type == PortType.PRODUCT_REPORT_BUNDLE.value}
    if not packets:
        return False
    claims = {row['session_id']: row for row in
              store.list_events(work.task_id, kinds=('research_work_claimed',))}
    for stored in store.list_work_orders(work.task_id):
        review = stored.record
        if (review.expert_id != 'report_compliance' or review.exit_review_for
                or review.status != statuses.COMPLETED):
            continue
        for delivery in store.list_deliveries_for_work_order(review.work_order_id):
            if delivery['disposition'] != 'accepted' or delivery['attempt'] != review.attempts:
                continue
            claim = claims.get(delivery['session_id']) or {}
            selector = claim.get('bound_contract', {}).get('port_bindings', {}).get('product_report')
            selected = [selector] if isinstance(selector, str) else selector
            if (isinstance(selected, list) and len(selected) == 1
                    and selected[0].removeprefix('packet:') in packets):
                return True
    return False


def finish_request(store, ids, request, state, *, delivery_id='', reason=''):
    if settlement(store, request):
        return
    store.append_event(ids.mint('evt'), {'kind': SETTLED, 'task_id': request['task_id'],
        'request_id': request['request_id'], 'work_order_id': request['work_order_id'],
        'state': state, 'delivery_id': delivery_id, 'reason': reason,
        'original_goal_achieved': False, 'simulation': True})


def cancel_pending(store, request):
    for row in store.list_work_orders(request['task_id']):
        if (row.record.work_order_id == request['work_order_id']
                or row.record.exit_review_for == request['work_order_id']):
            if row.record.status == statuses.PENDING:
                store.save_work_order(Stored(replace(row.record, status=statuses.CANCELLED), row.revision))
