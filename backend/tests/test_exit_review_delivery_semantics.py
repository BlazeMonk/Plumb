"""Exit reviews must end in a Delivery rather than an interim report."""

import tempfile
import unittest
from pathlib import Path

from plumb.contracts.delivery import Delivery
from plumb.contracts.plan import PLAN_OUTPUT_SCHEMA
from plumb.kernel.exit_review import _review_order
from plumb.kernel.gates import ACCEPTED, REVIEW_REQUIRED, gate_delivery
from plumb.kernel.ids import IdSequencer
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.statuses import RUNNING, SESSION_RUNNING
from plumb.kernel.store import KernelStore
from plumb.kernel.session_prompt import _exit_directive
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.workflow.conductor.supervision import supervise_active


class _Clock:
    def now(self):
        return 100.0


class _Kernel:
    _clock = _Clock()


class _Conductor:
    def __init__(self, store):
        self._store = store
        self._kernel = _Kernel()
        self._supervision_last = {}
        self._supervision_interval_s = 0.0
        self._ids = IdSequencer()


class ExitReviewDeliverySemanticsTest(unittest.TestCase):
    def test_exit_review_prompt_requires_same_turn_delivery(self):
        review = WorkOrder(
            'wo-review', 'task', 'independent review', (), 'extractor',
            status=RUNNING, exit_review_for='wo-source', exit_review_attempt=1,
        )
        directive = _exit_directive(review)
        self.assertIn('must end with one complete, schema-valid Delivery', directive)
        self.assertIn('phase report is control narration', directive)
        self.assertIn('instead of stopping without output', directive)

    def test_ordinary_exit_review_prompt_is_target_level_and_lightweight(self):
        source = WorkOrder(
            'wo-source', 'task', 'restore the delivered tree', ('c1',), 'extractor',
            operation='research', inputs=('ev-1',), artifact_contract={'required_paths': []},
        )
        review = _review_order(
            IdSequencer(), source, 'sess-source', 'del-source',
            {'goal_coverage': []}, [{'artifact_ref': 'sess-source-artifact-1', 'evidence_refs': []}],
        )
        self.assertIn('目标级/业务级做轻量粗核', review.goal)
        self.assertIn('核心目标是否兑现', review.goal)
        self.assertIn('不要展开成逐文件或逐单元重审', review.goal)
        self.assertIn('次要、长尾或超出当前合同的问题写到open_items', review.goal)
        self.assertIn('不要因缺少逐单元成功台账、逐文件映射或普通汇总数而单独推翻结果', review.goal)
        self.assertIn('先判断业务目标是否已兑现', review.goal)
        self.assertNotIn('逐项检查已交文件', review.goal)
        self.assertNotIn('缺证据或无权核实的项必须unmet/unresolved', review.goal)

        directive = _exit_directive(review)
        self.assertIn('goal-level coarse audit', directive)
        self.assertIn('Do not re-enumerate source trees, units, files or rows', directive)
        self.assertIn('A summary count is sufficient', directive)
        self.assertIn('do not turn them into a rejection by themselves', directive)

    def test_lead_contract_encourages_goal_level_acceptance(self):
        description = PLAN_OUTPUT_SCHEMA['properties']['next_work_orders']['items']['anyOf'][0]['properties'][
            'acceptance']['description']
        from plumb.workflow.conductor.lead_taskpack import _PLAN_CONTRACT_LINES
        contract = '\n'.join(_PLAN_CONTRACT_LINES)
        self.assertIn('goal-level', description)
        self.assertIn('per-unit ledgers', description)
        self.assertIn('goal-level criteria', contract)
        self.assertIn('port_planner_view', contract)

    def test_valid_conditional_not_applicable_passes_exit_audit(self):
        audit_gate = {
            'id': 'gate-audit', 'items': (
                {'id': 'g9', 'assert': 'Check the optional runtime precondition.',
                 'check_kind': 'manual', 'applicability': 'conditional'},
            ),
        }
        work = WorkOrder(
            'wo-review', 'task', 'independent review', ('c1',), 'fixture',
            operation='research', inputs=('ev-1',),
            exit_review_for='wo-source', exit_review_attempt=1,
            expert_exit_gate=audit_gate,
        )
        delivery = Delivery.from_dict({
            'work_order_id': 'wo-review', 'status': 'complete', 'findings': [],
            'goal_coverage': [
                {'criterion_id': 'c1', 'verdict': 'met', 'evidence_ref': ['ev-1'],
                 'reason': 'Submitted criterion checked.'}
            ],
            'open_items': [], 'evidence_produced': [],
            'material_dependencies': [],
            'exit_gate_coverage': [
                {'gate_id': 'gate-audit', 'item_id': 'g9', 'verdict': 'not_applicable',
                 'reason': 'The conditional runtime precondition is absent.',
                 'evidence_refs': ['ev-1'], 'artifact_paths': []}
            ],
            'artifacts': [], 'artifact_refs': [],
            'external_input_requests': [], 'runtime_prerequisite_gaps': [],
        })

        with tempfile.TemporaryDirectory() as directory:
            evidence = EvidenceStore(Path(directory) / 'evidence')
            evidence.put('task', 'ev-1', b'assigned evidence', kind='text')
            outcome = gate_delivery(
                delivery, work.acceptance, evidence, 'task', object(),
                expected_work_order_id=work.work_order_id, work_order=work,
            )

        self.assertEqual(outcome.disposition, ACCEPTED)
        self.assertEqual(outcome.checks[0]['verdict'], 'not_applicable')
        self.assertTrue(outcome.audit_complete)

    def test_valid_conditional_not_applicable_author_delivery_requires_review(self):
        gate = {
            'id': 'gate-author', 'items': (
                {'id': 'g9', 'assert': 'Check the optional runtime precondition.',
                 'check_kind': 'manual', 'applicability': 'conditional'},
            ),
        }
        work = WorkOrder(
            'wo-author', 'task', 'restore code', ('c1',), 'fixture',
            operation='research', inputs=('ev-1',), expert_exit_gate=gate,
        )
        delivery = Delivery.from_dict({
            'work_order_id': 'wo-author', 'status': 'complete', 'findings': [],
            'goal_coverage': [
                {'criterion_id': 'c1', 'verdict': 'met', 'evidence_ref': ['ev-1'],
                 'reason': 'Restoration checked.'}
            ],
            'open_items': [], 'evidence_produced': [],
            'material_dependencies': [],
            'exit_gate_coverage': [
                {'gate_id': 'gate-author', 'item_id': 'g9', 'verdict': 'not_applicable',
                 'reason': 'The conditional runtime precondition is absent.',
                 'evidence_refs': ['ev-1'], 'artifact_paths': []}
            ],
            'artifacts': [], 'artifact_refs': [],
            'external_input_requests': [], 'runtime_prerequisite_gaps': [],
        })

        with tempfile.TemporaryDirectory() as directory:
            evidence = EvidenceStore(Path(directory) / 'evidence')
            evidence.put('task', 'ev-1', b'assigned evidence', kind='text')
            outcome = gate_delivery(
                delivery, work.acceptance, evidence, 'task', object(),
                expected_work_order_id=work.work_order_id, work_order=work,
            )

        self.assertEqual(outcome.disposition, REVIEW_REQUIRED)
        g9 = next(row for row in outcome.checks if row['item_id'] == 'g9')
        # check_exit_gate normalizes a valid conditional not_applicable row to a passing MET
        # gate row before the author-side failure aggregate.
        self.assertEqual(g9['verdict'], 'met')

    def test_no_chain_fast_path_gate_requires_no_independent_review(self):
        gate = {
            'id': 'gate-final-fast', 'items': (
                {'id': 'g0', 'assert': 'No-chain fast path is complete.',
                 'check_kind': 'schema', 'semantic_review_required': False},
                {'id': 'g1', 'assert': 'Full output is required only when a chain exists.',
                 'check_kind': 'schema', 'semantic_review_required': False,
                 'applicability': 'conditional'},
                {'id': 'g2', 'assert': 'Full-chain semantics require independent review.',
                 'check_kind': 'manual', 'semantic_review_required': 'met_only',
                 'applicability': 'conditional'},
            ),
        }
        work = WorkOrder(
            'wo-author', 'task', 'close a no-chain result', ('c1',), 'fixture',
            operation='research', inputs=('ev-1',), expert_exit_gate=gate,
        )
        delivery = Delivery.from_dict({
            'work_order_id': 'wo-author', 'status': 'complete', 'findings': [],
            'goal_coverage': [
                {'criterion_id': 'c1', 'verdict': 'met', 'evidence_ref': ['ev-1'],
                 'reason': 'The no-chain fast path closed the result.'}
            ],
            'open_items': [], 'evidence_produced': [],
            'material_dependencies': [],
            'exit_gate_coverage': [
                {'gate_id': 'gate-final-fast', 'item_id': 'g0', 'verdict': 'met',
                 'reason': 'No accepted chain exists.', 'evidence_refs': ['ev-1'],
                 'artifact_paths': []},
                {'gate_id': 'gate-final-fast', 'item_id': 'g1', 'verdict': 'not_applicable',
                 'reason': 'No accepted chain exists.', 'evidence_refs': ['ev-1'],
                 'artifact_paths': []},
                {'gate_id': 'gate-final-fast', 'item_id': 'g2', 'verdict': 'not_applicable',
                 'reason': 'No accepted chain exists.', 'evidence_refs': ['ev-1'],
                 'artifact_paths': []},
            ],
            'artifacts': [], 'artifact_refs': [],
            'external_input_requests': [], 'runtime_prerequisite_gaps': [],
        })

        with tempfile.TemporaryDirectory() as directory:
            evidence = EvidenceStore(Path(directory) / 'evidence')
            evidence.put('task', 'ev-1', b'assigned evidence', kind='text')
            outcome = gate_delivery(
                delivery, work.acceptance, evidence, 'task', object(),
                expected_work_order_id=work.work_order_id, work_order=work,
            )

        self.assertEqual(outcome.disposition, ACCEPTED)
        self.assertFalse(any(row['semantic_review_required'] for row in outcome.checks))

    def test_present_final_chain_item_still_requires_independent_review(self):
        gate = {
            'id': 'gate-final-full', 'items': (
                {'id': 'g1', 'assert': 'Full output is required when a chain exists.',
                 'check_kind': 'schema', 'semantic_review_required': True,
                 'applicability': 'conditional'},
            ),
        }
        work = WorkOrder(
            'wo-author', 'task', 'close a full chain result', ('c1',), 'fixture',
            operation='research', inputs=('ev-1',), expert_exit_gate=gate,
        )
        delivery = Delivery.from_dict({
            'work_order_id': 'wo-author', 'status': 'complete', 'findings': [],
            'goal_coverage': [
                {'criterion_id': 'c1', 'verdict': 'met', 'evidence_ref': ['ev-1'],
                 'reason': 'The accepted chain was consumed.'}
            ],
            'open_items': [], 'evidence_produced': [],
            'material_dependencies': [],
            'exit_gate_coverage': [
                {'gate_id': 'gate-final-full', 'item_id': 'g1', 'verdict': 'met',
                 'reason': 'An accepted chain exists.', 'evidence_refs': ['ev-1'],
                 'artifact_paths': []},
            ],
            'artifacts': [], 'artifact_refs': [],
            'external_input_requests': [], 'runtime_prerequisite_gaps': [],
        })

        with tempfile.TemporaryDirectory() as directory:
            evidence = EvidenceStore(Path(directory) / 'evidence')
            evidence.put('task', 'ev-1', b'assigned evidence', kind='text')
            outcome = gate_delivery(
                delivery, work.acceptance, evidence, 'task', object(),
                expected_work_order_id=work.work_order_id, work_order=work,
            )

        self.assertEqual(outcome.disposition, REVIEW_REQUIRED)
        self.assertTrue(any(row['semantic_review_required'] for row in outcome.checks))

    def test_live_supervision_does_not_inject_phase_reports(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            store.create_task(Task('task', 'product', 'goal', 'authorized', 'simulation_only',
                                   status=RUNNING))
            store.create_work_order(WorkOrder('wo-source', 'task', 'source work', (), 'extractor'))
            store.create_work_order(WorkOrder(
                'wo-review', 'task', 'review work', (), 'extractor', exit_review_for='wo-source'))
            store.create_session(Session('source-sess', 'wo-source', 'task', 'expert',
                                         status=SESSION_RUNNING))
            store.create_session(Session('review-sess', 'wo-review', 'task', 'expert',
                                         status=SESSION_RUNNING))

            conductor = _Conductor(store)
            supervise_active(conductor, 'task')
            self.assertEqual(store._repo.list_collection('supervision_requests'), [])

            # The no-steering behavior is not based on a chance timestamp interval.
            conductor._supervision_last['review-sess'] = 200.0
            supervise_active(conductor, 'task')
            self.assertEqual(store._repo.list_collection('supervision_requests'), [])


if __name__ == '__main__':
    unittest.main()
