"""Read a consumer's newly prepared supplement without changing its frozen input contract."""

from plumb.contracts.prerequisite import COLLECTION
from plumb.kernel.review_scope import assigned_evidence_review
from plumb.workflow.prerequisites import current


def read_prepared_result(store, evidence, task_id, work, reference):
    if work is None or work.task_id != task_id or assigned_evidence_review(store, work):
        return None
    rows = store._repo.list_collection(COLLECTION, task_id=task_id)
    row = next((row for _, row, _ in rows if row['consumer_work_order_id'] == work.work_order_id
                and row['status'] == 'satisfied' and not row.get('superseded_by')
                and reference in row['result_refs'] and current(store, row)), None)
    if row is None:
        return None
    # Same-session results postdate inputs/_index.json. Read the exact durable bytes,
    # but keep their supplemental identity and the author's original citation gate.
    return {'status': 'succeeded', 'evidence_id': reference, 'preparation_request_id': row['request_id'],
            'text': evidence.read_bytes(task_id, reference).decode('utf-8'),
            'input_role': 'dependency', 'research_accepted': False, 'executed_remote': False,
            'guidance': 'This is a fixed preparation supplement, not a newly assigned original research input. '
                        'The original acceptance and citation requirements still apply.'}
