"""Lead impact covers running work and ignores volatile progress for static work."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from plumb.kernel.ids import IdSequencer
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.research_contract import bind
from plumb.kernel.store import KernelStore
from plumb.persistence.repository import Repository
from plumb.workflow.conductor.impact import (
    freeze_turn, impact_basis_for, impact_inputs_for,
)


class LeadImpactCandidateAndBasisTest(unittest.TestCase):
    def test_running_work_is_frozen_and_labeled(self):
        with tempfile.TemporaryDirectory() as temp:
            store = KernelStore(Repository(Path(temp) / 'test.db'))
            task = Task('task', 'product', 'goal', 'scope', 'running')
            store.create_task(task)
            bind(store, task, 1)

            pending = WorkOrder('wo-pending', 'task', 'pending goal', ('a',), 'api_extractor')
            running = WorkOrder('wo-running', 'task', 'running goal', ('a',), 'cred_config_hunter',
                                 status='running')
            completed = WorkOrder('wo-completed', 'task', 'completed goal', ('a',), 'sca_analyst',
                                   status='completed')
            for work in (pending, running, completed):
                store.create_work_order(work)

            session = Session('lead-1', 'lead-1', 'task', 'lead', status='running',
                                lease_owner='session:lead-1', lease_expires_at=100,
                                thread_id='thread', turn_id='turn')
            turn = freeze_turn(store, IdSequencer(), session, now=2, interval_s=1)

            self.assertIn('wo-running', turn['candidates'])
            self.assertIn('wo-completed', turn['candidates'])
            self.assertEqual(turn['candidate_states'], {
                'wo-pending': 'pending', 'wo-running': 'running', 'wo-completed': 'completed'
            })

    def test_static_work_ignores_volatile_environment_identity(self):
        static = WorkOrder('wo-static', 'task', 'goal', ('a',), 'api_extractor')
        runtime = WorkOrder('wo-runtime', 'task', 'goal', ('a',), 'surface_mapper')
        basis = {'environment_generation': 1, 'authorization': 'unchanged'}

        self.assertNotIn('environment_generation', impact_basis_for(static, basis))
        self.assertEqual(impact_basis_for(runtime, basis), basis)

    def test_static_work_filters_environment_progress_inputs(self):
        static = WorkOrder('wo-static', 'task', 'goal', ('a',), 'api_extractor')
        runtime = WorkOrder('wo-runtime', 'task', 'goal', ('a',), 'surface_mapper')
        inputs = {('environment', 1), ('result', 'wo-1', 'completed', 'del-1')}

        self.assertEqual(impact_inputs_for(static, inputs), {
            ('result', 'wo-1', 'completed', 'del-1')
        })
        self.assertEqual(impact_inputs_for(runtime, inputs), inputs)
        self.assertEqual(impact_inputs_for(runtime, [['environment', 1]]), {('environment', 1)})

    def test_runtime_environment_generation_change_uses_new_judgment(self):
        from plumb.kernel.records import Session
        from plumb.workflow.conductor.impact_tools import _check_submission

        with tempfile.TemporaryDirectory() as temp:
            store = KernelStore(Repository(Path(temp) / 'test.db'))
            task = Task('task', 'product', 'goal', 'scope', 'running')
            store.create_task(task)
            bind(store, task, 1)
            store.append_decision('op-1', {'by': 'operator', 'task_id': 'task', 'disposition': 'approved'})
            environment = {'task_id': 'task', 'generation': 1, 'material_ready': True}
            store._repo.save('lab_environments', 'task', environment, 0)

            runtime = WorkOrder('wo-runtime', 'task', 'runtime goal', ('a',), 'surface_mapper')
            store.create_work_order(runtime)
            session = Session('lead-1', 'lead-1', 'task', 'lead', lease_owner='session:lead-1',
                               lease_expires_at=100, thread_id='thread', turn_id='turn')
            store.create_session(session)
            turn = freeze_turn(store, IdSequencer(), session, now=2, interval_s=1)

            environment['generation'] = 2
            store._repo.save('lab_environments', 'task', environment, 1)

            unknown = [{'work_order_id': 'wo-runtime', 'disposition': 'unknown', 'reason': 'runtime generation moved'}]
            unaffected = [{'work_order_id': 'wo-runtime', 'disposition': 'unaffected', 'reason': 'unchanged'}]
            with patch('plumb.workflow.conductor.impact_tools.hard_wait', lambda _store, _task_id: False):
                self.assertIsNone(_check_submission(store, session, turn,
                                                     {'planning_turn_id': turn['id'], 'classifications': unknown}, 3))
                with self.assertRaisesRegex(ValueError, "classify this work 'affected' or 'unknown'"):
                    _check_submission(store, session, turn,
                                      {'planning_turn_id': turn['id'], 'classifications': unaffected}, 4)


if __name__ == '__main__':
    unittest.main()
