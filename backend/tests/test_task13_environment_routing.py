"""Preserve observation identity and route only acyclic, current repair relations."""

from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from plumb.contracts.environment import COLLECTION as ENVIRONMENTS
from plumb.contracts.plan import Plan, ProposedWorkOrder
from plumb.kernel.environment_repair import _create_route
from plumb.kernel.environment_responsibility import (
    apply_responsibilities, instance_choices, resolve_instance_reference, responsibility_problems,
)
from plumb.kernel.ids import IdSequencer
from plumb.kernel.records import Task, WorkOrder
from plumb.kernel.research_contract import bind
from plumb.kernel.runtime_prerequisites import (
    ASSIGNED, RECORDED, apply_gap_assignments, gap_assignment_problems, gap_routing_view,
)
from plumb.kernel.store import KernelStore, Stored
from plumb.persistence.environment_state import initialize
from plumb.persistence.repository import Repository
from plumb.workflow.conductor.gate import ProposalVerdict


class Task13EnvironmentRoutingTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = KernelStore(Repository(Path(directory.name) / 'store.db'))
        self.ids = IdSequencer()
        task = Task('task', 'product', 'Research', '/product', 'simulation_only', status='running')
        self.store.create_task(task)
        bind(self.store, task, 0.0)
        self.store._repo.save('task_capabilities', 'task', {
            'node': {'node_id': 'node', 'host': 'authorized.test', 'port': 22, 'allow_setup': True},
        }, 0)
        initialize(self.store, self.ids, 'task')

    def _probe(self, reference, receipt, *, selector=None, result=None, call=None):
        result = {'status': 'succeeded', 'evidence_ids': [receipt, reference],
            'host_observation_id': reference, 'canonical_evidence_id': receipt,
            'operation_id': 'operation-' + reference, 'material_generation': 0,
            'cleanup_confirmed': True, 'readiness': {'checks': [{'kind': 'service',
                'details': {'container_id': 'container', 'started_at': '2026-12-10'}}]}, **(result or {})}
        self.store._repo.save('host_tool_calls', reference, {
            'task_id': 'task', 'name': 'plumb_lab_verify', 'status': 'finished',
            'remote_call_started': True, 'invoked_at': 1.0,
            'arguments': {'spec': selector or {'kind': 'container', 'name': reference}},
            'result': result, **(call or {}),
        }, 0)
        self.store.append_event(self.ids.mint('evt'), {
            'kind': 'host_tool', 'task_id': 'task', 'tool': 'plumb_lab_verify', 'evidence_id': reference,
        })

    def _work(self, identifier, *, depends_on=(), status='waiting'):
        self.store.create_work_order(WorkOrder(
            identifier, 'task', 'Restore the observed instance', ('Observe the repaired condition',),
            'deployment_engineer', status=status, depends_on=depends_on,
            research_stage='lab:environment:deployment',
            waiting_for='runtime_prerequisite_gap' if status == 'waiting' else '',
            wait_reason='A target runtime condition is missing' if status == 'waiting' else '',
        ))

    def _request(self, consumer, *, resolver=''):
        self.store.append_event(self.ids.mint('evt'), {
            'kind': RECORDED, 'task_id': 'task', 'work_order_id': consumer, 'attempt': 0,
            'request_id': 'request-' + consumer, 'gaps': [{
                'gap_id': 'gap-' + consumer, 'condition_kind': 'missing_listener',
                'target_instance_ref': 'an-old-human-readable-name',
                'suggested_owner_expert_id': 'deployment_engineer',
            }],
        })
        if resolver:
            self.store.append_event(self.ids.mint('evt'), {
                'kind': ASSIGNED, 'task_id': 'task', 'consumer_work_order_id': consumer,
                'request_id': 'request-' + consumer, 'gap_id': 'gap-' + consumer,
                'resolver_work_order_id': resolver,
            })

    def _proposal(self, *, depends_on=()):
        return ProposedWorkOrder('Restore the observed instance', 'deployment_engineer', 1,
            acceptance=('Observe the repaired condition',), operation='research', depends_on=depends_on)

    def _assignment(self, consumer, index):
        return {'consumer_work_order_id': consumer, 'gap_id': 'gap-' + consumer,
                'work_order_index': index, 'reason': 'Resolve this exact observed runtime gap'}

    def _responsibility(self, reference, index):
        return {'source_work_order_id': '', 'work_order_index': index, 'instance_evidence_ref': reference,
            'condition_kinds': ['missing_listener'], 'goal': 'Restore the observed instance',
            'acceptance': ['Observe the repaired condition'], 'change_actions': [],
            'escalation': 'Report an evidenced coverage limit', 'revokes': ''}

    def _gap_problems(self, proposals, assignments):
        observed = {row['consumer_work_order_id']: {
            'status': 'waiting', 'delivery_id': 'request-' + row['consumer_work_order_id']}
            for row in assignments}
        return gap_assignment_problems(self.store, 'task',
            Plan(next_work_orders=proposals, gap_assignments=assignments),
            [ProposalVerdict(proposal, 'accepted', '') for proposal in proposals], observed)

    def test_same_call_receipt_adapts_without_rewriting_the_observation(self):
        self._probe('host-1', 'lab-1-receipt')
        before = self.store._repo.load('host_tool_calls', 'host-1')
        reference, basis, problem = resolve_instance_reference(self.store, 'task', 'lab-1-receipt')
        self.assertEqual(reference, 'host-1')
        self.assertIsNone(problem)
        self.assertEqual(basis['observed_identity']['container_id'], 'container')
        self.assertEqual(instance_choices(self.store, 'task')[0]['host_observation_id'], 'host-1')
        self.assertEqual(self.store._repo.load('host_tool_calls', 'host-1'), before)

    def test_ineligible_or_ambiguous_receipts_never_become_choices(self):
        cases = (
            ('cleanup', {'cleanup_confirmed': False}, {}, 'instance_cleanup_unconfirmed'),
            ('stale', {'material_generation': 9}, {}, 'instance_material_stale'),
            ('refused', {'refusal_id': 'refusal'}, {}, 'instance_reference_refused'),
            ('uninvoked', {}, {'remote_call_started': False}, 'instance_reference_uninvoked'),
        )
        for name, result, call, expected in cases:
            with self.subTest(name=name):
                self._probe(name, 'receipt-' + name, result=result, call=call)
                _, basis, problem = resolve_instance_reference(self.store, 'task', 'receipt-' + name)
                self.assertIsNone(basis)
                self.assertEqual(problem['code'], expected)
        self.assertEqual(instance_choices(self.store, 'task'), [])
        self._probe('ambiguous-1', 'shared-receipt')
        self._probe('ambiguous-2', 'shared-receipt')
        self.assertEqual(resolve_instance_reference(self.store, 'task', 'shared-receipt')[2]['code'],
                         'instance_reference_ambiguous')

    def test_latest_probe_and_material_generation_have_distinct_roles(self):
        selector = {'kind': 'container', 'name': 'product'}
        self._probe('host-1', 'receipt-1', selector=selector)
        self._probe('host-2', 'receipt-2', selector=selector)
        state, revision = self.store._repo.load(ENVIRONMENTS, 'task')
        self.store._repo.save(ENVIRONMENTS, 'task', {**state, 'generation': 8}, revision)
        self.assertEqual(resolve_instance_reference(self.store, 'task', 'host-1')[2]['code'],
                         'instance_observation_superseded')
        _, basis, problem = resolve_instance_reference(self.store, 'task', 'receipt-2')
        self.assertIsNone(problem)
        self.assertEqual((basis['material_generation'], basis['environment_generation']), (0, 8))
        self._probe('host-3', 'receipt-3', selector=selector, result={'cleanup_confirmed': False})
        self.assertEqual(instance_choices(self.store, 'task'), [])

    def test_alternate_selectors_cannot_create_competing_instance_owners(self):
        self._probe('host-a', 'receipt-a')
        self._probe('host-b', 'receipt-b')
        proposals = (self._proposal(), self._proposal())
        plan = Plan(next_work_orders=proposals, environment_responsibilities=(
            self._responsibility('host-a', 0), self._responsibility('host-b', 1)))
        problems = responsibility_problems(self.store, 'task', plan,
            [ProposalVerdict(proposal, 'accepted', '') for proposal in proposals], {})
        self.assertEqual(problems[0].diagnostics[0]['proposal_indexes'], [0, 1])
        self.assertIn('one environment responsibility', problems[0])
        self._work('existing')
        existing = {**self._responsibility('host-a', -1), 'source_work_order_id': 'existing'}
        new = self._responsibility('host-b', 0)
        for rows in ((existing, new), (new, existing)):
            plan = Plan(next_work_orders=proposals[:1], environment_responsibilities=rows)
            problem = responsibility_problems(self.store, 'task', plan,
                [ProposalVerdict(proposals[0], 'accepted', '')], {'existing': {}})[0]
            self.assertEqual({row['path'] for row in problem.diagnostics}, {
                '$.environment_responsibilities[0]', '$.environment_responsibilities[1]'})
            self.assertEqual(problem.diagnostics[0]['proposal_indexes'], [0])

    def test_both_relations_use_the_explicit_original_index_map(self):
        self._probe('host-1', 'receipt-1')
        self._work('consumer')
        self._work('resolver', status='pending')
        self._request('consumer')
        proposals = (self._proposal(), self._proposal(), self._proposal())
        verdicts = [ProposalVerdict(proposal, 'accepted' if index != 1 else 'rejected', '')
                    for index, proposal in enumerate(proposals)]
        plan = Plan(next_work_orders=proposals, gap_assignments=(self._assignment('consumer', 2),),
                    environment_responsibilities=(self._responsibility('receipt-1', 2),))
        apply_responsibilities(self.store, self.ids, 'task', 'lead', plan, verdicts,
                               materialized_by_index={0: 'unrelated', 2: 'resolver'})
        apply_gap_assignments(self.store, self.ids, 'task', 'lead', plan, verdicts,
                              materialized_by_index={0: 'unrelated', 2: 'resolver'})
        binding = self.store.list_events('task', kinds=('environment_responsibility_bound',))[0]
        self.assertEqual(binding['source_work_order_id'], 'resolver')
        self.assertEqual(binding['instance_evidence_ref'], 'host-1')
        self.assertEqual(binding['submitted_instance_evidence_ref'], 'receipt-1')
        self.assertEqual(gap_routing_view(self.store, 'task')[0]['resolver_work_order_id'], 'resolver')

    def test_wait_chain_projects_leaf_and_rejects_only_a_new_real_cycle(self):
        self._work('consumer')
        self._work('owner')
        self._work('helper', depends_on=('consumer',), status='pending')
        self._request('consumer', resolver='owner')
        self._request('owner')
        view = gap_routing_view(self.store, 'task')
        consumer, owner = view
        self.assertFalse(consumer['routeable'])
        self.assertEqual(consumer['resolver_waiting_for'], 'runtime_prerequisite_gap')
        self.assertEqual(consumer['leaf_gap_keys'], [{
            'consumer_work_order_id': 'owner', 'request_id': 'request-owner', 'gap_id': 'gap-owner'}])
        self.assertTrue(owner['routeable'])
        assignment = (self._assignment('owner', 0),)
        self.assertEqual(self._gap_problems((self._proposal(),), assignment), [])
        problems = self._gap_problems((self._proposal(depends_on=('helper',)),), assignment)
        self.assertEqual(problems[0].diagnostics[0]['code'], 'runtime_gap_cycle')
        self.assertEqual(problems[0].diagnostics[0]['proposal_indexes'], [0])
        helper = self.store.load_work_order('helper')
        self.store.save_work_order(Stored(replace(helper.record, status='completed'), helper.revision))
        self.assertEqual(self._gap_problems((self._proposal(depends_on=('helper',)),), assignment), [])

    def test_cycle_between_two_proposals_reports_both_original_indexes(self):
        for identifier in ('left', 'right'):
            self._work(identifier)
            self._request(identifier)
        problems = self._gap_problems(
            (self._proposal(depends_on=('right',)), self._proposal(depends_on=('left',))),
            (self._assignment('left', 0), self._assignment('right', 1)))
        self.assertEqual([problem.diagnostics[0]['proposal_indexes'] for problem in problems], [[0, 1], [0, 1]])

    def test_automatic_owner_reuse_cannot_add_an_indirect_cycle(self):
        self._work('consumer')
        self._work('helper', depends_on=('consumer',), status='pending')
        self._work('owner', depends_on=('helper',), status='pending')
        self._request('consumer')
        source = self.store.load_work_order('owner').record
        binding = {'source_work_order_id': 'owner', 'goal': source.goal,
                   'acceptance': list(source.acceptance)}
        evidence = mock.Mock()
        result = _create_route(self.store, self.ids, evidence, binding, gap_routing_view(self.store, 'task'))
        self.assertIsNone(result)
        evidence.put.assert_not_called()
        self.assertEqual(self.store.list_events('task', kinds=('environment_gap_routed',)), [])
