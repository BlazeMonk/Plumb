"""Seed explicit report lineage for projection tests; the pipeline suite executes its gates."""

from plumb.contracts.io_registry import PortType
from plumb.kernel.port_bus import publish_packet
from plumb.kernel.records import Session, WorkOrder
from plumb.kernel.report_closure import freeze_report_basis


def seed_report_author(store, evidence, ids, task_id):
    work_id, session_id, delivery_id = ids.mint('wo'), ids.mint('sess'), ids.mint('del')
    work = WorkOrder(work_id, task_id, 'Write the fixture report.', ('Report the recorded evidence.',),
                     'report_writer', status='completed', attempts=1)
    store.create_work_order(work)
    session = Session(session_id, work_id, task_id, 'expert', status='finished')
    store.create_session(session)
    freeze_report_basis(store, ids, work, session)
    reference = ids.mint('report-original')
    evidence.put(task_id, reference, b'# Simulation fixture report\nNo positive findings.\n',
                 kind='expert_artifact')
    artifacts = [{'artifact_ref': reference, 'relative_path': 'analysis_report.md',
                  'media_type': 'text/markdown', 'evidence_refs': []}]
    store.append_delivery(delivery_id, {'delivery_id': delivery_id, 'work_order_id': work_id,
        'session_id': session_id, 'attempt': 1, 'disposition': 'accepted', 'artifacts': artifacts,
        'reason': 'Projection fixture author accepted; review is separately recorded.'})
    packet = publish_packet(store, task_id=task_id, port_type=PortType.PRODUCT_REPORT_BUNDLE,
        producer_expert_id='report_writer', work_order_id=work_id, session_id=session_id,
        delivery_id=delivery_id, artifacts=artifacts, capabilities=('report_ready',))
    return {'work': work, 'session': session, 'delivery_id': delivery_id, 'packet': packet}


def seed_exact_report_review(store, ids, author):
    work, source_id = author['work'], author['delivery_id']
    review_id, delivery_id = ids.mint('wo'), ids.mint('del')
    review = WorkOrder(review_id, work.task_id, 'Audit the exact report.', work.acceptance,
        'report_compliance', status='completed', attempts=1, exit_review_for=work.work_order_id,
        exit_review_delivery=source_id, exit_review_attempt=work.attempts)
    store.create_work_order(review)
    store.append_delivery(delivery_id, {'delivery_id': delivery_id, 'work_order_id': review_id,
        'session_id': ids.mint('sess'), 'attempt': 1, 'disposition': 'accepted', 'artifacts': [],
        'reason': 'Projection fixture exact report review accepted.'})
    store.append_event(ids.mint('evt'), {'kind': 'expert_exit_review_settled', 'task_id': work.task_id,
        'work_order_id': work.work_order_id, 'review_work_order_id': review_id,
        'review_delivery_id': delivery_id, 'source_delivery_id': source_id,
        'attempt': work.attempts, 'accepted': True, 'simulation': True})
    return review
