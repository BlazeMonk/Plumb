"""Exercise host-produced references through the actual planning boundary and transaction."""

from dataclasses import replace
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from plumb.contracts.deployment_policy import policy_from_config
from plumb.contracts.executor import SessionResult, UsageRecord
from plumb.contracts.plan import ProposedWorkOrder
from plumb.contracts.planning_actions import parse_actions
from plumb.kernel.ids import IdSequencer
from plumb.kernel.ledger import BudgetLedger
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.research_contract import bind
from plumb.kernel.store import KernelStore, Stored
from plumb.kernel.work_replacement import inherit_replacement, replacement_problem
from plumb.persistence.environment_state import initialize, save
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.service.lab_effects import operation_effect
from plumb.service.tool_runtime import HostTools
from plumb.workflow.conductor.lead_format import judge_lead_format, lead_schema, lead_session_fields
from plumb.workflow.conductor.loop import ConductorLoop
from plumb.workflow.conductor.plan_admission import rejection_errors
from plumb.workflow.conductor.plan_correction import (
    claim_correction, current_correction, record_correction, release_running_correction,
)
from plumb.workflow.conductor.planning_protocol import (
    VERSION, activate_protocol, choices_for, freeze_choices, protocol_version,
)


class Task13PlanningProtocolTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.repo = Repository(self.root / 'store.db')
        self.addCleanup(self.repo.close)
        self.store = KernelStore(self.repo)
        self.evidence = EvidenceStore(self.root / 'evidence')
        self.ids = IdSequencer()
        self.task = Task('task', 'fixture', 'Inspect the authorized fixture', '/product',
                         'simulation_only', status='running')
        self.store.create_task(self.task)
        bind(self.store, self.task, 0)
        self.store.save_budget('task', BudgetLedger.from_budget(self.task.budget).as_dict(), 0)
        self.store._repo.save('task_capabilities', 'task', {
            'remote_target': {'path': '/product'}, 'deployment_policy': policy_from_config(),
            'node': {'node_id': 'node', 'host': 'authorized.test', 'port': 22, 'allow_setup': True},
        }, 0)
        self.state = initialize(self.store, self.ids, 'task')
        self.session = Session('lead-1', '', 'task', 'lead', delivery_contract_version=5)
        self.store.create_session(self.session)
        self.conductor = ConductorLoop(store=self.store, ids=self.ids, mount=object(), executor=object(),
            product_id='fixture',
            kernel_loop=SimpleNamespace(_clock=SimpleNamespace(now=lambda: 1), _evidence=self.evidence))

    def _finish_probe(self):
        # Only the external probe result is supplied. The original host recorder/finalizer owns IDs.
        host = object.__new__(HostTools)
        host.store, host.evidence, host.ids = self.store, self.evidence, self.ids
        request = SimpleNamespace(task_id='task', session_dir=self.root / 'lead-1', publish_runtime=None)
        args = {'spec': {'kind': 'container', 'name': 'fixture'}}
        effect = operation_effect('plumb_lab_verify', args)
        self.store._repo.save('host_tool_calls', 'probe-call', {
            **host._owner(request).ownership(), 'call_id': 'probe', 'name': 'plumb_lab_verify',
            'arguments': args, 'status': 'running', 'invoked_at': 1,
            'operation_effect': effect.as_dict(), 'environment_generation': 0,
        }, 0)
        result = {'status': 'succeeded', 'operation_id': 'lab-1', 'canonical_evidence_id': 'lab-1-receipt',
            'evidence_ids': ['lab-1-intent', 'lab-1-receipt'], 'cleanup_confirmed': True,
            'readiness': {'checks': [{'kind': 'service',
                'details': {'container_id': 'fixture-id', 'started_at': '2026-12-10'}}]}}
        save(self.store, self.ids, {**self.state, 'verification': result}, text='Probe returned.')
        return host._finish_call(request, 'plumb_lab_verify', args, 'probe', 'probe-call', 0, result, True, effect)

    @staticmethod
    def _proposal(goal='Inspect the instance'):
        return {'profile_id': 'deployment_engineer', 'goal': goal,
                'priority': 1, 'acceptance': ['Record the observed condition'],
                'targets': [], 'depends_on': [], 'independent_reason': '',
                'material_requirements': [], 'production_kind': 'analysis', 'port_bindings': []}

    @staticmethod
    def _responsibility(reference, index):
        return {'source': {'work_order_index': index}, 'instance_ref': reference,
                'goal': 'Handle this instance condition', 'acceptance': ['Record the outcome'],
                'condition_kinds': ['missing_listener'], 'change_actions': [],
                'escalation': 'Return any condition outside the task authorization.', 'revokes': ''}

    def _commit(self, body):
        result = SessionResult(task_id='task', output=body, usage=UsageRecord())
        self.assertIsNone(judge_lead_format(self.store, self.evidence, self.session, result))
        with self.store.transaction() as store:
            plan, problem = self.conductor._read_plan(store, 'task', body, (), False, session=self.session)
            self.assertFalse(problem)
            return self.conductor._accept_plan(store, 'task', self.session.session_id, plan, result,
                {'experts': [{'expert_id': 'deployment_engineer'}]}, (),
                'product:1:open_research', 0, 0, (), False, {})

    def test_host_receipt_to_frozen_choice_to_partial_commit_preserves_original_index(self):
        observed = self._finish_probe()
        choices = freeze_choices(self.store, self.session)
        reference = observed['host_observation_id']
        self.assertEqual(choices['instances'][reference]['lab_receipt_ref'], 'lab-1-receipt')
        self.assertEqual(self.store._repo.load('lab_environments', 'task')[0]['verification']['evidence_ids'],
                         ['lab-1-intent', 'lab-1-receipt'])
        bad = {**self._proposal('Bad alias'), 'expert_id': 'other-role'}
        good = self._proposal()
        good['material_requirements'] = [{'request_id': '', 'source_refs': ['task-target:task'],
            'criterion_indexes': [0], 'source_scope': ['/product/input'],
            'representation': 'files', 'coverage': [], 'access': 'direct'}]
        outcome = self._commit({'next_work_orders': [bad, good],
            'environment_responsibilities': [self._responsibility(reference, 1)]})
        self.assertFalse(outcome.plan_rejected)
        self.assertEqual(len(outcome.materialized), 1)
        work = self.store.load_work_order(outcome.materialized[0]).record
        self.assertEqual(work.operation, 'research')
        self.assertEqual(work.research_stage, 'lab:environment:deployment')
        self.assertEqual(work.material_requirements[0]['criterion_ids'], list(work.acceptance))
        event = self.store.list_events('task', kinds=('plan',))[-1]
        self.assertEqual(event['materialized_by_proposal_index'], {'1': work.work_order_id})
        binding = self.store.list_events('task', kinds=('environment_responsibility_bound',))[0]
        self.assertEqual(binding['source_work_order_id'], work.work_order_id)

    def test_standalone_bad_relation_does_not_shift_later_relationship(self):
        observed = self._finish_probe()
        choices = freeze_choices(self.store, self.session)
        reference = observed['host_observation_id']
        malformed = {**self._responsibility(reference, 0), 'source': {'work_order_id': 'missing'}}
        malformed.pop('escalation')
        body = {'next_work_orders': [self._proposal()], 'environment_responsibilities': [
            malformed, self._responsibility(reference, 0)]}
        parsed = parse_actions(body, choices)
        self.assertEqual(parsed.relation_indexes['environment_responsibilities'], [1])
        outcome = self._commit(body)
        self.assertEqual(len(outcome.materialized), 1)
        self.assertEqual(len(self.store.list_events('task', kinds=('environment_responsibility_bound',))), 1)

    def test_continue_activates_new_sessions_and_repair_reuses_frozen_choices(self):
        old_task = replace(self.task, task_id='old')
        self.store.create_task(old_task)
        self.store.append_event('old-contract', {'kind': 'research_execution_contract', 'task_id': 'old',
                                                'contract': 'research-start-v1'})
        self.assertEqual(protocol_version(self.store, 'old'), 4)
        activate_protocol(self.store, self.ids, 'old', 2)
        activate_protocol(self.store, self.ids, 'old', 3)
        self.assertEqual(lead_session_fields(self.store, 'old', 'new-lead')['delivery_contract_version'], VERSION)
        self.assertEqual(len(self.store.list_events('old', kinds=('lead_protocol_activated',))), 1)
        frozen = freeze_choices(self.store, self.session)
        self._finish_probe()
        repair = replace(self.session, session_id='format-1', repair_of_session_id='lead-1')
        self.assertEqual(freeze_choices(self.store, repair), frozen)
        self.assertEqual(choices_for(self.store, repair)['instances'], {})
        legacy = lead_schema(SimpleNamespace(delivery_contract_version=4))
        modern = lead_schema(self.session)
        self.assertIn('operation', legacy['properties']['next_work_orders']['items']['anyOf'][0]['properties'])
        self.assertNotIn('operation', modern['properties']['next_work_orders']['items']['anyOf'][0]['properties'])

    def test_replacement_choices_exclude_running_work_and_commit_rechecks_status(self):
        blocked = WorkOrder('blocked', 'task', 'Inspect', ('Record the condition',),
                            'deployment_engineer', status='blocked', attempts=1)
        running = replace(blocked, work_order_id='running', status='running')
        self.store.create_work_order(blocked)
        self.store.create_work_order(running)
        choices = freeze_choices(self.store, self.session)
        self.assertEqual(set(choices['replacements']), {'blocked'})
        schema = lead_schema(self.session, planning_choices=choices)
        branch = schema['properties']['next_work_orders']['items']['anyOf'][2]
        self.assertEqual(branch['properties']['replacement_of']['enum'], ['blocked'])
        raw = {'replacement_of': 'running', 'replacement_reason': 'Correct the protocol',
               'rebind_dependents': []}
        parsed = parse_actions({'next_work_orders': [raw, {'work_order_id': 'running'}]}, choices)
        self.assertEqual(parsed.action_errors[0]['proposal_indexes'], [0])
        self.assertEqual(parsed.next_work_orders[1].work_order_id, 'running')
        stored = self.store.load_work_order('blocked')
        self.store.save_work_order(Stored(replace(blocked, status='running'), stored.revision))
        proposal = inherit_replacement(self.store, 'task', ProposedWorkOrder(
            '', '', 0, replacement_of='blocked', replacement_reason='Correct the protocol'))
        self.assertIn('requires blocked', replacement_problem(self.store, 'task', proposal))
        self.assertEqual(freeze_choices(self.store, self.session), choices)

    def test_empty_replacement_choices_hide_compact_action_without_changing_old_sessions(self):
        choices = freeze_choices(self.store, self.session)
        schema = lead_schema(self.session, planning_choices=choices)
        self.assertEqual(len(schema['properties']['next_work_orders']['items']['anyOf']), 2)
        historical = {key: value for key, value in choices.items() if key != 'replacements'}
        old_schema = lead_schema(self.session, planning_choices=historical)
        self.assertEqual(len(old_schema['properties']['next_work_orders']['items']['anyOf']), 3)

    def test_unrelated_delivery_and_changed_error_text_do_not_reset_failed_gap_allowance(self):
        waiting = WorkOrder('consumer', 'task', 'Inspect', ('Observe',), 'deployment_engineer', status='waiting')
        other = replace(waiting, work_order_id='independent', status='pending')
        self.store.create_work_order(waiting)
        self.store.create_work_order(other)
        first = self._gap_errors(reason=[])
        second = self._gap_errors(reason='Repair this condition', purpose='typo')
        self.assertEqual(first[0]['unit_key'], second[0]['unit_key'])
        self.assertEqual(first[0]['related_work_order_ids'], ['consumer'])
        self.assertIn('purpose', second[0]['reason'])
        initial = {'consumer': {'status': 'waiting', 'delivery_id': None},
                   'independent': {'status': 'pending', 'delivery_id': None}}
        record_correction(self.store, 'task', 'lead-1', (), initial, 0, errors=first)
        claim_correction(self.store, 'task', 'lead-2')
        row = self.store.load_work_order('independent')
        self.store.save_work_order(Stored(replace(row.record, status='completed'), row.revision))
        self.assertEqual(current_correction(self.store, 'task')['attempts'], 1)
        changed = {**initial, 'independent': {'status': 'completed', 'delivery_id': None}}
        record_correction(self.store, 'task', 'lead-2', (), changed, 0, errors=second)
        self.assertEqual(current_correction(self.store, 'task')['attempts'], 1)
        claim_correction(self.store, 'task', 'lead-3')
        release_running_correction(self.store, 'task', 'lead-3')
        self.assertEqual(current_correction(self.store, 'task')['attempts'], 1)

    def _gap_errors(self, *, reason, purpose=''):
        reference = 'consumer/request/gap'
        choices = {'instances': {}, 'gaps': {reference: {
            'consumer_work_order_id': 'consumer', 'request_id': 'request', 'gap_id': 'gap'}}}
        body = {'next_work_orders': [{**self._proposal(), 'purpose': purpose}],
                'gap_assignments': [{'gap_ref': reference, 'work_order_index': 0, 'reason': reason}]}
        plan = parse_actions(body, choices)
        verdicts = self.conductor._proposal_verdicts(self.store, self.task, plan,
            {'experts': [{'expert_id': 'deployment_engineer'}]}, ())
        return rejection_errors(plan, verdicts, original_plan=plan)
