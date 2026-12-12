import tempfile
from pathlib import Path
import json
import subprocess
import sys
import unittest
from types import SimpleNamespace

from plumb.adapters.lab_process import execute
from plumb.contracts.lab_processing import plan
from plumb.service.lab import LabService
from plumb.service.lab_effects import PRIVATE_PROCESSING, SHARED_OR_UNKNOWN, operation_effect, run_effect
from plumb.service.lab_resources import LabCallContext
from plumb.service.environment_changes import _changes_environment, active_holds, prepare_repair_refusal
from plumb.service.tool_runtime import HostTools
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.retry_receipts import MUTATING_TOOLS, mutation_receipts


class ToolSchemaContractTest(unittest.TestCase):
    def test_process_tool_schema_stays_a_flat_property_contract(self):
        from plumb.contracts.host_tools import _process_spec
        from plumb.executor.tool_contracts import declared_shapes

        shape = declared_shapes([_process_spec()])['plumb_lab_process']
        self.assertEqual(shape['type'], 'object')
        self.assertEqual(shape['additionalProperties'], False)
        self.assertEqual(shape['required'], ['action', 'source_path'])
        self.assertEqual(shape['properties']['action']['type'], 'string')
        self.assertEqual(shape['properties']['source_path']['type'], 'string')
        self.assertEqual(shape['properties']['output_name']['type'], 'string')
        self.assertNotIn('inputSchema', shape['properties'])
        self.assertNotIsInstance(shape['properties']['action'], str)


class SessionPrivateOperationsTest(unittest.TestCase):
    def test_session_bound_uploads_are_private_without_a_session_staying_exclusive(self):
        context = LabCallContext('task', 'work', 'agent', 'session')
        upload = operation_effect('plumb_lab_upload', {}, context=context)
        stage = operation_effect('plumb_lab_stage_capability', {}, context=context)
        self.assertEqual(upload.classification, PRIVATE_PROCESSING)
        self.assertEqual(stage.classification, PRIVATE_PROCESSING)
        self.assertFalse(upload.requires_exclusive_node)
        self.assertFalse(stage.requires_exclusive_node)
        operator = operation_effect('plumb_lab_upload', {})
        self.assertEqual(operator.classification, SHARED_OR_UNKNOWN)
        self.assertTrue(operator.requires_exclusive_node)

    def test_private_upload_does_not_create_an_environment_hold(self):
        args = {'local_path': '/local/product.zip'}
        private = operation_effect('plumb_lab_upload', args,
                                   context=LabCallContext('task', 'work', 'agent', 'session'))
        self.assertFalse(_changes_environment('plumb_lab_upload', args, effect=private))
        self.assertTrue(_changes_environment('plumb_lab_upload', args))
        with tempfile.TemporaryDirectory() as directory:
            from plumb.kernel.ids import IdSequencer
            from plumb.kernel.store import KernelStore
            from plumb.persistence.repository import Repository
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            store.create_task(Task('task', 'product', 'research', '/product', 'authorized',
                                    status='running'))
            store.append_event('contract', {
                'kind': 'research_execution_contract', 'task_id': 'task',
                'contract': 'research-start-v1', 'goal': 'research',
                'outcome_criteria': ['research'], 'goal_mode': False,
                'created_at': 1, 'recorded_at': 1, 'simulation': True,
            })
            store._repo.save('task_capabilities', 'task', {
                'node': {'node_id': 'fixture', 'host': 'fixture', 'port': 22},
                'research_contract': True,
            }, 0)
            store.create_work_order(WorkOrder('work', 'task', 'process materials', ('materials',),
                                             'api_extractor', status='running',
                                             research_stage='lab:static'))
            store.append_decision('approval', {
                'task_id': 'task', 'by': 'operator', 'disposition': 'approved',
                'created_at': 1, 'simulation': True,
            })
            from plumb.workflow.conductor.impact import work_basis
            session = Session('session', 'work', 'task', 'expert', status='running',
                              lease_owner='owner', lease_expires_at=1_000_000_000_000,
                              heartbeat_at=1)
            store.create_session(session)
            work = store.load_work_order('work').record
            store.append_event('claim', {
                'kind': 'research_work_claimed', 'task_id': 'task',
                'work_order_id': 'work', 'session_id': 'session',
                'lease_owner': 'owner', 'approved_contract': work_basis(work),
                'bound_contract': work_basis(work),
                'action_permit': {'kind': 'ordinary'}, 'simulation': True,
            })
            refusal = prepare_repair_refusal(
                store, IdSequencer(Path(directory) / 'ids.db'), store.load_work_order('work').record,
                'plumb_lab_upload', args, 'call', session_id='session', effect=private)
            self.assertIsNone(refusal)
            self.assertEqual(active_holds(store), [])

    def test_lab_upload_passes_the_context_private_effect_to_the_resource_window(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'material.zip'
            source.write_bytes(b'private input')
            workspace = Path(directory) / 'session'
            service = LabService.__new__(LabService)
            from plumb.kernel.ids import IdSequencer
            service.ids = IdSequencer(path=Path(directory) / 'ids.db')
            service._grant = lambda *_args: (
                SimpleNamespace(task_id='task', allow_setup=True, local_roots=(directory,)),
                SimpleNamespace(public=lambda: {'host': 'fixture', 'port': 22}))
            service._workspace = lambda *_args: str(workspace)
            service._receipt_path = lambda *_args: f'{workspace}/receipt.json'
            service._cancelled = lambda *_args: (lambda: False)
            observed = {}

            def perform(grant, node, operation, request, invoke, **kwargs):
                observed.update(operation=operation, request=request, effect=kwargs['effect'])
                return {'status': 'succeeded'}
            service._perform = perform
            context = LabCallContext('task', 'work', 'agent', 'session')
            LabService.upload(service, 'task', source, context=context)
            self.assertEqual(observed['operation'], 'upload')
            self.assertEqual(observed['effect'].classification, PRIVATE_PROCESSING)
            self.assertTrue(observed['request']['destination'].startswith(str(workspace)))



class FixtureTransport:
    def __init__(self):
        self.generated = ''

    def run(self, command, cwd, **kwargs):
        self.generated = command
        completed = subprocess.run(command, shell=True, cwd='/',
                                   capture_output=True, text=True, timeout=20)
        return {'stdout': completed.stdout, 'stderr': completed.stderr,
                'exit_code': completed.returncode}


class LabProcessingProtectedOperationTest(unittest.TestCase):
    def test_fixed_processing_has_an_explicit_session_private_effect(self):
        effect = operation_effect('plumb_lab_process', {})
        self.assertEqual(effect.classification, PRIVATE_PROCESSING)
        self.assertTrue(effect.private_processing)
        self.assertFalse(effect.source_read)
        self.assertFalse(effect.requires_exclusive_node)
        self.assertFalse(effect.shared_or_unknown)
        unknown = operation_effect('plumb_lab_run', {'command': 'true'})
        self.assertEqual(unknown.classification, SHARED_OR_UNKNOWN)
        self.assertTrue(unknown.requires_exclusive_node)

    def test_fixed_processing_does_not_create_an_environment_change_or_generation(self):
        args = {'action': 'text_search', 'source_path': '/material/source',
                'patterns': ['needle'], 'output_name': 'matches.jsonl'}
        effect = operation_effect('plumb_lab_process', args)
        self.assertFalse(_changes_environment('plumb_lab_process', args))
        host = object.__new__(HostTools)
        request = type('Request', (), {'task_id': 'task'})()
        self.assertEqual(
            HostTools._begin_change(host, request, 'plumb_lab_process', args, 42, effect), 42)

    def test_shared_window_allows_private_processing_but_not_unknown_shell(self):
        service = LabService.__new__(LabService)
        service._perform_owned = lambda *_args, **_kwargs: {'status': 'succeeded'}
        grant = SimpleNamespace(lab_observation=None)
        node = object()
        shared = LabCallContext('task', 'work', 'agent', 'session',
                                resource_held=True, resource_lock='shared')
        process_effect = operation_effect('plumb_lab_process', {})
        LabService._perform(service, grant, node, 'process', {}, None,
                             context=shared, effect=process_effect)
        unknown = run_effect('true')
        with self.assertRaisesRegex(ValueError, 'shared laboratory window'):
            LabService._perform(service, grant, node, 'process', {}, None,
                                 context=shared, effect=unknown)

    def test_private_processing_remains_a_recoverable_mutation_receipt(self):
        self.assertIn('plumb_lab_process', MUTATING_TOOLS)
        # A source read is excluded; a private write must remain visible for recovery.
        from plumb.kernel.ids import IdSequencer
        from plumb.kernel.store import KernelStore
        from plumb.persistence.repository import Repository
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            row = {'task_id': 'task', 'work_order_id': 'work', 'session_id': 'session',
                   'name': 'plumb_lab_process', 'call_id': 'call',
                   'operation_effect': {'classification': PRIVATE_PROCESSING},
                   'status': 'failed', 'result': {'cleanup_confirmed': False}}
            store._repo.save('host_tool_calls', 'record', row, 0)
            self.assertTrue(mutation_receipts(store, 'task', 'work', {'session'}))

    def test_lab_service_sends_a_fixed_process_command_and_consumes_its_summary(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'source'
            source.mkdir()
            (source / 'a.java').write_text('needle\n', encoding='utf-8')
            workspace = Path(directory) / 'session'
            (workspace / 'out').mkdir(parents=True)
            service = LabService.__new__(LabService)
            from plumb.kernel.ids import IdSequencer
            service.ids = IdSequencer(path=Path(directory) / 'ids.db')
            service._grant = lambda *_args: (
                SimpleNamespace(task_id='task', allow_setup=True), SimpleNamespace(python=sys.executable))
            service._workspace = lambda *_args: str(workspace)
            service._receipt_path = lambda *_args: f'{directory}/receipt.json'
            service._runtime = lambda *_args: {'session_id': 'session', 'operation_id': 'operation'}

            def is_cancelled():
                return False
            service._cancelled = lambda *_args: is_cancelled
            observed = {}
            transport = FixtureTransport()

            def perform(_grant, _node, operation, request, invoke, **_kwargs):
                observed.update(operation=operation, request=request)
                result = invoke(transport, 'operation')
                return {'status': 'succeeded', 'cleanup_confirmed': True, **result}

            service._perform = perform
            result = service.process('task', {
                'action': 'text_search', 'source_path': str(source),
                'patterns': ['needle'], 'include_suffixes': ['.java'],
                'output_name': 'matches.jsonl'}, source_roots=[str(source)],
                context=LabCallContext('task', 'work', 'agent', 'session'))
            self.assertEqual(observed['operation'], 'process')
            self.assertEqual(observed['request']['source_path'], str(source))
            self.assertTrue(observed['request']['output_path'].startswith(str(workspace)))
            self.assertEqual(result['status'], 'succeeded')
            self.assertEqual(result['files'], 1)
            self.assertEqual(result['matches'], 1)
            self.assertTrue((workspace / 'out' / 'matches.jsonl').is_file())

    def test_shared_reader_ignores_active_private_processing_and_upload_owners(self):
        with tempfile.TemporaryDirectory() as directory:
            from plumb.contracts.lab import LabAuthorization
            from plumb.executor.base import ExecutorError
            from plumb.kernel.store import KernelStore
            from plumb.persistence.repository import Repository
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            from plumb.kernel.records import Session, Task, WorkOrder
            store.create_task(Task('task', 'fixture', 'research', '/product', 'authorized',
                                    status='running'))
            store.create_work_order(WorkOrder('work', 'task', 'research', (), 'extractor',
                                              status='running', research_stage='lab:static'))
            store.create_session(Session('session', 'work', 'task', 'expert', status='running'))
            store._repo.save('lab_authorizations', 'task',
                             LabAuthorization('task', {'node_id': 'fixture', 'host': 'fixture',
                                                       'port': 22, 'remote_root': '/lab'},
                                              (), owner='fixture').as_dict(), 0)
            store._repo.save('lab_operations', 'running-op', {
                'operation_id': 'running-op', 'task_id': 'task', 'work_order_id': 'work',
                'session_id': 'session', 'agent_id': 'agent', 'node_id': 'fixture',
                'resource': ['fixture', 22], 'operation': 'process', 'status': 'running',
                'cleanup_confirmed': False, 'created_at': 1,
                'operation_effect': {'version': 1, 'classification': PRIVATE_PROCESSING},
            }, 0)
            service = LabService.__new__(LabService)
            service.store = store
            owner = LabCallContext('task', 'work', 'agent', 'session')
            LabService._require_clean(
                service, SimpleNamespace(public=lambda: {'host': 'fixture', 'port': 22}),
                owner, shared=True)
            store._repo.save('lab_operations', 'running-upload', {
                'operation_id': 'running-upload', 'task_id': 'task',
                'work_order_id': 'work', 'session_id': 'session', 'agent_id': 'agent',
                'node_id': 'fixture', 'resource': ['fixture', 22], 'operation': 'upload',
                'status': 'running', 'cleanup_confirmed': False, 'created_at': 1,
                'operation_effect': {'version': 1, 'classification': PRIVATE_PROCESSING},
            }, 0)
            LabService._require_clean(
                service, SimpleNamespace(public=lambda: {'host': 'fixture', 'port': 22}),
                owner, shared=True)

    def test_contract_builder_binds_source_to_work_order_and_output_to_session(self):
        args = {'action': 'text_search',
                'source_path': '/materials/source',
                'patterns': ['needle'],
                'output_name': 'matches.jsonl'}
        fixed = plan(args, source_roots=['/materials/source', '/other/material'],
                     output_root='/private/session/out')
        self.assertEqual(fixed['source_path'], '/materials/source')
        self.assertEqual(fixed['output_path'], '/private/session/out/matches.jsonl')
        with self.assertRaisesRegex(ValueError, 'outside this work order'):
            plan({**args, 'source_path': '/private/session/out/source'},
                 source_roots=['/materials/source'], output_root='/private/session/out')
        with self.assertRaisesRegex(ValueError, 'output_name'):
            plan({**args, 'output_name': '../matches.jsonl'},
                 source_roots=['/materials/source'], output_root='/private/session/out')

    def test_fixed_runner_writes_bounded_jsonl_in_private_output(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'source'
            source.mkdir()
            (source / 'a.java').write_text('needle\nsafe\n', encoding='utf-8')
            (source / 'b.txt').write_text('needle\n', encoding='utf-8')
            output = Path(directory) / 'out' / 'matches.jsonl'
            result = execute({
                'action': 'text_search', 'source_path': str(source),
                'patterns': ['needle'], 'include_suffixes': ['.java'],
                'output_root': str(Path(directory) / 'out'),
                'output_path': str(output), 'case_insensitive': True,
                'max_matches': 10})
            self.assertEqual(result['files'], 1)
            self.assertEqual(result['matches'], 1)
            rows = [json.loads(line) for line in output.read_text(encoding='utf-8').splitlines()]
            self.assertEqual([row['path'] for row in rows], [str(source / 'a.java')])


class RestorationMaterialRootProjectionTest(unittest.TestCase):
    def test_restoration_manifest_exports_its_remote_source_root(self):
        from plumb.kernel.restoration_roots import material_process_roots

        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / 'restored' / 'bundle'
            manifest.mkdir(parents=True)
            (manifest / 'location.json').write_text(json.dumps({
                'coverage_contract': 'restoration-coverage/v3',
                'restored_code_root_abs': '/home/product/task-1/restored',
                'source_root_abs': '/home/product/task-1/restored/src',
            }), encoding='utf-8')
            roots = material_process_roots([str(Path(directory) / 'restored')],
                                           grant={'node': {'remote_root': '/home/product'}})
            self.assertIn(str(Path(directory) / 'restored'), roots)
            self.assertIn('/home/product/task-1/restored', roots)
            self.assertIn('/home/product/task-1/restored/src', roots)

    def test_manifest_symlinks_are_not_projected(self):
        from plumb.kernel.restoration_roots import material_process_roots
        import os

        with tempfile.TemporaryDirectory() as directory:
            regular = Path(directory) / 'regular'
            regular.mkdir()
            target = regular / 'location.json'
            target.write_text(json.dumps({
                'coverage_contract': 'restoration-coverage/v3',
                'source_root_abs': '/home/product/restored/src',
            }), encoding='utf-8')
            linked = Path(directory) / 'linked'
            os.symlink(regular, linked, target_is_directory=True)
            roots = material_process_roots([str(linked)],
                                            grant={'node': {'remote_root': '/home/product'}})
            self.assertEqual(roots, (str(linked),))

    def test_manifest_paths_outside_the_lab_root_are_not_projected(self):
        from plumb.kernel.restoration_roots import material_process_roots

        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / 'location.json'
            manifest.write_text(json.dumps({
                'coverage_contract': 'restoration-coverage/v3',
                'source_root_abs': '/opt/untrusted/src',
            }), encoding='utf-8')
            roots = material_process_roots([str(manifest)],
                                           grant={'node': {'remote_root': '/home/product'}})
            self.assertEqual(roots, (str(manifest),))


class RestorationExactSourceRootProjectionTest(unittest.TestCase):
    def test_process_projection_returns_only_exact_remote_manifest_roots(self):
        from plumb.kernel.restoration_roots import process_source_roots

        with tempfile.TemporaryDirectory() as directory:
            accepted = Path(directory) / 'restored_code'
            for bundle, root in [('bundle-a', '/home/product/task-1/restored/a/src'),
                                 ('bundle-b', '/home/product/task-1/restored/b/src')]:
                manifest = accepted / bundle
                manifest.mkdir(parents=True)
                (manifest / 'location.json').write_text(json.dumps({
                    'coverage_contract': 'restoration-coverage/v3',
                    'source_root_abs': root,
                }), encoding='utf-8')
            roots = process_source_roots(str(accepted),
                                         grant={'node': {'remote_root': '/home/product'}})
            self.assertEqual(roots, ('/home/product/task-1/restored/a/src',
                                     '/home/product/task-1/restored/b/src'))

    def test_process_projection_honors_the_closed_material_root_set(self):
        from plumb.kernel.restoration_roots import process_source_roots

        with tempfile.TemporaryDirectory() as directory:
            accepted = Path(directory) / 'restored_code'
            accepted.mkdir()
            (accepted / 'location.json').write_text(json.dumps({
                'coverage_contract': 'restoration-coverage/v3',
                'source_root_abs': '/home/product/task-1/restored/accepted/src',
            }), encoding='utf-8')
            allowed = (str(accepted), '/home/product/task-1/restored/accepted/src')
            self.assertEqual(process_source_roots(
                str(accepted), grant={'node': {'remote_root': '/home/product'}},
                allowed_roots=allowed),
                ('/home/product/task-1/restored/accepted/src',))

    def test_process_projection_rejects_a_selector_outside_bound_material(self):
        from plumb.kernel.restoration_roots import process_source_roots

        with tempfile.TemporaryDirectory() as directory:
            unbound = Path(directory) / 'unbound'
            unbound.mkdir()
            (unbound / 'location.json').write_text(json.dumps({
                'coverage_contract': 'restoration-coverage/v3',
                'source_root_abs': '/home/product/task-1/restored/accepted/src',
            }), encoding='utf-8')
            self.assertEqual(process_source_roots(
                str(unbound), grant={'node': {'remote_root': '/home/product'}},
                allowed_roots=('/home/product/task-1/restored/accepted/src',)), ())

    def test_process_projection_rejects_manifest_roots_outside_bound_material(self):
        from plumb.kernel.restoration_roots import process_source_roots

        with tempfile.TemporaryDirectory() as directory:
            accepted = Path(directory) / 'restored_code'
            accepted.mkdir()
            (accepted / 'location.json').write_text(json.dumps({
                'coverage_contract': 'restoration-coverage/v3',
                'source_root_abs': '/home/product/unrelated/src',
            }), encoding='utf-8')
            allowed = (str(accepted), '/home/product/task-1/restored/accepted/src')
            self.assertEqual(process_source_roots(
                str(accepted), grant={'node': {'remote_root': '/home/product'}},
                allowed_roots=allowed), ())

    def test_process_projection_does_not_widen_to_top_level_or_common_parent(self):
        from plumb.kernel.restoration_roots import process_source_roots

        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / 'location.json'
            manifest.write_text(json.dumps({
                'coverage_contract': 'restoration-coverage/v3',
                'source_root_abs': '/home/product/task-1/restored/bundle/src',
            }), encoding='utf-8')
            roots = process_source_roots(str(manifest),
                                         grant={'node': {'remote_root': '/home/product'}})
            self.assertEqual(roots, ('/home/product/task-1/restored/bundle/src',))
            self.assertNotEqual(roots[0], '/home/product')
            self.assertNotEqual(roots[0], '/home/product/task-1/restored')

    def test_fixed_plan_authorizes_expanded_roots_against_declared_material(self):
        args = {'action': 'file_inventory',
                'source_path': '/accepted/restored_code',
                'output_name': 'inventory.jsonl'}
        fixed = plan(args, source_roots=['/accepted/restored_code',
                                         '/home/product/task-1/restored/a/src',
                                         '/home/product/task-1/restored/b/src'],
                     output_root='/private/session/out',
                     source_paths=['/home/product/task-1/restored/a/src',
                                   '/home/product/task-1/restored/b/src'])
        self.assertEqual(fixed['source_paths'], [
            '/home/product/task-1/restored/a/src',
            '/home/product/task-1/restored/b/src'])
        with self.assertRaisesRegex(ValueError, 'outside this work order'):
            plan({**args, 'source_path': '/accepted/restored_code'},
                 source_roots=['/accepted/restored_code'],
                 output_root='/private/session/out',
                 source_paths=['/home/product/unrelated/src'])

    def test_host_tools_projects_only_exact_accepted_restoration_roots(self):
        with tempfile.TemporaryDirectory() as directory:
            accepted = Path(directory) / 'restored_code'
            accepted.mkdir()
            source_root = '/home/product/task-1/restored/accepted/src'
            (accepted / 'location.json').write_text(json.dumps({
                'coverage_contract': 'restoration-coverage/v3',
                'restored_code_root_abs': '/home/product/task-1/restored/accepted',
                'source_root_abs': source_root,
            }), encoding='utf-8')

            class Repository:
                @staticmethod
                def load(collection, task_id):
                    self.assertEqual(collection, 'task_capabilities')
                    self.assertEqual(task_id, 'task')
                    return ({'node': {'remote_root': '/home/product'}}, 0)

            class Store:
                def __init__(self):
                    self._repo = Repository()

            class Lab:
                def __init__(self):
                    self.call = None

                def process(self, task_id, arguments, *, source_roots, source_paths, **_kwargs):
                    self.call = {'source_roots': tuple(source_roots),
                                 'source_paths': tuple(source_paths)}
                    return {'status': 'succeeded'}

            host = HostTools.__new__(HostTools)
            host.store = Store()
            host._work = lambda _request: SimpleNamespace(material_requirements=(
                {'access': 'direct', 'source_scope': [str(accepted)]},))
            host.lab = Lab()
            request = SimpleNamespace(task_id='task', is_cancelled=lambda: False)
            context = LabCallContext('task', 'work', 'agent', 'session')
            result = HostTools._lab_call(
                host, request, 'process',
                {'action': 'file_inventory', 'source_path': str(accepted),
                 'output_name': 'inventory.jsonl'}, 'call-id', context)
            self.assertEqual(result['status'], 'succeeded')
            self.assertIn(str(accepted), host.lab.call['source_roots'])
            self.assertIn(source_root, host.lab.call['source_roots'])
            self.assertEqual(host.lab.call['source_paths'], (source_root,))

    def test_lab_service_falls_back_to_a_single_ordinary_source(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'source'
            source.mkdir()
            (source / 'a.java').write_text('needle\n', encoding='utf-8')
            workspace = Path(directory) / 'session'
            (workspace / 'out').mkdir(parents=True)
            service = LabService.__new__(LabService)
            from plumb.kernel.ids import IdSequencer
            service.ids = IdSequencer(path=Path(directory) / 'ids.db')
            grant = SimpleNamespace(task_id='task', allow_setup=True,
                                    as_dict=lambda: {'node': {'remote_root': '/home/product'}})
            service._grant = lambda *_args: (grant, SimpleNamespace(python=sys.executable))
            service._workspace = lambda *_args: str(workspace)
            service._receipt_path = lambda *_args: f'{directory}/receipt.json'
            service._runtime = lambda *_args: {'session_id': 'session', 'operation_id': 'operation'}
            service._cancelled = lambda *_args: lambda: False
            observed = {}

            def perform(_grant, _node, operation, request, invoke, **_kwargs):
                observed.update(operation=operation, request=request)
                return {'status': 'succeeded', **invoke(FixtureTransport(), 'operation')}

            service._perform = perform
            result = service.process('task', {
                'action': 'text_search', 'source_path': str(source),
                'patterns': ['needle'], 'include_suffixes': ['.java'],
                'output_name': 'matches.jsonl'}, source_roots=[str(source)],
                context=LabCallContext('task', 'work', 'agent', 'session'))
            self.assertEqual(observed['request']['source_paths'], [str(source)])
            self.assertEqual(result['status'], 'succeeded')
            self.assertEqual(result['files'], 1)
            self.assertEqual(result['matches'], 1)


if __name__ == '__main__':
    unittest.main()
