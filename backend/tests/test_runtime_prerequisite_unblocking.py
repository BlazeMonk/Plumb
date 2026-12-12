import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from plumb.contracts.delivery import Delivery
from plumb.contracts.plan import Plan, ProposedWorkOrder
from plumb.kernel.gates import GateOutcome, PARTIAL, BLOCKED
from plumb.kernel.ids import IdSequencer
from plumb.kernel.records import Task, WorkOrder
from plumb.kernel.runtime_prerequisites import (
    RUNTIME_PREREQUISITE_WAIT, block_reason, gap_assignment_problem, gap_request_outcome,
    gap_resolver_consumers, pending_gap_requests, pending_runtime_gaps, record_gap_request,
    settle_wait,
)
from plumb.kernel.scheduling import refresh_dependencies
from plumb.kernel.store import KernelStore, Stored
from plumb.kernel.statuses import RUNNING, WAITING
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.workflow.conductor.external_input import input_brief
from plumb.workflow.conductor.gate import ACCEPTED, REJECTED, ProposalVerdict
from plumb.workflow.conductor.goal import distinct_proposals, no_action
from plumb.workflow.conductor.loop import PlanRoundResult
from plumb.workflow.conductor.repair_resolution import (
    repair_brief, repair_resolution_problem, apply_repair_resolutions,
)


class RuntimePrerequisiteGapTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = KernelStore(Repository(self.root / 'store.db'))
        self.evidence = EvidenceStore(self.root / 'evidence')
        self.ids = IdSequencer()
        self.store.create_task(Task('task', 'product', 'dynamic verification', 'authorized',
                                    'simulation_only', status=RUNNING))
        self.store.create_work_order(WorkOrder(
            'wo-dynamic', 'task', 'dynamic verification', ('verify a live semantic delta',),
            'dynamic_prober', status=RUNNING, attempts=1,
        ))
        self.evidence.put('task', 'obs-1', b'8900 listener absent', kind='runtime_observation')

    def tearDown(self):
        self.temp.cleanup()

    def _gap_snapshot(self):
        return {work_id: {'status': self.store.load_work_order(work_id).record.status,
                          'delivery_id': request['request_id']}
                for work_id, request in pending_gap_requests(self.store, 'task').items()}

    def _delivery(self, *, combine_external=False):
        gap = {
            'gap_id': '8900-api-listener', 'condition_kind': 'missing_listener',
            'target_instance_ref': 'akana-pm@192.0.2.10',
            'observed_state': 'configured but not listening on 8900',
            'criterion_ids': ['verify a live semantic delta'],
            'exit_gate_item_ids': [], 'evidence_refs': ['obs-1'],
            'suggested_owner_expert_id': 'deployment_engineer',
            'minimum_unlock_condition': 'restore the official 8900 listener or map a live same-stack route',
        }
        external = [{
            'criterion_ids': ['verify a live semantic delta'], 'exit_gate_item_ids': [],
            'reason': 'need a user-owned route', 'required_input': 'exact POST mapping',
            'evidence_refs': ['obs-1'],
        }] if combine_external else []
        return Delivery.from_dict({
            'work_order_id': 'wo-dynamic', 'status': 'partial', 'findings': [],
            'goal_coverage': [{
                'criterion_id': 'verify a live semantic delta', 'verdict': 'unmet',
                'evidence_ref': ['obs-1'], 'reason': 'route unavailable',
            }],
            'open_items': ['assigned route is not live'], 'evidence_produced': [],
            'material_dependencies': [], 'exit_gate_coverage': [], 'artifacts': [],
            'artifact_refs': [], 'external_input_requests': external,
            'runtime_prerequisite_gaps': [gap],
        })

    def test_gap_becomes_machine_wait_not_external_input(self):
        work = self.store.load_work_order('wo-dynamic').record
        stored = self.store.load_work_order('wo-dynamic')
        self.store.save_work_order(Stored(
            replace(work, research_stage='lab:environment:deployment'), stored.revision,
        ))
        work = self.store.load_work_order('wo-dynamic').record
        outcome = gap_request_outcome(
            self._delivery(), work, self.evidence, 'task', GateOutcome(PARTIAL, 'controls not complete'))
        self.assertEqual(outcome.disposition, PARTIAL)
        self.assertEqual(len(outcome.runtime_prerequisite_gaps), 1)
        self.assertIn('运行态前置缺口', outcome.reason)

        record_gap_request(self.store, self.ids, work, 'sess-1', 'del-1', outcome)
        settle_wait(self.store, self.store.load_work_order('wo-dynamic'), outcome)
        pending = pending_gap_requests(self.store, 'task')
        self.assertIn('wo-dynamic', pending)
        self.assertFalse(pending['wo-dynamic']['gaps'][0].get('user_owned'))
        projected = pending_runtime_gaps(self.store, 'task')
        self.assertEqual(projected[0]['resolution_state'], 'unassigned')
        self.assertEqual(block_reason(self.store, work),
                         self.store.load_work_order('wo-dynamic').record.wait_reason)

    def test_runtime_gap_and_external_input_are_mutually_exclusive(self):
        work = self.store.load_work_order('wo-dynamic').record
        outcome = gap_request_outcome(
            self._delivery(combine_external=True), work, self.evidence, 'task',
            GateOutcome(PARTIAL, 'controls not complete'))
        self.assertEqual(outcome.disposition, BLOCKED)
        self.assertIn('do not combine them', outcome.reason)

    def test_gate_delivery_preserves_mutual_exclusion_diagnosis(self):
        """The full gate must not mask a mutual-use diagnosis with a generic wait error."""
        from plumb.kernel.gates import gate_delivery
        from plumb.kernel.ledger import BudgetLedger

        ledger = BudgetLedger()
        outcome = gate_delivery(
            self._delivery(combine_external=True), ('verify a live semantic delta',),
            self.evidence, 'task', ledger, expected_work_order_id='wo-dynamic',
            work_order=self.store.load_work_order('wo-dynamic').record,
        )
        self.assertEqual(outcome.disposition, BLOCKED)
        self.assertIn('do not combine them', outcome.reason)

    def test_lead_can_bind_gap_to_accepted_internal_work(self):
        work = self.store.load_work_order('wo-dynamic').record
        outcome = gap_request_outcome(
            self._delivery(), work, self.evidence, 'task', GateOutcome(PARTIAL, 'partial'))
        record_gap_request(self.store, self.ids, work, 'sess-lead-1', 'del-gap', outcome)
        settle_wait(self.store, self.store.load_work_order('wo-dynamic'), outcome)

        brief = input_brief(self.store, 'task')
        self.assertTrue(any(line.startswith('runtime_prerequisite_waits:') for line in brief))
        self.assertTrue(any('gap_assignments' in line for line in brief))

        proposal = ProposedWorkOrder(
            'Diagnose and restore the official 8900 service', 'deployment_engineer', 0,
            ('diagnose or restore the same-stack 8900 service',),
            ('akana-pm@192.0.2.10',), 'research', 'environment',
            independent_reason='', depends_on=(), material_requirements=(), production_kind='analysis',
        )
        assignment = {
            'gap_id': '8900-api-listener', 'consumer_work_order_id': 'wo-dynamic',
            'work_order_index': 0,
            'reason': 'deployment_engineer owns bounded same-stack lifecycle diagnosis',
        }
        # Exercise the Lead boundary, not merely the dataclass constructor: deserialization
        # must preserve the routing rows the kernel later uses to bind the resolver.
        plan = Plan.from_dict({
            'next_work_orders': [proposal.as_dict()], 'stop_recommendation': False,
            'progress_narrative': '', 'input_assessments': [], 'input_resolutions': [],
            'repair_resolutions': [], 'gap_assignments': [assignment], 'materials_index': None,
        })
        self.assertEqual(plan.gap_assignments, (assignment,))
        verdicts = [ProposalVerdict(proposal, ACCEPTED, 'admitted')]
        self.assertEqual(gap_assignment_problem(self.store, 'task', plan, verdicts, self._gap_snapshot()), '')

        from plumb.kernel.runtime_prerequisites import apply_gap_assignments
        apply_gap_assignments(self.store, self.ids, 'task', 'lead-1', plan, verdicts, ['wo-repair'])
        self.assertEqual(pending_runtime_gaps(self.store, 'task')[0]['resolver_work_order_id'], 'wo-repair')
        self.assertEqual(pending_runtime_gaps(self.store, 'task')[0]['resolution_state'], 'assigned')

    def test_gap_assignment_cannot_mislabel_consumer(self):
        work = self.store.load_work_order('wo-dynamic').record
        outcome = gap_request_outcome(
            self._delivery(), work, self.evidence, 'task', GateOutcome(PARTIAL, 'partial'))
        record_gap_request(self.store, self.ids, work, 'sess-1', 'del-gap', outcome)
        proposal = ProposedWorkOrder('Repair 8900', 'deployment_engineer', 0,
                                     ('repair 8900',), (), 'research', 'environment')
        plan = Plan(next_work_orders=(proposal,), gap_assignments=({
            'gap_id': '8900-api-listener', 'consumer_work_order_id': 'wo-other',
            'work_order_index': 0, 'reason': 'wrong consumer'},))
        verdicts = [ProposalVerdict(proposal, ACCEPTED, 'admitted')]
        self.assertIn('consumer_work_order_id must match',
                      gap_assignment_problem(self.store, 'task', plan, verdicts, self._gap_snapshot()))

    def test_gap_assignment_exposes_referenced_proposal_rejection(self):
        work = self.store.load_work_order('wo-dynamic').record
        outcome = gap_request_outcome(
            self._delivery(), work, self.evidence, 'task', GateOutcome(PARTIAL, 'partial'))
        record_gap_request(self.store, self.ids, work, 'sess-lead-1', 'del-gap', outcome)
        settle_wait(self.store, self.store.load_work_order('wo-dynamic'), outcome)

        proposal = ProposedWorkOrder('Diagnose the 8900 service', 'deployment_engineer', 0,
                                     ('diagnose the 8900 service',), (), 'research', 'environment',
                                     rebind_dependents=('wo-dynamic',))
        plan = Plan(next_work_orders=(proposal,), gap_assignments=({
            'gap_id': '8900-api-listener', 'consumer_work_order_id': 'wo-dynamic',
            'work_order_index': 0,
            'reason': 'runtime gap must be associated through gap_assignments',
        },))
        reason = 'rebind_dependents requires an existing depends_on edge; runtime waits are not work dependencies'
        verdicts = [ProposalVerdict(proposal, REJECTED, reason)]

        problem = gap_assignment_problem(self.store, 'task', plan, verdicts, self._gap_snapshot())
        self.assertIn('next_work_orders[0] was rejected', problem)
        self.assertIn(reason, problem)

        self.assertIn('Runtime-gap resolvers are associated by gap_assignments',
                      '\n'.join(input_brief(self.store, 'task')))

    def test_active_resolver_is_not_duplicated(self):
        # Simulate a materialized active resolver and ensure another assignment is rejected.
        consumer = self.store.load_work_order('wo-dynamic')
        self.store.save_work_order(Stored(replace(consumer.record, status=WAITING,
            waiting_for=RUNTIME_PREREQUISITE_WAIT), consumer.revision))
        self.store.create_work_order(WorkOrder(
            'wo-repair', 'task', 'repair 8900', ('repair 8900',), 'deployment_engineer',
            status='paused',
        ))
        self.store.append_event('evt-1', {
            'kind': 'runtime_prerequisite_gap_recorded', 'task_id': 'task',
            'work_order_id': 'wo-dynamic', 'session_id': 'sess-1', 'attempt': 1,
            'request_id': 'del-1', 'reason': 'runtime gap', 'gaps': [{
                'gap_id': '8900-api-listener', 'condition_kind': 'missing_listener',
                'target_instance_ref': 'akana-pm', 'observed_state': 'no listener',
                'criterion_ids': ['verify a live semantic delta'], 'exit_gate_item_ids': [],
                'evidence_refs': ['obs-1'], 'suggested_owner_expert_id': 'deployment_engineer',
                'minimum_unlock_condition': 'official lifecycle input',
            }], 'simulation': True,
        })
        self.store.append_event('evt-2', {
            'kind': 'runtime_prerequisite_gap_assigned', 'task_id': 'task',
            'lead_session_id': 'lead-1', 'gap_id': '8900-api-listener',
            'consumer_work_order_id': 'wo-dynamic', 'resolver_work_order_id': 'wo-repair',
            'reason': 'repair 8900', 'simulation': True,
        })
        proposal = ProposedWorkOrder('Duplicate repair', 'deployment_engineer', 0,
                                     ('repair 8900',), (), 'research', 'environment')
        plan = Plan(next_work_orders=(proposal,), gap_assignments=({
            'gap_id': '8900-api-listener', 'consumer_work_order_id': 'wo-dynamic',
            'work_order_index': 0, 'reason': 'same purpose'},))
        verdicts = [ProposalVerdict(proposal, ACCEPTED, 'admitted')]
        self.assertIn('active resolver', gap_assignment_problem(self.store, 'task', plan, verdicts, self._gap_snapshot()))

    def test_valid_runtime_gap_resolver_is_not_duplicate_of_waiting_consumer(self):
        work = self.store.load_work_order('wo-dynamic').record
        stored = self.store.load_work_order('wo-dynamic')
        self.assertEqual(stored.record.status, RUNNING)
        self.store.save_work_order(Stored(
            replace(work, expert_id='deployment_engineer', operation='research',
                    research_stage='lab:environment:deployment'),
            stored.revision,
        ))
        work = self.store.load_work_order('wo-dynamic').record
        outcome = gap_request_outcome(
            self._delivery(), work, self.evidence, 'task', GateOutcome(PARTIAL, 'partial'))
        record_gap_request(self.store, self.ids, work, 'sess-1', 'del-gap', outcome)
        settle_wait(self.store, self.store.load_work_order('wo-dynamic'), outcome)

        # This is intentionally in the same expert/purpose/operation and has no narrow target,
        # matching the actual blocked-environment pattern. It is still a different obligation:
        # it resolves the gap that keeps wo-dynamic waiting.
        proposal = ProposedWorkOrder(
            'Diagnose and repair the same-stack runtime', 'deployment_engineer', 0,
            ('diagnose and repair the same-stack runtime',), (), 'research', 'environment')
        plan = Plan(next_work_orders=(proposal,), gap_assignments=({
            'gap_id': '8900-api-listener', 'consumer_work_order_id': 'wo-dynamic',
            'work_order_index': 0, 'reason': 'bounded runtime-gap resolver',
        },))
        verdicts = [ProposalVerdict(proposal, ACCEPTED, 'admitted')]
        relations = gap_resolver_consumers(self.store, 'task', plan, verdicts)
        self.assertEqual(relations, {0: {'wo-dynamic'}})
        self.assertEqual(
            distinct_proposals(self.store, 'task', verdicts, resolver_consumers=relations),
            verdicts,
        )

        # Without the validated runtime-gap relationship, the matching consumer remains active
        # and prevents a semantically indistinct blanket proposal.
        without_relation = distinct_proposals(self.store, 'task', verdicts)
        self.assertNotEqual(without_relation, verdicts)
        self.assertIn('Active work already covers this expert, purpose and targets',
                      without_relation[0].reason)

    def test_accepted_repair_can_requeue_runtime_wait(self):
        work = self.store.load_work_order('wo-dynamic').record
        outcome = gap_request_outcome(
            self._delivery(), work, self.evidence, 'task', GateOutcome(PARTIAL, 'partial'))
        record_gap_request(self.store, self.ids, work, 'sess-1', 'del-gap', outcome)
        settle_wait(self.store, self.store.load_work_order('wo-dynamic'), outcome)

        # The accepted repair and its independent review must be newer facts than the gap.
        self.store.create_work_order(WorkOrder(
            'wo-repair', 'task', 'diagnose 8900', ('diagnose 8900',),
            'deployment_engineer', status='completed', attempts=1,
        ))
        self.store.append_delivery('del-1000', {
            'delivery_id': 'del-1000', 'work_order_id': 'wo-repair', 'attempt': 1,
            'disposition': 'accepted', 'reason': 'diagnosis accepted',
            'source_delivery_id': 'del-1000', 'review_work_order_id': 'wo-review',
            'review_delivery_id': 'del-1001', 'output': {}, 'artifacts': [],
        })
        self.store.append_event(self.ids.mint('evt'), {
            'kind': 'expert_exit_review_settled', 'task_id': 'task',
            'work_order_id': 'wo-repair', 'attempt': 1,
            'review_work_order_id': 'wo-review', 'review_delivery_id': 'del-1001',
            'source_delivery_id': 'del-1000', 'accepted': True,
        })

        brief, policy = repair_brief(self.store, 'task')
        self.assertIn('wo-repair', brief)
        self.assertIn('accepted_candidates', brief)
        resolution = {
            'work_order_id': 'wo-dynamic', 'request_id': 'del-gap',
            'repair_work_order_id': 'wo-repair', 'repair_delivery_id': 'del-1000',
            'reason': 'accepted diagnosis supplies a changed runtime fact to recheck',
        }
        results = {
            'wo-dynamic': {'status': 'waiting', 'delivery_id': 'del-gap'},
            'wo-repair': {'status': 'completed', 'delivery_id': 'del-1000'},
        }
        plan = Plan(repair_resolutions=(resolution,))
        self.assertEqual(repair_resolution_problem(
            self.store, 'task', plan, results), '', brief + ' ' + policy)
        apply_repair_resolutions(self.store, self.ids, 'task', 'lead-2', plan)
        self.assertEqual(self.store.load_work_order('wo-dynamic').record.status, 'pending')
        self.assertEqual(self.store.load_work_order('wo-dynamic').record.waiting_for, '')
        self.assertEqual(pending_gap_requests(self.store, 'task'), {})
        self.assertEqual(pending_runtime_gaps(self.store, 'task'), [])

    def test_accepted_internal_advice_migrates_legacy_runtime_external_wait(self):
        work = self.store.load_work_order('wo-dynamic').record
        stored = self.store.load_work_order('wo-dynamic')
        self.store.save_work_order(Stored(
            replace(work, status='waiting', waiting_for='external_input'), stored.revision))
        self.store.append_decision('op-1', {
            'by': 'operator', 'task_id': 'task', 'disposition': 'note',
            'note': ('The missing runtime is an authorized internal repair condition, not an '
                     'operator-only input. Reuse deployment_engineer for bounded recovery.'),
            'audience': 'lead', 'input_id': 'op-1', 'input_status': 'queued',
        })
        self.store.append_event('evt-assessment', {
            'kind': 'plan', 'task_id': 'task',
            'input_assessments': [{
                'input_id': 'op-1', 'disposition': 'accepted', 'reason': 'internal repair',
                'next_step': 'route deployment_engineer',
            }],
        })
        self.store.append_event('evt-legacy', {
            'kind': 'external_input_requested', 'task_id': 'task',
            'work_order_id': 'wo-dynamic', 'session_id': 'sess-legacy', 'attempt': 1,
            'request_id': 'del-legacy', 'reason': 'configured 8900 service is absent',
            'existing_input_ids': ['op-1'], 'requests': [{
                'criterion_ids': ['verify a live semantic delta'], 'exit_gate_item_ids': [],
                'reason': 'configured 8900 service is absent and candidate routes are not live',
                'required_input': 'restore the same-stack official service or live routes',
                'evidence_refs': ['obs-1'],
            }],
        })

        request = pending_gap_requests(self.store, 'task')['wo-dynamic']
        self.assertTrue(request.get('legacy_external_input'))
        projected = pending_runtime_gaps(self.store, 'task')
        self.assertEqual(projected[0]['condition_kind'], 'missing_listener')
        self.assertEqual(projected[0]['suggested_owner_expert_id'], 'deployment_engineer')
        self.assertTrue(any(line.startswith('runtime_prerequisite_waits:')
                            for line in input_brief(self.store, 'task')))
        refresh_dependencies(self.store, 'task')
        self.assertEqual(self.store.load_work_order('wo-dynamic').record.waiting_for,
                         RUNTIME_PREREQUISITE_WAIT)

        proposal = ProposedWorkOrder('Bounded same-stack recovery', 'deployment_engineer', 0,
                                     ('diagnose the missing 8900 service',), (), 'research',
                                     'environment')
        plan = Plan(next_work_orders=(proposal,), gap_assignments=({
            'gap_id': projected[0]['gap_id'], 'consumer_work_order_id': 'wo-dynamic',
            'work_order_index': 0, 'reason': 'legacy runtime gap reclassified by accepted advice',
        },))
        verdicts = [ProposalVerdict(proposal, ACCEPTED, 'admitted')]
        self.assertEqual(gap_assignment_problem(self.store, 'task', plan, verdicts, self._gap_snapshot()), '')

    def test_legacy_owner_secret_wait_is_not_migrated(self):
        work = self.store.load_work_order('wo-dynamic').record
        stored = self.store.load_work_order('wo-dynamic')
        self.store.save_work_order(Stored(
            replace(work, status='waiting', waiting_for='external_input'), stored.revision))
        self.store.append_decision('op-2', {
            'by': 'operator', 'task_id': 'task', 'disposition': 'note',
            'note': 'Provide the user-owned license key when available.',
            'audience': 'lead', 'input_id': 'op-2', 'input_status': 'queued',
        })
        self.store.append_event('evt-assessment-owner', {
            'kind': 'plan', 'task_id': 'task',
            'input_assessments': [{
                'input_id': 'op-2', 'disposition': 'accepted', 'reason': 'owner material',
                'next_step': 'wait',
            }],
        })
        self.store.append_event('evt-legacy-owner', {
            'kind': 'external_input_requested', 'task_id': 'task',
            'work_order_id': 'wo-dynamic', 'session_id': 'sess-legacy', 'attempt': 1,
            'request_id': 'del-owner', 'reason': 'license key unavailable',
            'existing_input_ids': ['op-2'], 'requests': [{
                'criterion_ids': ['verify a live semantic delta'], 'exit_gate_item_ids': [],
                'reason': 'license key is unavailable', 'required_input': 'user license key',
                'evidence_refs': ['obs-1'],
            }],
        })
        self.assertNotIn('wo-dynamic', pending_gap_requests(self.store, 'task'))
        self.assertEqual(pending_runtime_gaps(self.store, 'task'), [])


    def test_first_lead_no_action_demands_routing_and_repeat_no_action_blocks(self):
        work = self.store.load_work_order('wo-dynamic').record
        outcome = gap_request_outcome(
            self._delivery(), work, self.evidence, 'task', GateOutcome(PARTIAL, 'partial'))
        record_gap_request(self.store, self.ids, work, 'sess-1', 'del-gap', outcome)
        settle_wait(self.store, self.store.load_work_order('wo-dynamic'), outcome)
        refresh_dependencies(self.store, 'task')
        self.assertEqual(self.store.load_work_order('wo-dynamic').record.waiting_for,
                         RUNTIME_PREREQUISITE_WAIT)

        no_action(self.store, self.ids, 'task', PlanRoundResult(''))
        self.assertEqual(self.store.load_task('task').record.status, RUNNING)
        event = [row for row in self.store.list_events('task')
                 if row['kind'] == 'goal_no_action'][-1]
        self.assertIn('must assign each unassigned runtime prerequisite gap', event['reason'])

        no_action(self.store, self.ids, 'task', PlanRoundResult(''))
        self.assertEqual(self.store.load_task('task').record.status, BLOCKED)
        self.assertIn('repeatedly failed to route an actionable runtime prerequisite gap',
                      self.store.list_events('task')[-1]['reason'])


if __name__ == '__main__':
    unittest.main()
