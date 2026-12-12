"""Frozen-field author corrections remain unsettled protocol deliveries."""

import unittest
from types import SimpleNamespace
from unittest import mock

from plumb.kernel.records import Session, WorkOrder
from plumb.kernel.statuses import BLOCKED, PENDING, SESSION_RUNNING, WAITING
from plumb.workflow.conductor import review_dispatch


class _Store:
    def __init__(self, works, formats, deliveries, sessions=()):
        self._works = works
        self._formats = formats
        self._deliveries = deliveries
        self._sessions = {row.session_id: row for row in sessions}
        self._repo = self

    def list_work_orders(self, task_id):
        return [SimpleNamespace(record=row) for row in self._works]

    def latest_deliveries_for_task(self, task_id):
        return dict(self._deliveries)

    def load_session(self, session_id):
        return SimpleNamespace(record=self._sessions[session_id]) if session_id in self._sessions else None

    def list_collection(self, collection, **filters):
        rows = []
        if collection != review_dispatch.FORMATS:
            return rows
        for row in self._formats:
            assert row['task_id'] == filters['task_id']
            rows.append((row['logical_delivery_id'], dict(row), 0))
        return rows


def _author_correction(state='pending', current_session_id=None, mode='author_correction'):
    return {
        'task_id': 'task',
        'work_order_id': 'wo-repair',
        'role': 'expert',
        'logical_delivery_id': 'author-1',
        'source_session_id': 'author-1',
        'delivery_round': 1,
        'format_revision': 0,
        'max_repairs': 2,
        'delivery_contract_version': 2,
        'state': state,
        'mode': mode,
        'current_session_id': current_session_id,
    }


def _delivery():
    return {
        'delivery_id': 'del-1',
        'work_order_id': 'wo-repair',
        'attempt': 1,
        'disposition': BLOCKED,
        'format_invalid': True,
        'logical_delivery_id': 'author-1',
        'delivery_round': 1,
        'format_revision': 0,
    }


def _repair_work(status=PENDING, waiting_for='format_repair'):
    return WorkOrder(
        'wo-repair', 'task', 'repair the delivery', ('criterion',), 'expert',
        status=status, waiting_for=waiting_for, priority=1, operation='research')


class ReviewDispatchAuthorCorrectionTest(unittest.TestCase):
    def test_pending_author_correction_is_priority_protocol_work(self):
        work = _repair_work()
        store = _Store([work], [_author_correction()], {'wo-repair': _delivery()})
        with mock.patch.object(review_dispatch, 'dispatch_ready', return_value=True):
            self.assertTrue(review_dispatch._format_work(
                store, work, _author_correction(), _delivery()))

    def test_terminal_or_mismatched_author_correction_is_not_priority(self):
        work = _repair_work()
        store = _Store([work], [_author_correction()], {'wo-repair': _delivery()})
        with mock.patch.object(review_dispatch, 'dispatch_ready', return_value=True):
            for state in ('resolved', 'content_rejected', 'contract_rejected', 'exhausted'):
                with self.subTest(state=state):
                    self.assertFalse(review_dispatch._format_work(
                        store, work, _author_correction(state=state), _delivery()))
            self.assertFalse(review_dispatch._format_work(
                store, work, _author_correction(state='running', current_session_id='repair-1'),
                {**_delivery(), 'format_invalid': False}))
            self.assertFalse(review_dispatch._format_work(
                store, work, _author_correction(), {**_delivery(), 'logical_delivery_id': 'stale'}))

    def test_running_author_correction_is_priority_only_for_the_owned_repair_session(self):
        work = _repair_work(status='running', waiting_for='')
        state = _author_correction(state='running', current_session_id='repair-1')
        state['format_revision'] = 1
        session = Session(
            'repair-1', 'wo-repair', 'task', 'expert', status=SESSION_RUNNING,
            logical_delivery_id='author-1', delivery_round=1, format_revision=1,
            repair_of_session_id='author-1')
        store = _Store([work], [state], {'wo-repair': _delivery()}, [session])
        self.assertTrue(review_dispatch._format_work(store, work, state, _delivery()))

        self.assertFalse(review_dispatch._format_work(
            store, work, _author_correction(state='running', current_session_id='repair-2'), _delivery()))

    def test_author_correction_is_admitted_before_unrelated_ordinary_work(self):
        repair = _repair_work()
        ordinary = WorkOrder(
            'wo-ordinary', 'task', 'new research', ('criterion',), 'other_expert',
            status=PENDING, priority=0, operation='research')
        audit = WorkOrder(
            'wo-audit', 'task', 'audit source work', (), 'other_expert', status=PENDING,
            exit_review_for='wo-source', operation='research')
        store = _Store(
            [repair, ordinary, audit], [_author_correction()], {'wo-repair': _delivery()})
        changed = frozenset({('result', 'wo-repair')})
        with mock.patch.object(review_dispatch, 'dispatch_ready', return_value=True), \
                mock.patch.object(review_dispatch, 'execution_block_reason', return_value=False), \
                mock.patch.object(review_dispatch, 'has_unplanned_notes', return_value=False), \
                mock.patch.object(review_dispatch, 'pending_messages', return_value=False), \
                mock.patch.object(review_dispatch, 'has_unplanned_environment', return_value=False), \
                mock.patch.object(review_dispatch, 'correction_pending', return_value=False):
            self.assertTrue(review_dispatch.has_priority_review(store, 'task'))
            self.assertTrue(review_dispatch.review_before_plan(
                store, 'task', changed, candidate=repair))
            self.assertTrue(review_dispatch.review_before_plan(
                store, 'task', changed, candidate=audit))
            self.assertFalse(review_dispatch.review_before_plan(
                store, 'task', changed, candidate=ordinary))


if __name__ == '__main__':
    unittest.main()
