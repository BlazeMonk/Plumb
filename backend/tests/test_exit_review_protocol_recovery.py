from pathlib import Path
import tempfile
import unittest

from plumb.kernel.exit_review import settle_exit_reviews
from plumb.kernel.ids import IdSequencer
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.statuses import BLOCKED, SESSION_BLOCKED, WAITING
from plumb.kernel.store import KernelStore
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository


class ExitReviewProtocolRecoveryTest(unittest.TestCase):

    def test_malformed_review_final_queues_a_fresh_independent_successor(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = KernelStore(Repository(root / 'store.db'))
            store.create_task(Task('task', 'product', 'source work', 'authorized', 'simulation_only', status='running'))
            store.create_work_order(WorkOrder(
                'wo-source', 'task', 'source work', ('source criterion',), 'api_extractor',
                status=WAITING, attempts=10, waiting_for='exit_gate_review'))
            store.create_work_order(WorkOrder(
                'wo-review', 'task', 'independent review', ('source criterion',), 'api_extractor',
                status=BLOCKED, attempts=1, parent_delivery='del-1000',
                exit_review_for='wo-source', exit_review_attempt=10,
                exit_review_delivery='del-1000', waiting_for='format_blocked',
                wait_reason='protocol_content_unrecoverable'))
            store.append_delivery('del-1000', {
                'delivery_id': 'del-1000', 'work_order_id': 'wo-source', 'attempt': 10,
                'session_id': 'source-sess', 'disposition': 'review_required', 'reason': 'pending',
                'output': {}, 'artifacts': [], 'acceptance_items': [
                    {'id': 'c1', 'text': 'source criterion'}],
                'delivery_contract_version': 3,
            })
            review_session = Session('sess-1', 'wo-review', 'task', 'expert',
                status=SESSION_BLOCKED, delivery_contract_version=3,
                acceptance_items=({'id': 'c1', 'text': 'source criterion'},),
                logical_delivery_id='sess-1', delivery_round=1)
            store.create_session(review_session)
            store.append_delivery('del-1002', {
                'delivery_id': 'del-1002', 'work_order_id': 'wo-review', 'attempt': 1,
                'session_id': 'sess-1', 'disposition': 'blocked', 'raw_output': None,
                'output': None, 'format_invalid': True, 'artifacts': [],
                'reason': 'protocol_content_unrecoverable: Original final text cannot be isolated as '
                          'JSON fields and values without discarding content; a new substantive reply is required.',
            })
            store._repo.save('delivery_formats', 'sess-1', {
                'task_id': 'task', 'work_order_id': 'wo-review', 'role': 'expert',
                'logical_delivery_id': 'sess-1', 'source_session_id': 'sess-1',
                'delivery_round': 1, 'format_revision': 0, 'max_repairs': 2,
                'delivery_contract_version': 3,
                'acceptance_items': [{'id': 'c1', 'text': 'source criterion'}],
                'source_diagnostics': [{'path': '$', 'code': 'json_syntax', 'message': 'invalid JSON'}],
                'state': 'content_rejected',
                'diagnostics': [{'path': '$', 'code': 'json_syntax', 'message': 'invalid JSON'}],
                'reason': 'protocol_content_unrecoverable: Original final text cannot be isolated as '
                          'JSON fields and values without discarding content; a new substantive reply is required.',
                'current_session_id': None, 'last_invalid_session_id': 'sess-1',
            }, 0)
            evidence = EvidenceStore(root / 'evidence')
            evidence.put('task', 'sess-1-final',
                b'{"findings": "audit claims cannot be preserved from this malformed reply',
                kind='session_final_raw')
            evidence.put('task', 'sess-1-process-registered',
                b'{"phase": "registered", "protocol": "codex-handshake/v1"}',
                kind='session_runtime')
            snapshot = store.sessions_root / 'product' / 'task' / 'sess-1'
            snapshot.mkdir(parents=True, exist_ok=True)
            (snapshot / 'AGENTS.md').write_text('expert snapshot', encoding='utf-8')

            settle_exit_reviews(store, IdSequencer(), 'task', evidence=evidence)

            successor = next(work for work in (row.record for row in store.list_work_orders('task'))
                             if work.replacement_of == 'wo-review')
            self.assertEqual(successor.exit_review_for, 'wo-source')
            self.assertEqual(successor.exit_review_attempt, 10)
            self.assertEqual(successor.exit_review_delivery, 'del-1000')
            self.assertEqual(successor.status, 'pending')
            self.assertIn('new independent review', successor.replacement_reason)
            source = store.load_work_order('wo-source')
            self.assertEqual(source.record.status, 'waiting')
            self.assertEqual(source.record.waiting_for, 'exit_gate_review')
            requested = [row for row in store.list_events('task')
                         if row.get('kind') == 'expert_exit_review_protocol_recovery_requested'
                         and row.get('supersedes_review_work_order_id') == 'wo-review']
            self.assertEqual(len(requested), 1)
            self.assertEqual(requested[0]['source_delivery_id'], 'del-1000')
            original = next(row for row in store.list_deliveries_for_work_order('wo-source')
                            if row['delivery_id'] == 'del-1000')
            self.assertEqual(original['disposition'], 'review_required')


if __name__ == '__main__':
    unittest.main()
