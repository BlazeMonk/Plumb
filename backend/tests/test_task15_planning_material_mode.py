"""New Lead sessions delegate typed material identity to the host; repairs keep their wire."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from plumb.contracts.planning_actions import parse_actions
from plumb.kernel.records import Session, Task
from plumb.kernel.research_contract import bind, contract_for
from plumb.kernel.store import KernelStore
from plumb.persistence.repository import Repository
from plumb.workflow.conductor.lead_format import lead_schema
from plumb.workflow.conductor.loop import ConductorLoop
from plumb.workflow.conductor.planning_protocol import choice_brief, freeze_choices


class PlanningMaterialModeTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        repository = Repository(self.root / 'state.db')
        self.addCleanup(repository.close)
        self.store = KernelStore(repository)
        task = Task('task', 'product', 'Inspect the authorized fixture', 'fixture only',
                    'simulation_only', status='running')
        self.store.create_task(task)
        bind(self.store, task, 0)

    def session(self, identifier, version):
        session = Session(identifier, '', 'task', 'lead', delivery_contract_version=version)
        self.store.create_session(session)
        return session

    def enable_ports(self):
        self.store.append_event('ports', {'kind': 'dag_port_bus_initialized', 'task_id': 'task'})

    @staticmethod
    def proposal():
        return {'profile_id': 'surface_mapper', 'goal': 'Inspect the assigned surfaces',
                'priority': 1, 'acceptance': ['Record evidence and remaining uncertainty']}

    def test_new_portbus_session_ignores_neighbor_index_as_contract_selector(self):
        self.enable_ports()
        index = self.store.sessions_root / 'product' / 'materials' / 'index.json'
        index.parent.mkdir(parents=True)
        index.write_text('{"version":1,"product_id":"product","entries":[]}')
        session = self.session('lead-6', 6)
        choices = freeze_choices(self.store, session)
        self.assertEqual(contract_for(self.store, 'task')['planning_contract_version'], 6)
        self.assertEqual(choices['material_mode'], 'portbus')
        schema = lead_schema(session, planning_choices=choices)
        self.assertNotIn('materials_index', schema['properties'])
        self.assertNotIn('materials_index', schema['required'])
        plan, problem = ConductorLoop._read_plan(self.store, 'task',
            {'next_work_orders': [self.proposal()]}, (), False, session=session)
        self.assertFalse(problem)
        self.assertIsNone(plan.materials_index)
        self.assertEqual(plan.next_work_orders[0].profile_id, 'surface_mapper')
        self.assertIn('host owns the material catalog', choice_brief(choices))

    def test_new_portbus_boundary_rejects_model_relabeling_without_affecting_legacy(self):
        self.enable_ports()
        session = self.session('lead-6', 6)
        choices = freeze_choices(self.store, session)
        body = {'next_work_orders': [], 'materials_index': {
            'version': 1, 'product_id': 'model-made-identity', 'entries': []}}
        with self.assertRaisesRegex(ValueError, 'materials_index is host-owned'):
            parse_actions(body, choices)
        legacy = freeze_choices(self.store, self.session('lead-5', 5))
        parsed = parse_actions(body, legacy)
        self.assertEqual(parsed.materials_index['product_id'], 'model-made-identity')
        self.assertIn('materials_index', lead_schema(
            SimpleNamespace(delivery_contract_version=5), planning_choices=legacy)['properties'])

    def test_repairs_keep_frozen_choices_when_task_material_mode_changes(self):
        session = self.session('lead-6', 6)
        frozen = freeze_choices(self.store, session)
        self.assertEqual(frozen['material_mode'], 'legacy')
        self.enable_ports()
        repair = replace(session, session_id='repair', repair_of_session_id=session.session_id)
        self.assertEqual(freeze_choices(self.store, repair), frozen)
        self.assertIn('materials_index', lead_schema(repair, planning_choices=frozen)['properties'])
        subsequent = freeze_choices(self.store, self.session('lead-next', 6))
        self.assertEqual(subsequent['material_mode'], 'portbus')

    def test_missing_expert_is_local_and_reports_exact_field(self):
        missing = self.proposal()
        del missing['profile_id']
        plan = parse_actions({'next_work_orders': [missing, self.proposal()]},
                             {'gaps': {}, 'instances': {}})
        self.assertEqual(len(plan.action_errors), 1)
        error = plan.action_errors[0]
        self.assertEqual(error['proposal_indexes'], [0])
        self.assertEqual(error['diagnostics'][0]['path'], '$.next_work_orders[0].profile_id')
        self.assertEqual(error['diagnostics'][0]['code'], 'required')
        self.assertIn('missing', error['reason'])
        self.assertEqual(plan.next_work_orders[1].profile_id, 'surface_mapper')


if __name__ == '__main__':
    unittest.main()
