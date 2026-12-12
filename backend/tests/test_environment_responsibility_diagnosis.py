"""Environment binding must keep the upstream rejection reason."""

import unittest
from unittest import mock

from plumb.contracts.plan import Plan, ProposedWorkOrder
from plumb.kernel import environment_responsibility
from plumb.kernel.environment_responsibility import responsibility_problem
from plumb.workflow.conductor.gate import REJECTED, ProposalVerdict


class EnvironmentResponsibilityDiagnosisTest(unittest.TestCase):
    def test_rejected_proposal_reason_surfaces_in_environment_binding(self):
        proposal = ProposedWorkOrder(
            goal='Restore the observed runtime instance.',
            profile_id='deployment_engineer',
            priority=1,
            operation='research',
            purpose='environment',
        )
        verdict = ProposalVerdict(
            proposal, REJECTED,
            'Direct access promises original files only.', field='material_requirements')
        plan = Plan(
            next_work_orders=(proposal,),
            environment_responsibilities=({
                'source_work_order_id': '',
                'work_order_index': 0,
                'instance_evidence_ref': 'host-observation-1',
                'condition_kinds': ('missing_listener',),
                'goal': 'Restore the observed runtime instance.',
                'acceptance': ('Restore the observed runtime instance.',),
                'change_actions': (),
                'escalation': '',
                'revokes': '',
            },),
        )

        with mock.patch.object(environment_responsibility, 'enabled', return_value=True), \
             mock.patch.object(environment_responsibility, 'execution_block_reason') as execution_block, \
             mock.patch.object(environment_responsibility, 'bindings', return_value=[]):
            execution_block.return_value = ''
            reason = responsibility_problem(None, 'task-1', plan, (verdict,), {})

        self.assertIn('Environment responsibility references rejected '
                      'next_work_orders[0].material_requirements', reason)
        self.assertIn('Direct access promises original files only.', reason)
        self.assertNotIn('must identify an admitted new proposal', reason)

    def test_out_of_range_index_is_reported_exactly(self):
        plan = Plan(environment_responsibilities=({
            'source_work_order_id': '',
            'work_order_index': 42,
            'instance_evidence_ref': 'host-observation-1',
            'condition_kinds': (),
            'goal': '',
            'acceptance': (),
            'change_actions': (),
            'escalation': '',
            'revokes': '',
        },))
        with mock.patch.object(environment_responsibility, 'enabled', return_value=True), \
             mock.patch.object(environment_responsibility, 'execution_block_reason') as execution_block, \
             mock.patch.object(environment_responsibility, 'bindings', return_value=[]):
            execution_block.return_value = ''
            reason = responsibility_problem(None, 'task-1', plan, (), {})

        self.assertIn('work_order_index 42 is outside this plan', reason)


class EnvironmentResponsibilityPlanningFeedbackTest(unittest.TestCase):
    def test_rejected_proposal_diagnostic_preserves_upstream_json_pointer(self):
        proposal = ProposedWorkOrder(
            goal='Restore the observed runtime instance.',
            profile_id='deployment_engineer',
            priority=1,
            operation='research',
            purpose='environment',
            material_requirements=({
                'request_id': '', 'source_refs': ('task-target:task-1',),
                'criterion_ids': ('Restore the observed runtime instance.',),
                'source_scope': ('/original/product',), 'representation': 'observation',
                'coverage': (), 'access': 'direct',
            },),
        )
        verdict = ProposalVerdict(
            proposal, REJECTED, 'Material access=direct requires representation=files.',
            field='material_requirements')
        plan = Plan(
            next_work_orders=(proposal,),
            environment_responsibilities=({
                'source_work_order_id': '', 'work_order_index': 0,
                'instance_evidence_ref': 'host-observation-1', 'condition_kinds': (),
                'goal': 'Restore the instance.', 'acceptance': ('Restore the instance.',),
                'change_actions': (), 'escalation': '', 'revokes': '',
            },),
        )

        with mock.patch.object(environment_responsibility, 'enabled', return_value=True), \
             mock.patch.object(environment_responsibility, 'execution_block_reason', return_value=''), \
             mock.patch.object(environment_responsibility, 'bindings', return_value=[]):
            problem = responsibility_problem(None, 'task-1', plan, (verdict,), {})

        self.assertEqual(problem.diagnostics[0]['path'],
                         '$.environment_responsibilities[0].work_order_index')
        self.assertEqual(problem.diagnostics[0]['upstream_path'],
                         '$.next_work_orders[0].material_requirements')
        self.assertEqual(problem.diagnostics[0]['upstream_message'],
                         'Material access=direct requires representation=files.')

    def test_planning_correction_persists_environment_diagnostic(self):
        import tempfile
        from pathlib import Path
        from plumb.kernel.store import KernelStore
        from plumb.persistence.repository import Repository
        from plumb.kernel.records import Task
        from plumb.workflow.conductor.plan_correction import record_plan_problem

        diagnostic = {
            'path': '$.environment_responsibilities[0].work_order_index',
            'code': 'environment_responsibility_reference_rejected_proposal',
            'message': 'The bound environment proposal was rejected.',
            'upstream_path': '$.next_work_orders[0].material_requirements',
            'upstream_code': 'proposal_rejected',
            'upstream_message': 'Material access=direct requires representation=files.',
        }
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            store.create_task(Task('task-1', 'generic-product', 'goal', '/target', 'simulation_only'))
            record_plan_problem(store, 'task-1', 'lead-1',
                                'Environment responsibility references rejected '
                                'next_work_orders[0].material_requirements: bad material access',
                                {}, 0, diagnostics=(diagnostic,))
            state, _ = store._repo.load('planning_corrections', 'task-1')

        self.assertEqual(state['diagnostics'][0]['upstream_path'],
                         '$.next_work_orders[0].material_requirements')
        self.assertIn('bad material access', state['reason'])
        self.assertIn('$.environment_responsibilities[0].work_order_index',
                      state['errors'][0]['path'])


class MaterialAccessDiagnosisTest(unittest.TestCase):
    def test_direct_observation_contract_gives_actionable_correction(self):
        from plumb.kernel import direct_materials

        requirement = {'request_id': '', 'source_refs': ['task-target:task-1'],
                       'criterion_ids': ['Restore the instance.'],
                       'source_scope': ['/target/product'], 'representation': 'observation',
                       'coverage': [], 'access': 'direct'}
        with mock.patch.object(direct_materials, 'enabled', return_value=True), \
             mock.patch.object(direct_materials, 'grant_for',
                               return_value={'remote_target': {'path': '/target/product'}}):
            reason = direct_materials.direct_problem(None, 'task-1', requirement, ())

        self.assertIn('access=direct requires representation=files', reason)
        self.assertIn('access=observed', reason)
        self.assertIn('material_requirements=[]', reason)

    def test_dependency_gate_labels_material_rejections(self):
        from plumb.workflow.conductor import gate
        from plumb.kernel import material_admission

        proposal = ProposedWorkOrder(
            goal='Restore the instance.', profile_id='deployment_engineer',
            priority=1, operation='research', purpose='environment',
            acceptance=('Restore the instance.',),
        )
        accepted = gate.ProposalVerdict(
            proposal, gate.ACCEPTED, 'Proposal admitted within authorized scope.')
        with mock.patch('plumb.kernel.work_dependencies.proposal_dependency_problem', return_value=''), \
             mock.patch('plumb.kernel.work_replacement.replacement_problem', return_value=''), \
             mock.patch.object(material_admission, 'proposal_material_problem',
                              return_value='Material access=direct requires representation=files.'):
            verdict = gate.gate_dependencies(None, 'task-1', [accepted])[0]

        self.assertEqual(verdict.disposition, REJECTED)
        self.assertEqual(verdict.field, 'material_requirements')

class EnvironmentResponsibilityTwoRoundRepairTest(unittest.TestCase):
    """A responsibility rejection must not disguise the proposal gate's real reason."""

    ACCEPTANCE = ('Restore the authorized product runtime.',)

    def _store(self, directory):
        from pathlib import Path

        from plumb.contracts.deployment_policy import policy_from_config
        from plumb.kernel.ids import IdSequencer
        from plumb.kernel.ledger import BudgetLedger
        from plumb.kernel.records import Session, Task, statuses
        from plumb.kernel.research_contract import bind
        from plumb.kernel.store import KernelStore
        from plumb.persistence.environment_state import initialize
        from plumb.persistence.repository import Repository

        store = KernelStore(Repository(Path(directory) / 'store.db'))
        task = Task('task-1', 'generic-product', 'goal', '192.0.2.0:/home/product',
                    'simulation_only', status=statuses.RUNNING)
        store.create_task(task)
        bind(store, task, 0.0)
        store.save_budget('task-1', BudgetLedger.from_budget(task.budget).as_dict(), 0)
        store.create_session(Session('lead-1', '', 'task-1', 'lead'))
        store._repo.save('task_capabilities', 'task-1', {
            'remote_target': {'path': '/home/product'},
            'node': {'node_id': 'node-1', 'host': 'authorized.test', 'port': 22,
                     'allow_setup': True},
            'deployment_policy': policy_from_config(),
        }, 0)
        state = initialize(store, IdSequencer(), 'task-1')
        store._repo.save('host_tool_calls', 'host-observation-1', {
            'task_id': 'task-1', 'name': 'plumb_lab_verify', 'status': 'finished',
            'remote_call_started': True, 'invoked_at': 0.0,
            'arguments': {'spec': {'kind': 'container', 'name': 'product'}},
            'result': {'status': 'succeeded', 'evidence_ids': ['host-observation-1'],
                       'material_generation': state['material_generation'],
                       'cleanup_confirmed': True, 'host_observation_id': 'host-observation-1',
                       'readiness': {'checks': [{

                           'kind': 'service',
                           'details': {'container_id': 'container-1',
                                       'started_at': '2026-11-24'},
                       }]}},
        }, 0)
        store.append_event('evt-host-1', {
            'kind': 'host_tool', 'task_id': 'task-1', 'tool': 'plumb_lab_verify',
            'evidence_id': 'host-observation-1', 'status': 'succeeded', 'call_id': 'call-1',
        })
        return store

    def _plan(self, representation):
        requirement = {
            'request_id': '', 'source_refs': ['task-target:task-1'],
            'criterion_ids': list(self.ACCEPTANCE), 'source_scope': ['/home/product/product.tar'],
            'representation': representation, 'coverage': [], 'access': 'direct',
        }
        proposal = ProposedWorkOrder(
            goal='Restore the runtime.', profile_id='deployment_engineer', priority=1,
            acceptance=self.ACCEPTANCE, targets=(), operation='research', purpose='environment',
            material_requirements=(requirement,), production_kind='analysis',
        )
        return Plan.from_dict({
            'next_work_orders': [proposal.as_dict()],
            'stop_recommendation': False, 'progress_narrative': '',
            'input_assessments': [], 'input_resolutions': [], 'repair_resolutions': [],
            'gap_assignments': [], 'materials_index': None, 'runtime_gap_resolutions': [],
            'environment_responsibilities': [{
                'source_work_order_id': '', 'work_order_index': 0,
                'instance_evidence_ref': 'host-observation-1',
                'condition_kinds': ['missing_listener'], 'goal': 'Restore the runtime.',
                'acceptance': list(self.ACCEPTANCE), 'change_actions': [],
                'escalation': 'Escalate only with the exact blocker and an authorized remedy.',
                'revokes': '',
            }],
        })

    def test_rejected_direct_observation_plan_can_correct_and_bind_new_owner(self):
        import tempfile
        from types import SimpleNamespace

        from plumb.kernel.ids import IdSequencer
        from plumb.kernel.records import Session, statuses
        from plumb.workflow.conductor.loop import ConductorLoop
        from plumb.workflow.conductor.plan_correction import (
            claim_correction, correction_brief,
        )

        with tempfile.TemporaryDirectory() as directory:
            store = self._store(directory)
            ids = IdSequencer()
            conductor = ConductorLoop(
                store=store, executor=object(),
                kernel_loop=SimpleNamespace(_clock=SimpleNamespace(now=lambda: 0.0)),
                ids=ids, mount=object(), product_id='generic-product')
            result_factory = lambda plan: SimpleNamespace(
                output=plan.as_dict(), raw_events=(), stop_reason='')
            invalid_plan = self._plan('observation')
            first = None
            with store.transaction() as transaction:
                first = conductor._accept_plan(
                    transaction, 'task-1', 'lead-1', invalid_plan, result_factory(invalid_plan),
                    {'experts': [{'expert_id': 'deployment_engineer'}]},
                    (), 'product:1:open_research', 0, 0, (), False, {})

            self.assertTrue(first.plan_rejected)
            self.assertIn('access=direct requires representation=files', first.reason)
            self.assertEqual(store.list_pending_work_orders('task-1'), [])
            self.assertEqual([row for row in store.list_events('task-1')
                              if row['kind'] == 'environment_responsibility_bound'], [])
            correction, _ = store._repo.load('planning_corrections', 'task-1')
            self.assertEqual(correction['state'], 'pending')
            self.assertEqual(correction['attempts'], 0)
            self.assertIn('$.next_work_orders[0].material_requirements',
                          correction['diagnostics'][0]['upstream_path'])
            self.assertIn('access=direct requires representation=files', correction['reason'])
            feedback = correction_brief(store, 'task-1')
            self.assertIn('do not evade rejection by dropping the responsibility', feedback)
            self.assertIn('do not create a replacement merely to evade', feedback)

            claim_correction(store, 'task-1', 'lead-2')
            correction, _ = store._repo.load('planning_corrections', 'task-1')
            self.assertEqual(correction['state'], 'running')
            self.assertEqual(correction['attempts'], 1)
            store.create_session(Session('lead-2', '', 'task-1', 'lead'))
            valid_plan = self._plan('files')
            second = None
            with store.transaction() as transaction:
                second = conductor._accept_plan(
                    transaction, 'task-1', 'lead-2', valid_plan, result_factory(valid_plan),
                    {'experts': [{'expert_id': 'deployment_engineer'}]},
                    (), 'product:1:open_research', 0, 0, (), False, {})

            self.assertFalse(second.plan_rejected)
            self.assertEqual(len(second.materialized), 1)
            work_orders = store.list_pending_work_orders('task-1')
            self.assertEqual(len(work_orders), 1)
            work = work_orders[0].record
            self.assertEqual(work.expert_id, 'deployment_engineer')
            self.assertEqual(work.research_stage, 'lab:environment:deployment')
            self.assertEqual(work.material_requirements[0]['representation'], 'files')
            bindings = [row for row in store.list_events('task-1')
                        if row['kind'] == 'environment_responsibility_bound']
            self.assertEqual(len(bindings), 1)
            self.assertEqual(bindings[0]['source_work_order_id'], work.work_order_id)
            self.assertEqual(bindings[0]['lead_session_id'], 'lead-2')

            correction, _ = store._repo.load('planning_corrections', 'task-1')
            self.assertEqual(correction['state'], 'resolved')
            self.assertEqual(correction['attempts'], 1)
            self.assertNotIn('planning_protocol_blocked', correction['reason'])
            self.assertEqual(store.load_task('task-1').record.status, statuses.RUNNING)
            rejected = [row for _, row, _ in store._repo.list_collection('decisions', task_id='task-1')
                        if row.get('disposition') == 'rejected'
                        and 'access=direct requires representation=files' in row.get('reason', '')]
            self.assertTrue(rejected)

            out_of_scope_plan = self._plan('files')
            out_of_scope_plan.next_work_orders[0].material_requirements[0]['source_scope'] = [
                '/outside/product.tar']
            store.create_session(Session('lead-3', '', 'task-1', 'lead'))
            with store.transaction() as transaction:
                rejected_round = conductor._accept_plan(
                    transaction, 'task-1', 'lead-3', out_of_scope_plan,
                    result_factory(out_of_scope_plan),
                    {'experts': [{'expert_id': 'deployment_engineer'}]},
                    (), 'product:1:open_research', 0, 0, (), False, {})
            self.assertTrue(rejected_round.plan_rejected)
            self.assertIn('Direct material scope must stay within', rejected_round.reason)
            self.assertEqual([row.record for row in store.list_pending_work_orders('task-1')], [work])
            self.assertEqual(len([row for row in store.list_events('task-1')
                                  if row['kind'] == 'environment_responsibility_bound']), 1)

if __name__ == '__main__':
    unittest.main()
