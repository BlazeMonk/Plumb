"""Resolve audit criteria from the submitted author contract, never a replacement's list."""

import json


def source_acceptance(store, review):
    delivery = next((row for row in store.list_deliveries_for_work_order(review.exit_review_for)
                     if row['delivery_id'] == review.exit_review_delivery), None)
    if (delivery is None or delivery.get('source_delivery_id')
            or delivery.get('disposition') != 'review_required'
            or delivery['attempt'] != review.exit_review_attempt):
        raise ValueError('Original audit submission identity is unavailable or does not match its attempt.')
    if not delivery.get('session_id'):
        raise ValueError('Original audit submission Session identity is unavailable.')
    session = store.load_session(delivery['session_id'])
    if session and (session.record.task_id != review.task_id
                    or session.record.work_order_id != review.exit_review_for):
        raise ValueError('Original audit submission Session does not match its source work.')
    version = delivery.get('delivery_contract_version', session.record.delivery_contract_version if session else 1)
    items = delivery.get('acceptance_items', list(session.record.acceptance_items) if session else [])
    if items:
        return tuple(row['text'] for row in items)
    if version >= 2:
        raise ValueError('Original audit submission has no frozen acceptance_items.')
    return _legacy_acceptance(store, review, delivery)


def _legacy_acceptance(store, review, delivery):
    # v1 froze criterion text in the author's taskpack, before structured Session IDs existed.
    # Neither a current author row nor an already reduced predecessor review is that snapshot.
    task = store.load_task(review.task_id).record
    path = (store.sessions_root / task.product_id / review.task_id
            / delivery['session_id'] / 'taskpack.json')
    if not path.is_file():
        raise ValueError('Original legacy audit acceptance snapshot is unavailable; restore its frozen taskpack.')
    pack = json.loads(path.read_text(encoding='utf-8'))
    if pack.get('task_id') != review.task_id or pack.get('work_order_id') != review.exit_review_for:
        raise ValueError('Original legacy audit taskpack does not match the submitted source work.')
    if not pack.get('acceptance'):
        raise ValueError('Original legacy audit taskpack has no frozen acceptance criteria.')
    return tuple(pack['acceptance'])


def review_acceptance_problem(store, review, delivery):
    try:
        expected = source_acceptance(store, review)
    except ValueError as error:
        return str(error)
    if tuple(review.acceptance) != expected:
        return 'Exit audit contract differs from the original submitted acceptance; a fresh independent review is required.'
    rows = (delivery.get('output') or {}).get('goal_coverage', ())
    criteria = [row['criterion_id'] for row in rows]
    if len(criteria) != len(expected) or set(criteria) != set(expected):
        return 'Exit audit must assess every frozen original acceptance criterion exactly once.'
    return None
