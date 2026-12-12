"""Bind planning material scopes to exact accepted paths without broadening authorization."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from plumb.kernel.environment_dispatch import dispatch_ready
from plumb.contracts.material_requirement import material_requirements
from plumb.kernel import statuses
from plumb.kernel.execution import execution_block_reason
from plumb.kernel.loop import RoundResult
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.ids import IdSequencer
from plumb.kernel.store import KernelStore, Stored
from plumb.persistence.repository import Repository
from plumb.workflow.conductor.goal import _admitted_work_remains
from plumb.workflow.conductor.planning_inputs import retry_inputs
from plumb.workflow.conductor.planning_status import (
    record_problem,
)
from plumb.workflow.conductor.planning_wait import (
    dispatch_admitted_work, wait_for_current_problem,
)
from plumb.workflow.conductor.plan_correction import (
    correction_pending,
)
from plumb.workflow.conductor.lead_taskpack import _plan_contract_lines
from plumb.workflow.conductor.plan_correction import correction_brief

ACCEPTANCE = ('Deliver a material-bound result.',)
RUNNING = statuses.RUNNING
PENDING = statuses.PENDING
COMPLETED = statuses.COMPLETED
BLOCKED = statuses.BLOCKED
SESSION_RUNNING = statuses.SESSION_RUNNING
SESSION_FINISHED = statuses.SESSION_FINISHED


class PlanningMaterialScopeRepairTest(unittest.TestCase):
    def test_source_scope_rejection_reports_exact_bad_value_and_archive_member_boundary(self):
        row = {
            'request_id': 'req-1',
            'source_refs': [],
            'criterion_ids': list(ACCEPTANCE),
            'source_scope': ['10.10.10.1:/target', '/accepted/input.tar', './nested/module.jar'],
            'representation': 'files',
            'coverage': [],
            'access': 'direct',
        }
        with self.assertRaises(ValueError) as raised:
            material_requirements([row], ACCEPTANCE)
        diagnostic = raised.exception.diagnostics[0]
        self.assertEqual(
            diagnostic['message'],
            'Material source_scope must use absolute POSIX paths without traversal. '
            'Archive-relative member selectors are fixed prerequisite parameters, not source_scope.')
        self.assertEqual(diagnostic['actual_source_scope'], row['source_scope'])

    def test_plan_prompt_is_concise_and_port_driven(self):
        contract = '\n'.join(_plan_contract_lines(None))
        self.assertIn('port_planner_view', contract)
        self.assertIn('default cleanly when omitted', contract)
        self.assertLess(len(contract), 2500)

    def test_candidate_projection_publishes_exact_index_and_artifact_paths(self):
        from plumb.kernel import product_material_index as module

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = KernelStore(Repository(root / 'store.db'))
            store.create_task(Task('task-1', 'generic-product', 'goal', 'scope', 'simulation_only'))
            sessions = store.sessions_root / 'generic-product' / 'materials'
            sessions.mkdir(parents=True)
            (sessions / 'index.json').write_text(json.dumps({
                'version': 1,
                'product_id': 'generic-product',
                'entries': [{
                    'key': 'runtime.current',
                    'name': 'Current runtime',
                    'type': 'runtime_environment',
                    'status': 'available',
                    'absolute_path': '/controller/runtime.json',
                    'source': {
                        'task_id': 'task-1',
                        'work_order_id': 'wo-common',
                        'session_id': 'sess-common',
                        'delivery_id': 'del-common',
                        'artifact_ref': 'sess-common-artifact-1',
                    },
                    'evidence_refs': ['host-observation-1'],
                    'note': '',
                }],
            }), encoding='utf-8')
            catalog = {'accepted_materials': [{
                'source': {
                    'task_id': 'task-1',
                    'work_order_id': 'wo-depot',
                    'session_id': 'sess-depot',
                    'delivery_id': 'del-depot',
                },
                'expert_id': 'generic_depot',
                'goal': 'Produce a generic artifact',
                'output_absolute_path_hints': [],
                'artifacts': [{
                    'relative_path': 'artifact_location.json',
                    'absolute_path_hints': ['/experiment/artifact.tar.gz'],
                }],
            }]}
            with mock.patch.object(module, 'product_material_catalog', return_value=catalog):
                projection = module.accepted_material_scope_candidates(store, 'task-1')
            paths = {row['absolute_path'] for row in projection['candidates']}
            self.assertIn('/controller/runtime.json', paths)
            self.assertIn('/experiment/artifact.tar.gz', paths)
            self.assertNotIn('10.10.10.1:/target', paths)
            index_row = next(row for row in projection['candidates']
                            if row['origin'] == 'published_index')
            self.assertEqual(index_row['key'], 'runtime.current')

    def test_correction_feedback_includes_machine_readable_candidates(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = KernelStore(Repository(root / 'store.db'))
            store.create_task(Task(
                'task-1', 'generic-product', 'goal', 'scope', 'simulation_only'))
            sessions = store.sessions_root / 'generic-product' / 'materials'
            sessions.mkdir(parents=True)
            (sessions / 'index.json').write_text(json.dumps({
                'version': 1, 'product_id': 'generic-product',
                'entries': [{
                    'key': 'baseline.generic', 'name': 'Accepted baseline',
                    'type': 'architecture', 'status': 'available',
                    'absolute_path': '/accepted/generic-baseline.json',
                    'source': {'task_id': 'task-1', 'work_order_id': 'wo-1',
                               'session_id': 'sess-1', 'delivery_id': 'del-1',
                               'artifact_ref': 'sess-1-artifact-1'},
                    'evidence_refs': ['host-observation-2'], 'note': '',
                }],
            }), encoding='utf-8')
            state = {
                'task_id': 'task-1', 'session_id': 'lead-1', 'state': 'exhausted',
                'attempts': 2, 'errors': [], 'results': [], 'note_count': 0,
                'user_inputs': [], 'planning_input_ids': [], 'review_only': False,
                'diagnostics': [{
                    'path': '$.next_work_orders[0].material_requirements[0].source_scope',
                    'code': 'material_requirement', 'message': 'bad path',
                }],
                'reason': 'planning_protocol_blocked',
            }
            store._repo.save('planning_corrections', 'task-1', state, 0)
            feedback = correction_brief(store, 'task-1')
            self.assertIn('Planning source_scope candidates:', feedback)
            self.assertIn('/accepted/generic-baseline.json', feedback)
            self.assertIn(
                'Archive-relative member selectors are fixed prerequisite parameters:', feedback)
            self.assertIn('do not convert them to absolute material paths', feedback)
            self.assertIn('not an authorization expansion', feedback)

    def test_correction_candidates_also_use_wrapped_upstream_source_scope_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            store.create_task(Task('task-1', 'generic-product', 'goal', 'scope', 'simulation_only'))
            state = {
                'task_id': 'task-1', 'session_id': 'lead-1', 'state': 'pending',
                'attempts': 0, 'errors': [], 'results': [], 'note_count': 0,
                'user_inputs': [], 'planning_input_ids': [], 'review_only': False,
                'diagnostics': [{
                    'path': '$.environment_responsibilities[0].work_order_index',
                    'upstream_path': '$.next_work_orders[0].material_requirements[0].source_scope',
                    'code': 'proposal_rejected', 'message': 'bad source path',
                }],
                'reason': 'bad source path',
            }
            store._repo.save('planning_corrections', 'task-1', state, 0)
            feedback = correction_brief(store, 'task-1')
            self.assertIn('Planning source_scope candidates:', feedback)

    def test_planning_failure_does_not_treat_pending_admitted_work_as_no_work(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            store.create_task(Task(
                'task-1', 'generic-product', 'goal', 'scope', 'simulation_only'))
            self.assertFalse(_admitted_work_remains(store, 'task-1'))
            store.create_work_order(WorkOrder(
                'wo-1', 'task-1', 'Previously admitted research', ACCEPTANCE,
                'generic_researcher', status='pending', operation='research',
                research_stage=''))
            self.assertTrue(_admitted_work_remains(store, 'task-1'))


if __name__ == '__main__':
    unittest.main()


class _WalkingKernel:
    def __init__(self, store):
        self.store = store
        self._clock = SimpleNamespace(now=lambda: 100.0)
        self.waited = False

    def collect_completed(self, task_id):
        return None

    def has_active(self, task_id):
        return any(row.record.status == SESSION_RUNNING
                   for row in self.store.list_inflight_sessions()
                   if row.record.task_id == task_id)

    def wait_for_activity(self, task_id):
        self.waited = True


class _FailFastConductor:
    """Minimal walker for the persisted planning-failure to admission-failure boundary."""

    def __init__(self, store, *, dispatch=True):
        self._store = store
        self._ids = IdSequencer()
        self._ids.seed('evt', 1)
        self._kernel = _WalkingKernel(store)
        self._dispatch = dispatch
        self._supervision_interval_s = 60
        self.calls = 0

    def _planning_input_snapshot(self, store, task_id):
        return frozenset()

    def _supervise_active(self, task_id):
        return None

    def _kernel_has_active(self, task_id):
        return any(row.record.status == SESSION_RUNNING
                   for row in self._store.list_pending_work_orders(task_id))

    def dispatch_batch(self, task_id, *, before_plan_inputs=None, admission_guard=None):
        self.calls += 1
        if not self._dispatch:
            raise AssertionError('dispatch_batch must not be called')
        pending = self._store.list_pending_work_orders(task_id)
        if not pending or execution_block_reason(self._store, task_id):
            return RoundResult()
        row = pending[0]
        if not dispatch_ready(self._store, row.record):
            return RoundResult()
        if admission_guard is not None and not admission_guard(self._store, row.record):
            return RoundResult()
        running = row.record.with_status(RUNNING).with_attempt()
        self._store.save_work_order(Stored(running, row.revision))
        self._store.create_session(Session('sess-1', running.work_order_id, task_id, 'expert'))
        return RoundResult(dispatched=(running.work_order_id,), waiting=True)


def _exhausted_planning_context(store, task_id='task-admitted'):
    store.create_task(Task(task_id, 'generic-product', 'goal', 'scope', 'simulation_only',
                            status=RUNNING))
    record_problem(store, IdSequencer(), task_id, 'lead-1', 'invalid plan', 100.0,
                   kind='planning_rejected')
    store._repo.save('planning_corrections', task_id, {
        'task_id': task_id, 'session_id': 'lead-1', 'state': 'exhausted', 'attempts': 2,
        'errors': [], 'results': [], 'note_count': 0, 'user_inputs': [],
        'planning_input_ids': [], 'review_only': False, 'diagnostics': [],
        'reason': 'planning_protocol_blocked: invalid plan',
    }, 0)


class PlanningFailureExecutionContinuationTest(unittest.TestCase):
    def test_exhausted_planner_still_executes_admitted_work_and_settles_to_bounded_stop(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            _exhausted_planning_context(store)
            store.create_work_order(WorkOrder(
                'wo-admitted', 'task-admitted', 'Previously admitted research', ACCEPTANCE,
                'generic_researcher', operation='research'))
            conductor = _FailFastConductor(store)

            self.assertTrue(dispatch_admitted_work(conductor, 'task-admitted'))
            work = store.load_work_order('wo-admitted')
            self.assertEqual(work.record.status, RUNNING)
            self.assertEqual(work.record.attempts, 1)
            self.assertEqual(store.load_session('sess-1').record.status, SESSION_RUNNING)
            self.assertEqual(conductor.calls, 1)

            # The ordinary completion settlement reaches the coordinator with no futher executable
            # work. Planning remains fenced; execution must not turn into a busy loop.
            store.save_work_order(Stored(work.record.with_status(COMPLETED), work.revision))
            session = store.load_session('sess-1')
            store.save_session(Stored(session.record.with_status(SESSION_FINISHED).released(),
                                       session.revision))
            self.assertTrue(wait_for_current_problem(conductor, 'task-admitted',
                                                      allow_admitted_work=True))
            self.assertEqual(store.load_task('task-admitted').record.status, RUNNING)
            correction, _ = store._repo.load('planning_corrections', 'task-admitted')
            self.assertEqual(correction['state'], 'superseded')
            self.assertFalse(correction_pending(store, 'task-admitted'))
            self.assertEqual(conductor.calls, 1)

    def test_exhausted_planner_rejects_new_basis_instead_of_dispatching_old_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            _exhausted_planning_context(store)
            store.create_work_order(WorkOrder(
                'wo-admitted', 'task-admitted', 'Previously admitted research', ACCEPTANCE,
                'generic_researcher', operation='research'))
            store.append_decision('dec-new-input', {
                'by': 'operator', 'task_id': 'task-admitted', 'note': 'new plan basis'})
            conductor = _FailFastConductor(store, dispatch=False)
            self.assertFalse(dispatch_admitted_work(conductor, 'task-admitted'))
            self.assertEqual(conductor.calls, 0)
            self.assertIn(('note', 0), retry_inputs(store, 'task-admitted'))

    def test_unresolved_dependency_or_active_work_is_not_dispatched_or_cancelled(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            _exhausted_planning_context(store)
            store.create_work_order(WorkOrder(
                'wo-missing', 'task-admitted', 'Upstream still blocked', ACCEPTANCE,
                'generic_producer', operation='research', status=BLOCKED))
            store.create_work_order(WorkOrder(
                'wo-blocked', 'task-admitted', 'Dependency still missing', ACCEPTANCE,
                'generic_researcher', operation='research', depends_on=('wo-missing',)))
            conductor = _FailFastConductor(store, dispatch=False)
            self.assertFalse(dispatch_admitted_work(conductor, 'task-admitted'))
            self.assertEqual(conductor.calls, 0)
            self.assertEqual(store.load_task('task-admitted').record.status, RUNNING)

            # An already-running expert is a wake source, not collateral of the planner failure.
            store.create_work_order(WorkOrder(
                'wo-active', 'task-admitted', 'Active research', ACCEPTANCE,
                'generic_researcher', operation='research'))
            work = store.load_work_order('wo-active')
            store.save_work_order(Stored(work.record.with_status(RUNNING), work.revision))
            store.create_session(Session('sess-active', 'wo-active', 'task-admitted', 'expert'))
            result = wait_for_current_problem(conductor, 'task-admitted',
                                              allow_admitted_work=True)
            self.assertTrue(result)
            self.assertEqual(store.load_session('sess-active').record.status, SESSION_RUNNING)
            self.assertEqual(store.load_task('task-admitted').record.status, RUNNING)
            self.assertEqual(conductor.calls, 0)
            self.assertEqual(store.load_work_order('wo-active').record.status, RUNNING)

    def test_correction_must_be_exhausted_for_execution_continuation(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            _exhausted_planning_context(store)
            store._repo.save('planning_corrections', 'task-admitted', {
                'task_id': 'task-admitted', 'session_id': 'lead-1', 'state': 'pending',
                'attempts': 1, 'errors': [], 'results': [], 'note_count': 0,
                'user_inputs': [], 'planning_input_ids': [], 'review_only': False,
                'diagnostics': [], 'reason': 'repair the plan',
            }, 1)
            store.create_work_order(WorkOrder(
                'wo-admitted', 'task-admitted', 'Previously admitted research', ACCEPTANCE,
                'generic_researcher', operation='research'))
            conductor = _FailFastConductor(store, dispatch=False)
            self.assertFalse(dispatch_admitted_work(conductor, 'task-admitted'))
            self.assertEqual(conductor.calls, 0)
            self.assertTrue(correction_pending(store, 'task-admitted'))
            self.assertEqual(store.load_work_order('wo-admitted').record.status, PENDING)
