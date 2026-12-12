"""Debug-task finalization must honor explicit replacement work orders."""

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

from plumb.kernel import statuses
from plumb.kernel.delivery_identity import normalize_delivery_output, session_contract
from plumb.kernel.exit_review import _review_order, settle_exit_reviews
from plumb.kernel.ids import IdSequencer
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.store import KernelStore
from plumb.persistence.repository import Repository
from plumb.service.debug_expert import REPAIR_ACCEPTANCE, _finish_task, _work


class DebugExpertFinalizationTest(unittest.TestCase):
    TASK_ID = 'task-debug-final'
    MAIN_ID = 'wo-main'

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.store = KernelStore(Repository(Path(self._directory.name) / 'store.db'))
        self.service = SimpleNamespace(_store=self.store)
        self.store.create_task(Task(
            self.TASK_ID, 'product', 'debug goal', 'authorized scope', 'simulation',
            status=statuses.RUNNING))

    def _work(self, work_id, *, status, replacement_of=''):
        return WorkOrder(
            work_id, self.TASK_ID, 'work goal', ('accepted result',), 'expert',
            status=status, operation='research', replacement_of=replacement_of,
        )

    def test_replaced_blocked_review_does_not_block_completed_run(self):
        self.store.create_work_order(self._work(self.MAIN_ID, status=statuses.COMPLETED))
        self.store.create_work_order(
            self._work('wo-review-blocked', status=statuses.BLOCKED, replacement_of=self.MAIN_ID))
        self.store.create_work_order(
            self._work('wo-review-retry', status=statuses.COMPLETED,
                       replacement_of='wo-review-blocked'))

        _finish_task(self.service, self.TASK_ID)

        self.assertEqual(self.store.load_task(self.TASK_ID).record.status, statuses.COMPLETED)

    def test_unfinished_replacement_keeps_task_running(self):
        self.store.create_work_order(self._work(self.MAIN_ID, status=statuses.COMPLETED))
        self.store.create_work_order(
            self._work('wo-review-blocked', status=statuses.BLOCKED, replacement_of=self.MAIN_ID))
        self.store.create_work_order(
            self._work('wo-review-retry', status=statuses.PENDING,
                       replacement_of='wo-review-blocked'))

        _finish_task(self.service, self.TASK_ID)

        self.assertEqual(self.store.load_task(self.TASK_ID).record.status, statuses.RUNNING)

    def test_blocked_work_without_replacement_marks_task_blocked(self):
        self.store.create_work_order(self._work(self.MAIN_ID, status=statuses.BLOCKED))

        _finish_task(self.service, self.TASK_ID)

        self.assertEqual(self.store.load_task(self.TASK_ID).record.status, statuses.BLOCKED)


class DebugExpertContractAuditTest(unittest.TestCase):
    """Ad-hoc debug runs must freeze and settle a real delivery/audit contract."""

    TASK_ID = 'task-debug-contract-settlement'

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.store = KernelStore(Repository(Path(self._directory.name) / 'store.db'))
        self.ids = IdSequencer()
        self.store.create_task(Task(
            self.TASK_ID, 'product', 'debug goal', 'authorized scope', 'simulation',
            status=statuses.RUNNING))

    REPAIR_SOURCE = {
        'schema': 'delivery-repair-source/v1',
        'mode': 'byte-identical',
        'artifacts': [{'relative_path': 'analysis_report.md',
                       'source_artifact_ref': 'input-source-report'}],
    }

    def _debug_work(self, prompt, *, delivery_repair=False, source_context=None):
        service = SimpleNamespace(_ids=IdSequencer())
        authorization = SimpleNamespace(task_id=self.TASK_ID, read_roots=())
        return _work(service, authorization, prompt, 'deployment_engineer', (), source_context,
                    assigned_baselines=(), delivery_repair=delivery_repair)

    def test_normal_debug_prompt_is_frozen_and_survives_audit_settlement(self):
        prompt = 'validate the isolated expert work'
        work = self._debug_work(prompt)
        contract = session_contract(work)

        self.assertEqual(work.acceptance, (prompt,))
        self.assertEqual(contract['delivery_contract_version'], 3)
        self.assertEqual(contract['acceptance_items'], ({'id': 'c1', 'text': prompt},))

        source = replace(work, status=statuses.WAITING,
                         waiting_for='exit_gate_review', attempts=1)
        source_session_id = 'sess-debug-source'
        self.store.create_work_order(source)
        self.store.create_session(Session(
            source_session_id, source.work_order_id, self.TASK_ID, 'expert',
            status=statuses.SESSION_FINISHED,
            delivery_contract_version=contract['delivery_contract_version'],
            acceptance_items=contract['acceptance_items'],
            logical_delivery_id=source_session_id, delivery_round=1))
        source_output = normalize_delivery_output({
            'work_order_id': source.work_order_id,
            'goal_coverage': [{'criterion_id': 'c1', 'verdict': 'met',
                               'evidence_ref': [], 'reason': 'debug work completed'}],
            'exit_gate_coverage': [],
        }, source, self.store.load_session(source_session_id).record)
        self.store.append_delivery('del-1', {
            'delivery_id': 'del-1', 'work_order_id': source.work_order_id,
            'session_id': source_session_id, 'attempt': 1,
            'disposition': 'review_required', 'reason': 'Mechanical checks passed.',
            'output': source_output,
            'delivery_contract_version': contract['delivery_contract_version'],
            'acceptance_items': list(contract['acceptance_items']),
        })

        self.ids.seed('wo', int(source.work_order_id.removeprefix('wo-')))
        review = _review_order(self.ids, source, source_session_id,
                               'del-1', source_output, [], store=self.store)
        self.assertEqual(review.acceptance, (prompt,))
        self.store.create_work_order(replace(review, status=statuses.COMPLETED))
        review_contract = session_contract(review)
        review_session_id = 'sess-debug-review'
        self.store.create_session(Session(
            review_session_id, review.work_order_id, self.TASK_ID, 'expert',
            status=statuses.SESSION_FINISHED,
            delivery_contract_version=review_contract['delivery_contract_version'],
            acceptance_items=review_contract['acceptance_items'],
            logical_delivery_id=review_session_id, delivery_round=1))
        review_output = normalize_delivery_output({
            'work_order_id': review.work_order_id,
            'goal_coverage': [{'criterion_id': 'c1', 'verdict': 'met',
                               'evidence_ref': [], 'reason': 'all requirements met'}],
            'exit_gate_coverage': [],
        }, review, self.store.load_session(review_session_id).record)
        self.store.append_delivery('del-2', {
            'delivery_id': 'del-2', 'work_order_id': review.work_order_id,
            'session_id': review_session_id, 'attempt': review.attempts,
            'disposition': 'accepted', 'reason': 'Independent audit accepted.',
            'output': review_output,
            'delivery_contract_version': review_contract['delivery_contract_version'],
            'acceptance_items': list(review_contract['acceptance_items']),
        })

        self.ids.seed('del', 2)
        settle_exit_reviews(self.store, self.ids, self.TASK_ID)

        self.assertEqual(self.store.load_work_order(source.work_order_id).record.status,
                         statuses.COMPLETED)
        settled = [row for row in self.store.list_events(self.TASK_ID)
                   if row.get('kind') == 'expert_exit_review_settled'
                   and row.get('review_work_order_id') == review.work_order_id]
        self.assertEqual(len(settled), 1)
        self.assertTrue(settled[0]['accepted'])
        self.assertNotIn('no frozen acceptance_items', settled[0]['reason'])

    def test_goal_coverage_rejects_identifiers_outside_frozen_contract(self):
        prompt = 'validate the isolated expert work'
        work = self._debug_work(prompt)
        contract = session_contract(work)
        session = Session(
            'sess-debug-negative', work.work_order_id, self.TASK_ID, 'expert',
            status=statuses.SESSION_FINISHED,
            delivery_contract_version=contract['delivery_contract_version'],
            acceptance_items=contract['acceptance_items'], delivery_round=1)
        for coverage in (
                [{'criterion_id': 'c2', 'verdict': 'met', 'evidence_ref': [],
                  'reason': 'unknown criterion'}],
                [{'criterion_id': 'c1', 'verdict': 'met', 'evidence_ref': [],
                  'reason': 'duplicate one'},
                 {'criterion_id': 'c1', 'verdict': 'met', 'evidence_ref': [],
                  'reason': 'duplicate two'}]):
            with self.assertRaises(ValueError):
                normalize_delivery_output({
                    'work_order_id': work.work_order_id,
                    'goal_coverage': coverage,
                    'exit_gate_coverage': [],
                }, work, session)

    def test_normal_debug_prompt_and_goal_can_be_the_same_audit_text(self):
        prompt = 'validate the isolated expert work'
        work = self._debug_work(prompt)

        self.assertEqual(work.goal, prompt)
        self.assertEqual(work.acceptance, (prompt,))

    def test_delivery_repair_acceptance_remains_the_frozen_bounded_contract(self):
        work = self._debug_work(
            'repair the host-fixed delivery', delivery_repair=True,
            source_context={'repair_source_snapshot': self.REPAIR_SOURCE})

        self.assertEqual(work.acceptance, REPAIR_ACCEPTANCE)
        self.assertEqual(work.artifact_contract['delivery_repair_source'],
                         self.REPAIR_SOURCE)
        contract = session_contract(work)
        self.assertEqual([row['id'] for row in contract['acceptance_items']],
                         ['c1', 'c2', 'c3'])
        self.assertEqual([row['text'] for row in contract['acceptance_items']],
                         list(REPAIR_ACCEPTANCE))

    def test_delivery_repair_cannot_be_created_without_a_host_source_snapshot(self):
        with self.assertRaisesRegex(ValueError, 'no host source snapshot'):
            self._debug_work('repair without source context', delivery_repair=True)

    def test_empty_legacy_contract_is_not_auto_repaired_by_current_debug_prompt(self):
        prompt = 'current debug instruction'
        legacy = WorkOrder('wo-legacy-empty', self.TASK_ID, 'legacy goal', (), 'expert',
                           operation='research')
        contract = session_contract(legacy)

        self.assertEqual(contract['acceptance_items'], ())
        self.assertNotEqual(prompt, legacy.goal)

if __name__ == '__main__':
    unittest.main()
