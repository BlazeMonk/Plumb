import json
import os
import tarfile
import tempfile
import zipfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from plumb.adapters import preparation_runner
from plumb.adapters.lab_ssh import SSHLab
from plumb.persistence.evidence_store import EvidenceStore
from plumb.service.prerequisite_results import capture_result
from plumb.workflow.prerequisites import _capability_gap
from plumb.contracts.prerequisite import (
    ACTIONS, REPRESENTATIONS, parameter_schema, prerequisite_specs, validate_parameters,
)
from plumb.service.prerequisites import PrerequisiteService


class CfrBatchPreparationTest(unittest.TestCase):
    def _archive_with_jars(self, root, class_counts):
        jar_paths = []
        for index, count in enumerate(class_counts):
            jar_path = root / 'carriers' / f'app{index}.jar'
            jar_path.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(jar_path, 'w') as jar:
                for class_index in range(count):
                    jar.writestr(f'com/example/C{class_index}.class', b'\xca\xfe\xba\xbe')
            jar_paths.append(jar_path)
        archive_path = root / 'source.tar.gz'
        with tarfile.open(archive_path, 'w:gz') as archive:
            for index, jar_path in enumerate(jar_paths):
                archive.add(jar_path, arcname=f'carriers/app{index}.jar')
        return archive_path, jar_paths

    def _archive_with_jar(self, root):
        archive_path, jar_paths = self._archive_with_jars(root, [1])
        return archive_path, jar_paths[0]

    def test_cfr_batch_is_a_fixed_source_transform(self):
        self.assertIn('cfr_batch', ACTIONS)
        self.assertEqual(REPRESENTATIONS['cfr_batch'], 'source_text')

        def spec(_name, description, parameters, _arguments):
            return {'name': _name, 'description': description}

        description = prerequisite_specs(spec)[0]['description']
        self.assertIn('cfr_batch {path:absolute archive,members:[exact JVM archive carriers]}', description)
        self.assertIn('CFR 0.152', description)

    def test_cfr_batch_parameters_reject_unknown_and_non_jvm_members(self):
        parameters = {'path': '/home/product/source.tar.gz', 'members': ['carriers/app0.jar']}
        self.assertEqual(validate_parameters('cfr_batch', parameters), parameters)
        with self.assertRaisesRegex(ValueError, 'Fixed action parameters do not match cfr_batch'):
            validate_parameters('cfr_batch', {**parameters, 'workers': 16})
        with self.assertRaisesRegex(ValueError, 'safe JVM archive carriers'):
            validate_parameters('cfr_batch', {
                'path': '/home/product/source.tar.gz',
                'members': ['carriers/app.zip'],
            })
        with self.assertRaisesRegex(ValueError, 'Archive/source-map names must be relative'):
            validate_parameters('cfr_batch', {
                'path': '/home/product/source.tar.gz',
                'members': ['../carriers/app.jar'],
            })

    def test_fixed_tool_gate_covers_cfr_batch(self):
        self.assertIsNone(PrerequisiteService._missing_trusted_tool(
            'cfr_batch', {'cfr': {'path': '/opt/cfr.jar', 'version': '0.152'}}))
        self.assertIsNotNone(PrerequisiteService._missing_trusted_tool(
            'cfr_batch', {'cfr': {'path': '/opt/cfr.jar', 'version': '0.153'}}))

    def test_cfr_batch_policy_serializes_large_carriers_and_grows_bounded_timeout(self):
        normal = preparation_runner.cfr_batch_policy({'a': {'class_files': 100}, 'b': {'class_files': 5}})
        self.assertFalse(normal['large_carrier'])
        self.assertEqual(normal['workers'], 2)
        self.assertEqual(normal['timeout_s'], preparation_runner.CFR_BATCH_TIMEOUT_S)

        large = preparation_runner.cfr_batch_policy({'a': {'class_files': 1500}, 'b': {'class_files': 100}})
        self.assertTrue(large['large_carrier'])
        self.assertEqual(large['workers'], 1)
        self.assertGreater(large['timeout_s'], preparation_runner.CFR_BATCH_TIMEOUT_S)
        self.assertLessEqual(large['timeout_s'], preparation_runner.CFR_BATCH_TIMEOUT_MAX_S)
        self.assertEqual(large['jvm_xmx'], preparation_runner.CFR_BATCH_JVM_XMX)

    def test_cfr_batch_decompiles_exact_archive_members_without_a_shell(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            archive_path, _ = self._archive_with_jar(root)

            def fake_cfr(argv, **_kwargs):
                output_dir = Path(argv[-1])
                output_dir.mkdir(parents=True, exist_ok=True)
                source_path = output_dir / 'com' / 'example' / 'App.java'
                source_path.parent.mkdir(parents=True, exist_ok=True)
                source_path.write_text(
                    'package com.example; final class App {}', encoding='utf-8')
                return SimpleNamespace(returncode=0, stdout=b'', stderr=b'')

            request = {
                'action_kind': 'cfr_batch',
                'parameters': {'path': str(archive_path), 'members': ['carriers/app0.jar']},
                'source_root': str(root), 'workspace_root': str(root),
                'output_root': str(root / 'out'),
            }

            def fake_cfr_carrier(member, material, _executable, output_root, *, timeout_s, jvm_xmx):
                destination = Path(str(preparation_runner.member_path(member, output_root, archive_member=True)) + '.src')
                destination.mkdir(parents=True, exist_ok=True)
                source_path = destination / 'com' / 'example' / 'App.java'
                source_path.parent.mkdir(parents=True, exist_ok=True)
                source_path.write_text('package com.example; final class App {}', encoding='utf-8')
                return {
                    'member': member, 'source_path': material['path'], 'output_root': str(destination),
                    'class_files': material.get('class_files'), 'java_files': 1,
                    'status': 'completed', 'timeout_s': timeout_s, 'exit_code': 0,
                }

            with patch.object(preparation_runner, 'trusted_cfr', return_value=Path('/opt/cfr-0.152.jar')), \
                    patch.object(preparation_runner, '_run_cfr_carrier', side_effect=fake_cfr_carrier):
                result = preparation_runner.execute(request)
            self.assertEqual(result['status'], 'succeeded')
            self.assertEqual(result['completed'], 1)
            self.assertEqual(result['failed'], 0)
            self.assertEqual(result['timed_out'], 0)
            self.assertEqual(result['not_attempted'], 0)
            self.assertEqual(result['tool_name'], 'cfr')
            self.assertFalse(result['policy']['large_carrier'])
            self.assertEqual(result['tool_version'], '0.152')
            self.assertIn('decompiled-source', result['source_root'])
            for name in ('cfr_batch_manifest.json', 'cfr_batch_coverage.jsonl',
                         'cfr_batch_source_root.json'):
                relative = next(event for event in result['files'] if event['name'] == name)
                self.assertEqual(relative['bytes'], (Path(relative['path'])).stat().st_size)
                self.assertTrue(Path(relative['path']).is_file())
            manifest_path = Path(next(event['path'] for event in result['files']
                                       if event['name'] == 'cfr_batch_manifest.json'))
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
            self.assertEqual(manifest['completed'], 1)
            self.assertEqual(manifest['tool_version'], '0.152')
            self.assertEqual(manifest['rows'][0]['member'], 'carriers/app0.jar')
            self.assertEqual(manifest['policy']['version'], 1)
            self.assertEqual(manifest['rows'][0]['java_files'], 1)
            self.assertTrue(manifest['semantic_equivalence_verified'] is False)


    def test_large_carrier_is_sharded_into_bounded_sub_jars(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            archive_path, _ = self._archive_with_jars(root, [1500, 100])
            members = ['carriers/app0.jar', 'carriers/app1.jar']
            request = {
                'action_kind': 'cfr_batch',
                'parameters': {'path': str(archive_path), 'members': members},
                'source_root': str(root),
                'workspace_root': str(root),
                'output_root': str(root / 'out'),
                'trusted_tools': {'cfr': {'path': '/opt/cfr.jar', 'version': '0.152'}},
            }

            def fake_run(member, material, executable, output_root, *, timeout_s, jvm_xmx):
                return {
                    'member': member,
                    'original_member': material['original_member'],
                    'source_path': material.get('source_path', material['path']),
                    'shard_path': material['path'],
                    'output_root': '/tmp/mock-out',
                    'class_files': material.get('class_files'),
                    'java_files': material.get('class_files') or 0,
                    'status': 'completed',
                    'timeout_s': timeout_s,
                    'shard_index': material.get('shard_index'),
                    'shard_count': material.get('shard_count'),
                }

            with patch.object(preparation_runner, 'trusted_cfr', return_value=Path('/opt/cfr-0.152.jar')),                     patch.object(preparation_runner, '_run_cfr_carrier', side_effect=fake_run):
                result = preparation_runner.execute(request)
            self.assertEqual(result['status'], 'succeeded')
            self.assertTrue(result['policy']['sharded'])
            self.assertEqual(result['policy']['shard_class_limit'], preparation_runner.CFR_BATCH_SHARD_CLASSES)
            self.assertEqual(result['completed'], 2)
            row = next(row for row in result['rows'] if row['member'] in members)
            expected_shards = (1500 + preparation_runner.CFR_BATCH_SHARD_CLASSES - 1) // preparation_runner.CFR_BATCH_SHARD_CLASSES
            self.assertEqual(len(row['shards']), expected_shards)
            self.assertEqual(
                sum(row['class_files'] for row in row['shards']),
                1500,
            )

    def test_cfr_batch_uses_serial_worker_guard_for_large_carriers(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            archive_path, _ = self._archive_with_jars(root, [1500, 100])
            members = ['carriers/app0.jar', 'carriers/app1.jar']
            request = {
                'action_kind': 'cfr_batch',
                'parameters': {'path': str(archive_path), 'members': members},
                'source_root': str(root), 'workspace_root': str(root),
                'output_root': str(root / 'out'),
            }
            observed_workers = []

            class RecordingExecutor(preparation_runner.ThreadPoolExecutor):
                def __init__(self, max_workers=None, **kwargs):
                    observed_workers.append(max_workers)
                    super().__init__(max_workers=max_workers, **kwargs)

            def fake_cfr_carrier(member, material, _executable, output_root, *, timeout_s, jvm_xmx):
                return {
                    'member': member, 'source_path': material['path'],
                    'output_root': str(output_root), 'class_files': material.get('class_files'),
                    'java_files': 0, 'status': 'completed', 'timeout_s': timeout_s, 'exit_code': 0,
                }

            with patch.object(preparation_runner, 'trusted_cfr', return_value=Path('/opt/cfr-0.152.jar')), \
                    patch.object(preparation_runner, 'ThreadPoolExecutor', RecordingExecutor), \
                    patch.object(preparation_runner, '_run_cfr_carrier', side_effect=fake_cfr_carrier):
                result = preparation_runner.execute(request)
            self.assertEqual(result['status'], 'succeeded')
            self.assertTrue(result['policy']['large_carrier'])
            self.assertEqual(result['policy']['workers'], 1)
            self.assertEqual(observed_workers, [1])
            self.assertGreater(result['policy']['timeout_s'], preparation_runner.CFR_BATCH_TIMEOUT_S)
            self.assertEqual(result['completed'], 2)
            self.assertEqual([row['member'] for row in result['rows']], members)

    def _archive_with_resource_only_carrier(self, root, carrier_bytes):
        jar_path = root / 'carriers' / 'app0.jar'
        jar_path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(jar_path, 'w', compression=zipfile.ZIP_DEFLATED) as jar:
            jar.writestr('resources/payload.bin', os.urandom(carrier_bytes))
        archive_path = root / 'source.tar.gz'
        with tarfile.open(archive_path, 'w:gz') as archive:
            archive.add(jar_path, arcname='carriers/app0.jar')
        return archive_path

    def _request(self, root, archive_path, member='carriers/app0.jar'):
        return {
            'action_kind': 'cfr_batch',
            'parameters': {'path': str(archive_path), 'members': [member]},
            'source_root': str(root), 'workspace_root': str(root),
            'output_root': str(root / 'out'),
            'trusted_tools': {'cfr': {'path': '/opt/cfr.jar', 'version': '0.152'}},
        }

    def test_cfr_batch_has_independent_bounded_carrier_staging_budget(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            archive_path = self._archive_with_resource_only_carrier(root, 3 * 1024 * 1024 // 2)
            request = self._request(root, archive_path)

            with patch.object(preparation_runner, 'MAX_DISK_FILE', 1024), \
                    patch.object(preparation_runner, 'CFR_BATCH_CARRIER_DISK_FILE', 2 * 1024 * 1024), \
                    patch.object(preparation_runner, 'trusted_cfr', return_value=Path('/opt/cfr.jar')), \
                    patch.object(preparation_runner, '_run_cfr_carrier') as run:
                result = preparation_runner.execute(request)

            self.assertEqual(result['status'], 'succeeded')
            run.assert_not_called()
            self.assertEqual(result['completed'], 0)
            self.assertEqual(result['no_direct_jvm_classes'], 1)
            row = result['rows'][0]
            self.assertEqual(row['class_files'], 0)
            self.assertEqual(row['java_files'], 0)
            self.assertIsNone(row['output_root'])
            self.assertEqual(row['shards'][0]['classification'], 'no_direct_jvm_classes')
            self.assertFalse(row['shards'][0]['decompilation_attempted'])
            manifest_path = Path(next(item['path'] for item in result['files']
                                      if item['name'] == 'cfr_batch_manifest.json'))
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
            self.assertEqual(manifest['no_direct_jvm_classes'], 1)
            self.assertEqual(manifest['policy']['carrier_disk_file_limit_bytes'], 2 * 1024 * 1024)
            self.assertEqual(manifest['policy']['shard_bytes_limit'], preparation_runner.CFR_BATCH_SHARD_FILE_BYTES)

    def test_cfr_batch_rejects_carriers_above_its_own_staging_limit_before_staging(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            archive_path = self._archive_with_resource_only_carrier(root, 3 * 1024 * 1024)
            request = self._request(root, archive_path)

            with patch.object(preparation_runner, 'CFR_BATCH_CARRIER_DISK_FILE', 2 * 1024 * 1024), \
                    patch.object(preparation_runner, 'trusted_cfr', return_value=Path('/opt/cfr.jar')), \
                    patch.object(preparation_runner, '_run_cfr_carrier') as run:
                result = preparation_runner.execute(request)

            run.assert_not_called()
            self.assertEqual(result['status'], 'blocked')
            self.assertEqual(result['blocker_code'], 'cfr_batch_carrier_limit')
            self.assertEqual(result['constraint_issue']['limit_bytes'], 2 * 1024 * 1024)
            staged = Path(request['output_root']) / 'staged-carriers'
            self.assertFalse(staged.exists() and any(staged.iterdir()))

    def test_large_carrier_shards_respect_class_count_and_uncompressed_byte_budget(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            jar_path = root / 'carriers' / 'app0.jar'
            jar_path.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(jar_path, 'w', compression=zipfile.ZIP_DEFLATED) as jar:
                for class_index in range(12):
                    jar.writestr(f'C{class_index}.class', b'\0' * 20)
            archive_path = root / 'source.tar.gz'
            with tarfile.open(archive_path, 'w:gz') as archive:
                archive.add(jar_path, arcname='carriers/app0.jar')
            request = self._request(root, archive_path)

            with patch.object(preparation_runner, 'CFR_BATCH_LARGE_CLASS_THRESHOLD', 10), \
                    patch.object(preparation_runner, 'CFR_BATCH_SHARD_CLASSES', 100), \
                    patch.object(preparation_runner, 'CFR_BATCH_SHARD_CLASS_BYTES', 100), \
                    patch.object(preparation_runner, 'CFR_BATCH_SHARD_FILE_BYTES', 1024), \
                    patch.object(preparation_runner, 'trusted_cfr', return_value=Path('/opt/cfr.jar')), \
                    patch.object(preparation_runner, '_run_cfr_carrier',
                                 side_effect=lambda member, material, *args, **kwargs: {
                                     'member': member, 'original_member': material.get('original_member', member),
                                     'source_path': material.get('source_path', material['path']),
                                     'shard_path': material['path'], 'output_root': '/tmp/mock',
                                     'class_files': material['class_files'], 'java_files': material['class_files'],
                                     'class_uncompressed_bytes': material.get('class_uncompressed_bytes'),
                                     'status': 'completed', 'timeout_s': kwargs['timeout_s'],
                                 }):
                result = preparation_runner.execute(request)

            shards = result['rows'][0]['shards']
            self.assertEqual(result['status'], 'succeeded')
            self.assertEqual(len(shards), 3)
            self.assertTrue(all(Path(shard['shard_path']).stat().st_size <= 1024 for shard in shards))
            self.assertEqual([sum(shard['class_files'] for shard in shards),
                             sum(shard.get('class_uncompressed_bytes', 0) for shard in shards)],
                             [12, 12 * 20])
            self.assertTrue(all(shard['class_files'] <= 8 for shard in shards))
            self.assertTrue(all(shard.get('class_uncompressed_bytes', 0) <= 100 for shard in shards))
            self.assertEqual([shard['class_uncompressed_bytes'] for shard in shards], [100, 100, 40])

    def test_large_single_class_cannot_exceed_shard_byte_budget(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            jar_path = root / 'carriers' / 'app0.jar'
            jar_path.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(jar_path, 'w', compression=zipfile.ZIP_DEFLATED) as jar:
                jar.writestr('Large.class', b'\x00' * 128)
            archive_path = root / 'source.tar.gz'
            with tarfile.open(archive_path, 'w:gz') as archive:
                archive.add(jar_path, arcname='carriers/app0.jar')
            request = self._request(root, archive_path)

            with patch.object(preparation_runner, 'CFR_BATCH_LARGE_CLASS_THRESHOLD', 0), \
                    patch.object(preparation_runner, 'CFR_BATCH_SHARD_CLASS_BYTES', 100), \
                    patch.object(preparation_runner, 'trusted_cfr', return_value=Path('/opt/cfr.jar')), \
                    patch.object(preparation_runner, '_run_cfr_carrier') as run:
                result = preparation_runner.execute(request)

            run.assert_not_called()
            self.assertEqual(result['status'], 'blocked')
            self.assertEqual(result['blocker_code'], 'cfr_batch_shard_class_limit')
            self.assertEqual(result['constraint_issue']['class_member'], 'Large.class')



    def _archive_with_byte_heavy_small_carrier(self, root):
        jar_path = root / 'carriers' / 'app0.jar'
        jar_path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(jar_path, 'w', compression=zipfile.ZIP_DEFLATED) as jar:
            for class_index in range(5):
                jar.writestr(f'C{class_index}.class', b'\0' * 40)
        archive_path = root / 'source.tar.gz'
        with tarfile.open(archive_path, 'w:gz') as archive:
            archive.add(jar_path, arcname='carriers/app0.jar')
        return archive_path

    def test_large_few_class_carrier_is_sharded_by_byte_budget(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            archive_path = self._archive_with_byte_heavy_small_carrier(root)
            request = self._request(root, archive_path)
            roots = [str(root / 'source-1'), str(root / 'source-2'), str(root / 'source-3')]

            with patch.object(preparation_runner, 'CFR_BATCH_LARGE_CLASS_THRESHOLD', 10), \
                    patch.object(preparation_runner, 'CFR_BATCH_SHARD_CLASSES', 100), \
                    patch.object(preparation_runner, 'CFR_BATCH_SHARD_CLASS_BYTES', 80), \
                    patch.object(preparation_runner, 'CFR_BATCH_SHARD_FILE_BYTES', 1024), \
                    patch.object(preparation_runner, 'trusted_cfr', return_value=Path('/opt/cfr.jar')), \
                    patch.object(preparation_runner, '_run_cfr_carrier',
                                 side_effect=lambda member, material, *args, **kwargs: {
                                     'member': member, 'original_member': material.get('original_member', member),
                                     'source_path': material.get('source_path', material['path']),
                                     'shard_path': material['path'], 'output_root': roots.pop(0),
                                     'class_files': material['class_files'], 'java_files': material['class_files'],
                                     'class_uncompressed_bytes': material.get('class_uncompressed_bytes'),
                                     'status': 'completed', 'timeout_s': kwargs['timeout_s'],
                                 }):
                result = preparation_runner.execute(request)

            row = result['rows'][0]
            self.assertEqual(result['status'], 'succeeded')
            self.assertTrue(result['policy']['sharded'])
            self.assertEqual(len(row['shards']), 3)
            self.assertEqual([shard['class_files'] for shard in row['shards']], [2, 2, 1])
            self.assertEqual([shard['class_uncompressed_bytes'] for shard in row['shards']], [80, 80, 40])
            self.assertEqual(row['output_roots'], [str(root / 'source-1'), str(root / 'source-2'),
                                                    str(root / 'source-3')])
            self.assertIsNone(row['output_root'])
            self.assertTrue(all(Path(shard['shard_path']).stat().st_size <= 1024 for shard in row['shards']))
            for path in roots:
                Path(path).mkdir()
            evidence = EvidenceStore(root / 'evidence')
            capture = capture_result(evidence, self._captured_cfr_request('task-shards', 'lab-shards'), {
                'status': 'succeeded', 'cleanup_confirmed': True, 'preparation': result,
                'evidence_ids': ['lab-shards-receipt']})
            source_facts = [fact for fact in capture['capabilities']
                            if fact['representation'] == 'source_text']
            self.assertEqual(len(source_facts), 3)
            self.assertEqual(len({fact['evidence_id'] for fact in source_facts}), 3)
            self.assertEqual(len({ref for ref in capture['result_refs'][1:]
                                  if ref.endswith('lab-shards-source-root-1')}), 1)
            self.assertTrue(all(fact['partial_source_scope'] for fact in source_facts))
            self.assertEqual([fact['coverage'][0] for fact in source_facts],
                             ['carriers/app0.jar#plumb-shard-1',
                              'carriers/app0.jar#plumb-shard-2',
                              'carriers/app0.jar#plumb-shard-3'])
            requirement = {'source_scope': [source_facts[0]['source_scope']],
                            'representation': 'source_text',
                            'coverage': ['carriers/app0.jar'], 'access': 'complete'}
            self.assertNotEqual(_capability_gap(source_facts, requirement), '')
            shard_requirement = {**requirement, 'coverage': source_facts[0]['coverage'], 'access': 'observed'}
            self.assertEqual(_capability_gap(source_facts, shard_requirement), '')

    def _captured_cfr_request(self, task_id, operation):
        return {
            'request_id': 'prereq-cfr', 'task_id': task_id, 'source_refs': ['host-source'],
            'source_scope': ['/source/archive.tar.gz'], 'action_kind': 'cfr_batch',
            'shared_operation_id': operation, 'input_material_generation': 0,
        }

    def test_capture_result_treats_manifest_as_metadata_and_real_output_root_as_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            archive_path, _ = self._archive_with_jar(root)
            request = self._request(root, archive_path)
            output_root_path = root / 'restored-source'
            output_root_path.mkdir()
            (output_root_path / 'App.java').write_text('class App {}', encoding='utf-8')
            output_root = str(output_root_path)

            def fake_run(member, material, *args, **kwargs):
                return {
                    'member': member, 'source_path': material['path'], 'output_root': output_root,
                    'class_files': material.get('class_files'), 'java_files': 1,
                    'status': 'completed', 'timeout_s': kwargs['timeout_s'], 'exit_code': 0,
                }

            with patch.object(preparation_runner, 'trusted_cfr', return_value=Path('/opt/cfr.jar')), \
                    patch.object(preparation_runner, '_run_cfr_carrier', side_effect=fake_run):
                prepared = preparation_runner.execute(request)

            evidence = EvidenceStore(root / 'evidence')
            capture = capture_result(evidence, self._captured_cfr_request('task', 'lab-cfr'), {
                'status': 'succeeded', 'cleanup_confirmed': True, 'preparation': prepared,
                'evidence_ids': ['lab-cfr-receipt']})
            self.assertEqual(capture['status'], 'satisfied')
            source_facts = [fact for fact in capture['capabilities']
                            if fact['representation'] == 'source_text']
            files_facts = [fact for fact in capture['capabilities']
                           if fact['representation'] == 'files']
            self.assertEqual(len(files_facts), 3)
            self.assertEqual(len(source_facts), 1)
            self.assertEqual(source_facts[0]['source_scope'], output_root)
            self.assertEqual(source_facts[0]['coverage'], ['carriers/app0.jar'])
            self.assertFalse(source_facts[0]['complete_file'])
            self.assertTrue(source_facts[0]['restoration_output_root'])
            self.assertTrue(source_facts[0]['operation_output_verified'])
            self.assertFalse(source_facts[0]['complete_directory'])
            self.assertFalse(source_facts[0]['partial_source_scope'])
            self.assertTrue(Path(source_facts[0]['path']).is_dir())
            self.assertEqual(len(capture['result_refs']), 5)
            self.assertEqual(len(set(fact['evidence_id'] for fact in source_facts)), 1)
            self.assertTrue(all(evidence.exists('task', ref) for ref in capture['result_refs'][1:]))
            self.assertEqual(_capability_gap(source_facts, {
                'source_scope': [output_root], 'representation': 'source_text',
                'coverage': ['carriers/app0.jar'], 'access': 'observed'}), '')
            self.assertNotEqual(_capability_gap(source_facts, {
                'source_scope': [output_root], 'representation': 'source_text',
                'coverage': ['carriers/app0.jar'], 'access': 'complete'}), '')
            descriptor = json.loads(evidence.read_bytes('task', source_facts[0]['evidence_id']))
            self.assertEqual(descriptor['read_action']['tool'], 'plumb_lab_inspect')
            self.assertEqual(descriptor['read_action']['arguments']['path'], output_root)
            self.assertIn('plumb_lab_read', descriptor['read_action']['next_action'])
            self.assertFalse(descriptor['complete_directory'])

            test_case = self

            class FakeSFTP:
                def __enter__(self):
                    return self

                def __exit__(self, *_):
                    return False

                def stat(self, path):
                    test_case.assertTrue(path == output_root or path.rstrip('/') == output_root)
                    return SimpleNamespace(st_mode=0o040755, st_size=4096)

                def listdir_iter(self, path, **_kwargs):
                    test_case.assertEqual(path, output_root)
                    yield SimpleNamespace(filename='App.java', st_size=16, st_mode=0o100644)

            transport = SSHLab(SimpleNamespace())
            with patch.object(SSHLab, '_sftp', return_value=FakeSFTP()):
                inspected = transport.inspect(output_root)
            self.assertEqual(inspected['status'], 'succeeded')
            self.assertEqual(inspected['inspection']['entries'],
                             [{'name': 'App.java', 'bytes': 16, 'mode': 0o100644}])

    def test_capture_result_does_not_publish_source_capability_for_no_direct_classes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            archive_path = self._archive_with_resource_only_carrier(root, 1024)
            request = self._request(root, archive_path)
            with patch.object(preparation_runner, 'trusted_cfr', return_value=Path('/opt/cfr.jar')):
                prepared = preparation_runner.execute(request)
            self.assertEqual(prepared['rows'][0]['classification'], 'no_direct_jvm_classes')

            evidence = EvidenceStore(root / 'evidence')
            capture = capture_result(evidence, self._captured_cfr_request('task-no-classes', 'lab-no-classes'), {
                'status': 'succeeded', 'cleanup_confirmed': True, 'preparation': prepared,
                'evidence_ids': ['lab-no-classes-receipt']})
            self.assertEqual(capture['status'], 'satisfied')
            self.assertFalse(any(fact['representation'] == 'source_text'
                                 for fact in capture['capabilities']))
            self.assertTrue(all(fact['representation'] == 'files'
                                for fact in capture['capabilities']))

if __name__ == '__main__':
    unittest.main()
