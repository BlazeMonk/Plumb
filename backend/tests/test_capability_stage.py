from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

from plumb.contracts.adaptive_environment import tool_names
from plumb.contracts.capability_stage import MAX_CAPABILITY_BYTES, capability_stage_plan
from plumb.contracts.environment import tool_names_for
from plumb.contracts.host_tools import tool_specs
from plumb.contracts.lab import LabAuthorization
from plumb.kernel.ids import IdSequencer
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.store import KernelStore
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.service.lab import LabService
from plumb.service.lab_effects import operation_effect
from plumb.service.lab_resources import LabCallContext
from plumb.service.tool_runtime import LOCAL_READING_INSTRUCTIONS, HostTools


class CapabilityStageContractTest(unittest.TestCase):
    def test_only_knowledge_script_mounts_are_accepted(self):
        plan = capability_stage_plan('docs/scripts/tooling/run.py')
        self.assertEqual(plan.logical_path, 'docs/scripts/tooling/run.py')
        self.assertEqual(plan.destination_relative_path, 'capabilities/docs/scripts/tooling/run.py')
        self.assertEqual(capability_stage_plan('common/scripts/helper.rb').destination_relative_path,
                         'capabilities/common/scripts/helper.rb')

        for path in (
            '/absolute/script.py', '../escape.py', 'docs/techniques/run.py',
            'common/contract/run.py', 'inputs/script.py', 'docs/scripts', '',
            'docs/scripts//run.py', 'docs/scripts/../run.py',
        ):
            with self.subTest(path=path):
                with self.assertRaises(ValueError):
                    capability_stage_plan(path)

    def test_stage_is_generic_and_exposed_only_with_setup_authority(self):
        setup_grant = {'services': [], 'node': {'allow_setup': True}}
        read_grant = {'services': [], 'node': {'allow_setup': False}}
        self.assertIn('plumb_lab_stage_capability',
                      [row['name'] for row in tool_specs(setup_grant)])
        self.assertNotIn('plumb_lab_stage_capability',
                         [row['name'] for row in tool_specs(read_grant)])
        environments = tool_names({'services': []},
                                   WorkOrder('work', 'task', 'goal', (), 'api_extractor'))
        self.assertIn('plumb_lab_stage_capability', environments)
        self.assertIn('plumb_lab_stage_capability', tool_names_for(
            {'environment_workflow': True},
            WorkOrder('work', 'task', 'goal', (), 'api_extractor')))

    def test_extractor_archive_handoff_receives_host_run(self):
        from plumb.contracts.deployment_policy import policy_from_config
        grant = {
            'environment_workflow': True,
            'deployment_policy': policy_from_config({'research_order': 'deployment_first'}),
            'node': {'allow_setup': True},
        }
        extraction = WorkOrder('wo', 'task', 'goal', (), 'extractor',
                               research_stage='product:0:material_extraction')
        legacy_dynamic_extraction = WorkOrder('wo', 'task', 'goal', (), 'extractor',
                                               research_stage='product:0:dynamic_extraction')
        self.assertIn('plumb_lab_run', tool_names_for(grant, extraction))
        self.assertIn('plumb_lab_run', tool_names_for(grant, legacy_dynamic_extraction))

    def test_prompt_preserves_real_target_discovery(self):
        self.assertIn('plumb_lab_stage_capability(path=...)', LOCAL_READING_INSTRUCTIONS)
        self.assertIn('Do not search the remote node for a knowledge script', LOCAL_READING_INSTRUCTIONS)
        self.assertIn('Target product files', LOCAL_READING_INSTRUCTIONS)
        self.assertIn('plumb_lab_material', LOCAL_READING_INSTRUCTIONS)
        self.assertIn('authorized plumb_lab_run', LOCAL_READING_INSTRUCTIONS)
        self.assertEqual(operation_effect('plumb_lab_stage_capability', {}).shared_or_unknown, True)


class HostCapabilityStageTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.session = self.root / 'sess-1'
        self.knowledge = self.root / 'knowledge'
        (self.knowledge / 'scripts').mkdir(parents=True)
        (self.knowledge / 'scripts' / 'run.py').write_text('print("generic")\n', encoding='utf-8')
        self.session.mkdir()
        (self.session / 'docs').symlink_to(self.knowledge, target_is_directory=True)

    def _request(self):
        return SimpleNamespace(
            task_id='task-1', session_dir=str(self.session),
            allowed_read_roots=(str(self.session), str(self.knowledge)),
            denied_read_paths=(), is_cancelled=lambda: False)

    def test_host_resolves_only_current_knowledge_script(self):
        context = LabCallContext('task-1', 'wo-1', 'agent-1', 'sess-1')
        observed = []

        class Lab:
            def stage_capability(self, task_id, source, *, logical_path,
                                 cancelled=None, context=None):
                snapshot = Path(source)
                data = snapshot.read_bytes()
                observed.append((task_id, logical_path, data, snapshot))
                return {'status': 'succeeded', 'remote_path': '/remote/work/run.py',
                        'files': [{'path': '/remote/work/run.py', 'bytes': len(data)}],
                        'bytes': len(data)}

        host = HostTools.__new__(HostTools)
        host.lab = Lab()
        result = host._stage_capability(self._request(), {'path': 'docs/scripts/run.py'}, context)
        self.assertEqual(result['logical_path'], 'docs/scripts/run.py')
        self.assertEqual(result['remote_path'], '/remote/work/run.py')
        self.assertEqual(result['bytes'], len(b'print("generic")\n'))
        self.assertEqual(observed[0][:2], ('task-1', 'docs/scripts/run.py'))
        self.assertNotEqual(observed[0][3], self.knowledge / 'scripts' / 'run.py')
        self.assertTrue(observed[0][3].parent.name.startswith('plumb-capability-'))

        secret = self.session / 'secret.txt'
        secret.write_text('secret', encoding='utf-8')
        escape = self.knowledge / 'scripts' / 'escape.py'
        escape.symlink_to(secret)
        for path in (
            {'path': 'docs/techniques/run.py'},
            {'path': str(secret)},
            {'path': 'docs/scripts/escape.py'},
            {'path': 'docs/scripts/missing.py'},
        ):
            with self.subTest(path=path):
                with self.assertRaises(ValueError):
                    host._stage_capability(self._request(), path, context)

    def test_oversize_knowledge_file_is_rejected_before_transfer(self):
        context = LabCallContext('task-1', 'wo-1', 'agent-1', 'sess-1')
        large = self.knowledge / 'scripts' / 'large.bin'
        large.write_bytes(b'x' * (MAX_CAPABILITY_BYTES + 1))
        host = HostTools.__new__(HostTools)
        host.lab = object()
        with self.assertRaises(ValueError):
            host._stage_capability(self._request(), {'path': 'docs/scripts/large.bin'}, context)


class LabCapabilityStageTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = KernelStore(Repository(self.root / 'store.db'))
        self.evidence = EvidenceStore(self.root / 'evidence')
        self.ids = IdSequencer()
        self.store.create_task(Task('task-1', 'product', 'goal', '/target', 'simulation_only',
                                    status='running'))
        self.store.create_work_order(WorkOrder('wo-1', 'task-1', 'goal', (), 'api_extractor',
                                               status='running', operation='research'))
        self.store.create_session(Session('sess-1', 'wo-1', 'task-1', 'expert', status='running'))
        class Node:
            node_id = 'lab'
            host = 'lab'
            port = 22
            remote_root = '/home/product'

            def public(self):
                return {'node_id': self.node_id, 'host': self.host, 'port': self.port,
                        'remote_root': self.remote_root}

        self.node = Node()
        self.grant = LabAuthorization('task-1', {'node_id': 'lab', 'host': 'lab', 'port': 22,
                                                 'remote_root': '/home/product'}, (),
                                      allow_setup=True, owner='0123456789abcdef')
        self.store._repo.save('lab_authorizations', 'task-1', self.grant.as_dict(), 0)
        self.source = self.root / 'capability.py'
        self.source.write_bytes(b'print("language-neutral")\n')

    def test_destination_is_host_derived_and_receipt_is_durable(self):
        uploads = []

        @contextmanager
        def transport_factory(_node):
            class Transport:
                runner_protocol = None

                def upload(self, source, destination, *, cancelled=None):
                    source = Path(source)
                    uploads.append((source, destination))
                    return {'status': 'succeeded', 'exit_code': 0, 'stdout': '', 'stderr': '',
                            'cleanup_confirmed': True, 'remote_path': destination,
                            'files': [{'path': destination, 'bytes': source.stat().st_size}]}

            yield Transport()

        service = LabService(store=self.store, evidence=self.evidence, ids=self.ids,
                              node_resolver=lambda _: self.node, transport_factory=transport_factory)
        context = LabCallContext('task-1', 'wo-1', 'agent-1', 'sess-1').held()
        result = service.stage_capability('task-1', self.source,
                                         logical_path='docs/scripts/capability.py', context=context)
        destination = self.grant.session_directory('sess-1') + '/capabilities/docs/scripts/capability.py'
        self.assertEqual(result['status'], 'succeeded')
        self.assertEqual(result['remote_path'], destination)
        self.assertEqual(result['bytes'], len(b'print("language-neutral")\n'))
        self.assertEqual(uploads[0][1], destination)
        self.assertEqual(uploads[0][0], self.source)

        operation = self.store._repo.load('lab_operations', result['operation_id'])[0]
        self.assertEqual(operation['operation'], 'capability_stage')
        self.assertEqual(operation['request']['destination'], destination)
        self.assertEqual(operation['request']['logical_path'], 'docs/scripts/capability.py')
        self.assertNotIn(str(self.source), operation['request'])
        self.assertTrue(operation['cleanup_confirmed'])
        self.assertTrue(operation['duration_s'] >= 0)


if __name__ == '__main__':
    unittest.main()
