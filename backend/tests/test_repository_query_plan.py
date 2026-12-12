"""Regression: task-delivery joins must use the existing work-order expression index."""

from contextlib import contextmanager
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from plumb.persistence.repository import Repository, _ACTIVE_TRANSACTIONS


class RepositoryQueryPlanTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repository = Repository(Path(self.temp.name) / 'test.db')
        self.repository.save('work_orders', 'work', {'task_id': 'task'}, 0)
        self.repository.save('deliveries', 'delivery', {'work_order_id': 'work'}, 0)
        self.repository.save('deliveries', 'other', {'work_order_id': 'missing'}, 0)

    def test_work_order_task_lookup_uses_work_order_index(self):
        statements = []
        original_connect = self.repository._connect

        @contextmanager
        def traced_connect(*args, **kwargs):
            with original_connect(*args, **kwargs) as db:
                db.set_trace_callback(statements.append)
                yield db

        with patch.object(self.repository, '_connect', traced_connect):
            rows = self.repository.list_collection(
                'deliveries', work_order_task_id='task')

        self.assertEqual([row[0] for row in rows], ['delivery'])
        self.assertTrue(
            any('INDEXED BY records_work_order_id' in statement for statement in statements),
            'The delivery task join must use records_work_order_id.',
        )


    def test_id_seeding_projection_reads_only_ids(self):
        statements = []
        original_connect = self.repository._connect

        @contextmanager
        def traced_connect(*args, **kwargs):
            with original_connect(*args, **kwargs) as db:
                db.set_trace_callback(statements.append)
                yield db

        with patch.object(self.repository, '_connect', traced_connect):
            ids = self.repository.list_ids('deliveries')

        self.assertEqual(ids, ['delivery', 'other'])
        self.assertTrue(
            any(statement.startswith('SELECT id FROM records WHERE collection')
                for statement in statements),
            'ID seeding must use an id-only projection.',
        )
        self.assertFalse(
            any('body' in statement.lower() for statement in statements),
            'ID seeding must not decode historical record bodies.',
        )

    def test_same_thread_transaction_reentry_joins_the_active_repository(self):
        self.repository.save('events', 'root', {'value': 1}, 0)
        with self.repository.transaction() as outer:
            with self.repository.transaction() as inner:
                self.assertIs(inner, outer)
            # A domain helper accidentally holding the shared repository must not
            # open a second writer transaction against the same SQLite file.
            self.repository.save('events', 'nested', {'value': 2}, 0)
            outer.save('events', 'nested-through-view', {'value': 3}, 0)

        self.assertEqual(self.repository.load('events', 'nested'), ({'value': 2}, 1))
        self.assertEqual(
            self.repository.load('events', 'nested-through-view'), ({'value': 3}, 1))
        self.assertEqual(_ACTIVE_TRANSACTIONS.stack, [])

if __name__ == '__main__':
    unittest.main()
