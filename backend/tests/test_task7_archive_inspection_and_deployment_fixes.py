"""Regression tests for task-7 archive inspection, staleness, and deployment fixes."""

from dataclasses import dataclass
import io
import json
from pathlib import Path
import stat
import subprocess
import sys
import tarfile
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

from plumb.adapters import archive_index_runner, lab_material
from plumb.adapters.lab_material import inspect_material, rank_member_candidates
from plumb.adapters import preparation_runner
from plumb.contracts.deployment_policy import policy_from_config
from plumb.contracts.environment import COLLECTION as ENV_COLLECTION
from plumb.contracts.environment_tools import environment_specs
from plumb.contracts.host_tools import _tool
from plumb.contracts.lab import LabAuthorization
from plumb.executor.base import ExecutorError
from plumb.executor.host_calls import SAME_ARGUMENT_FAILURE_LIMIT, _check_repeated_failure
from plumb.kernel.ids import IdSequencer
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.store import KernelStore
from plumb.persistence.environment_state import (
    initialize as initialize_environment,
    prerequisite_current,
    unchanged_source_identity,
)
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.service.adaptive_environment import begin_execution
from plumb.service.lab import LabService
from plumb.service.lab_effects import SHARED_OR_UNKNOWN, SOURCE_READ, run_effect
from plumb.service.material_recovery import inspection_recovery
from plumb.service.prerequisite_results import capture_result
from plumb.service.tool_runtime import HostTools


class _CountingReadvStream:
    def __init__(self, payload: bytes):
        self._payload = payload
        self._pos = 0
        self.read_calls = 0
        self.readv_calls = 0

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def tell(self):
        return self._pos

    def seek(self, offset, whence=io.SEEK_SET):
        if whence == io.SEEK_SET:
            self._pos = offset
        elif whence == io.SEEK_CUR:
            self._pos += offset
        elif whence == io.SEEK_END:
            self._pos = len(self._payload) + offset
        return self._pos

    def read(self, size=-1):
        self.read_calls += 1
        if size is None or size < 0:
            chunk = self._payload[self._pos:]
        else:
            chunk = self._payload[self._pos:self._pos + size]
        self._pos += len(chunk)
        return chunk

    def readv(self, blocks, max_concurrent_prefetch_requests=None):
        _ = max_concurrent_prefetch_requests
        self.readv_calls += 1
        for offset, length in blocks:
            yield self._payload[offset:offset + length]


class _FakeSFTP:
    def __init__(self, files: dict[str, bytes]):
        self._files = files
        self.streams: list[_CountingReadvStream] = []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def stat(self, path):
        if path not in self._files:
            raise FileNotFoundError(path)
        return SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_size=len(self._files[path]))

    def open(self, path, _mode='rb'):
        if path not in self._files:
            raise FileNotFoundError(path)
        stream = _CountingReadvStream(self._files[path])
        self.streams.append(stream)
        return stream


def _make_tar_bytes(entries: list[tuple[str, bytes]], *, mode: str = 'w:') -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode=mode) as archive:
        for name, content in entries:
            info = tarfile.TarInfo(name)
            info.size = len(content)
            archive.addfile(info, io.BytesIO(content))
    return buf.getvalue()


def _make_zip_bytes(entries: list[tuple[str, bytes]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode='w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries:
            archive.writestr(name, content)
    return buf.getvalue()


class SftpArchiveCandidateAndSearchTest(unittest.TestCase):
    def test_tar_member_miss_returns_ranked_candidates_and_leading_slash_guidance(self):
        entries = [(f'opt/akana_sw/lib/mod-{i:03d}.txt', b'x') for i in range(60)]
        entries.append((
            'opt/akana_sw/stage/install/createDockerContainer.py',
            b'#!/usr/bin/env python3\nprint("akana entrypoint")\n',
        ))
        entries.append(('opt/akana_sw/backup/createDockerContainer.py', b'# backup\n'))
        raw = _make_tar_bytes(entries)
        sftp = _FakeSFTP({'/remote/30f16.tar': raw})

        # Leading-slash container path must immediately return exact relative candidate first!
        miss_abs = inspect_material(
            sftp, '/remote/30f16.tar',
            member='/opt/akana_sw/stage/install/createDockerContainer.py',
        )
        err = miss_abs['selection_error']
        self.assertEqual(err['code'], 'member_not_found')
        self.assertEqual(err['match_count'], 0)
        self.assertEqual(
            err['candidate_members'][0],
            'opt/akana_sw/stage/install/createDockerContainer.py',
        )
        self.assertIn('without a leading "/"', err['guidance'])
        self.assertEqual(err['search_action']['arguments']['query'], 'createDockerContainer.py')

        # Unique-candidate miss includes exact read_action.
        unique_raw = _make_tar_bytes([
            ('opt/akana_sw/stage/install/createDockerContainer.py', b'print("ok")\n'),
        ])
        miss_unique = inspect_material(
            _FakeSFTP({'/remote/30f16.tar': unique_raw}),
            '/remote/30f16.tar',
            member='/opt/akana_sw/stage/install/createDockerContainer.py',
        )
        self.assertEqual(
            miss_unique['selection_error']['read_action'],
            {
                'tool': 'plumb_lab_material',
                'arguments': {
                    'path': '/remote/30f16.tar',
                    'member': 'opt/akana_sw/stage/install/createDockerContainer.py',
                },
            },
        )

        # Suffix path and basename also rank the exact target candidate first.
        miss_suffix = inspect_material(
            _FakeSFTP({'/remote/30f16.tar': raw}),
            '/remote/30f16.tar',
            member='install/createDockerContainer.py',
        )
        self.assertEqual(
            miss_suffix['selection_error']['candidate_members'][0],
            'opt/akana_sw/stage/install/createDockerContainer.py',
        )

        # Substring query filters entries without 10-page pagination.
        queried = inspect_material(
            _FakeSFTP({'/remote/30f16.tar': raw}),
            '/remote/30f16.tar',
            query='createdocker',
        )
        self.assertEqual(queried['matched_entries'], 2)
        self.assertEqual(queried['total_entries'], 62)
        self.assertEqual(
            [e['name'] for e in queried['entries']],
            [
                'opt/akana_sw/stage/install/createDockerContainer.py',
                'opt/akana_sw/backup/createDockerContainer.py',
            ],
        )

    def test_small_uncompressed_tar_inlines_in_minimal_sftp_rpcs(self):
        entries = [(f'opt/pkg/f-{i:03d}.txt', b'hello\n') for i in range(150)]
        raw = _make_tar_bytes(entries)
        sftp = _FakeSFTP({'/remote/small.tar': raw})
        result = inspect_material(sftp, '/remote/small.tar', member='opt/pkg/f-149.txt')
        self.assertEqual(result['member']['text'], 'hello\n')
        # 1 header read(512) + batched readv for the small tar (instead of 150+ header read RPCs).
        archive_stream = sftp.streams[0]
        self.assertLessEqual(archive_stream.read_calls, 3)

    def test_sftp_tar_scan_enforces_time_guard_and_recommends_indexed(self):
        entries = [(f'opt/pkg/f-{i:03d}.txt', b'data' * 16) for i in range(40)]
        raw = _make_tar_bytes(entries)
        sftp = _FakeSFTP({'/remote/big.tar': raw})
        clock = [100.0]

        def advancing_clock():
            clock[0] += 5.0
            return clock[0]

        with patch.object(lab_material, 'SFTP_INLINE_TAR_BYTES', 0), \
             patch.object(lab_material, 'SFTP_ARCHIVE_MAX_SECONDS', 10.0), \
             patch.object(lab_material.time, 'monotonic', side_effect=advancing_clock):
            limited = inspect_material(sftp, '/remote/big.tar', member='opt/pkg/missing.txt')
        self.assertEqual(limited['inspection_status'], 'limited')
        self.assertFalse(limited['inspection_complete'])
        self.assertEqual(limited['inspection_issue']['code'], 'archive_read_limit')
        self.assertEqual(limited['inspection_issue']['read_limit_scope'], 'sftp-scan-time')
        self.assertTrue(limited['inspection_issue']['read_action']['arguments']['indexed'])

    def test_rank_member_candidates_orders_normalized_then_suffix_then_basename(self):
        names = [
            'other/something_createDockerContainer.py.bak',
            'alt/createDockerContainer.py',
            'opt/akana_sw/stage/install/createDockerContainer.py',
            'deep/stage/install/createDockerContainer.py',
        ]
        ranked = rank_member_candidates('/opt/akana_sw/stage/install/createDockerContainer.py', names)
        self.assertEqual(ranked[0], 'opt/akana_sw/stage/install/createDockerContainer.py')
        self.assertEqual(ranked[1], 'alt/createDockerContainer.py')


class AutoIndexedNodeLocalMaterialTest(unittest.TestCase):
    def _setup_service(self, directory: str, *, allow_setup: bool = True, workdir_writable: bool = True):
        remote_root = Path(directory) / 'remote-root'
        remote_root.mkdir()
        store = KernelStore(Repository(Path(directory) / 'store.db'))
        evidence = EvidenceStore(Path(directory) / 'evidence')
        ids = IdSequencer(path=Path(directory) / 'ids.db')
        store.create_task(Task('task-7', 'prod', 'goal', directory, 'simulation_only', status='running'))
        node = SimpleNamespace(
            node_id='node-1', host='203.0.113.7', port=22, python=sys.executable,
            auth=SimpleNamespace(password=None, identity_file=None), proxy=None,
            public=lambda: {'node_id': 'node-1', 'host': '203.0.113.7', 'port': 22,
                            'remote_root': str(remote_root)},
        )
        grant = LabAuthorization('task-7', node.public(), (), (directory,),
                                 allow_setup=allow_setup, owner='task-7')
        store._repo.save('lab_authorizations', 'task-7', grant.as_dict(), 0)
        if not workdir_writable:
            # Make remote_root read-only so workspace_root/material-indexes cannot be created.
            remote_root.chmod(0o555)
        sftp_fallback_calls = []

        class DualLocalTransport:
            def __init__(self, _node=None):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

            def run(self, command, cwd, **_kwargs):
                proc = subprocess.run(
                    command, shell=True, cwd=cwd, capture_output=True, text=True, timeout=30
                )
                return {
                    'status': 'succeeded' if proc.returncode == 0 else 'failed',
                    'exit_code': proc.returncode,
                    'stdout': proc.stdout,
                    'stderr': proc.stderr,
                    'cleanup_confirmed': True,
                }

            def material(self, path, member=None, offset=0, *, query=None, cancelled=None, on_output=None):
                sftp_fallback_calls.append({'path': path, 'member': member, 'query': query})
                raw = Path(path).read_bytes()
                sftp = _FakeSFTP({path: raw})
                body = inspect_material(sftp, path, member=member, offset=offset, query=query,
                                        cancelled=cancelled, on_output=on_output)
                return {
                    'status': 'succeeded', 'exit_code': 0, 'cleanup_confirmed': True,
                    'stdout': json.dumps(body, ensure_ascii=False), 'stderr': '', 'material': body,
                }

        service = LabService(
            store=store, evidence=evidence, ids=ids,
            node_resolver=lambda _nid: node,
            transport_factory=DualLocalTransport,
        )
        return service, store, remote_root, sftp_fallback_calls

    def test_task7_2000_entry_tar_auto_indexes_returns_candidates_and_reuses_index_for_reads(self):
        with tempfile.TemporaryDirectory() as directory:
            entries = [(f'opt/akana_sw/lib/item-{i:04d}.jar', b'J' * 64) for i in range(1950)]
            script_body = b'#!/usr/bin/env python3\n# official docker entrypoint\nprint("ready")\n'
            entries.append(('opt/akana_sw/stage/install/createDockerContainer.py', script_body))
            entries.extend([(f'opt/akana_sw/tail/t-{i:02d}.txt', b't') for i in range(49)])
            archive_path = Path(directory) / 'layer.tar'
            archive_path.write_bytes(_make_tar_bytes(entries))

            service, store, _remote_root, sftp_calls = self._setup_service(directory)
            executed = []
            orig_perform = service._perform

            def spy_perform(g, n, op, req, invoke, **kw):
                executed.append((op, dict(req)))
                return orig_perform(g, n, op, req, invoke, **kw)

            service._perform = spy_perform

            # 1. Exact task-7 mistake: leading '/' guessed before listing.
            miss = service.material(
                'task-7', str(archive_path),
                member='/opt/akana_sw/stage/install/createDockerContainer.py',
            )
            self.assertEqual(miss['status'], 'failed')
            self.assertEqual(miss['code'], 'member_not_found')
            self.assertTrue(miss['deterministic'])
            self.assertEqual(
                miss['validation']['candidate_members'],
                ['opt/akana_sw/stage/install/createDockerContainer.py'],
            )
            self.assertEqual(
                miss['validation']['read_action']['arguments']['member'],
                'opt/akana_sw/stage/install/createDockerContainer.py',
            )
            self.assertIsInstance(miss['material'].get('source_identity'), dict)
            self.assertEqual(miss['material']['total_entries'], 2000)
            index_id = miss['material']['index_id']
            self.assertTrue(executed[0][1]['create'])
            self.assertEqual(sftp_calls, [])

            # 2. Follow-up read using suggested exact member REUSES persisted index (create=False)!
            hit = service.material(
                'task-7', str(archive_path),
                member='opt/akana_sw/stage/install/createDockerContainer.py',
            )
            self.assertEqual(hit['status'], 'succeeded')
            self.assertEqual(hit['material']['index_id'], index_id)
            self.assertFalse(executed[1][1]['create'])
            self.assertIn('official docker entrypoint', hit['material']['member']['text'])
            self.assertEqual(hit['material']['limitations'], [])
            self.assertEqual(sftp_calls, [])

            # 3. Substring query also reuses the same SQLite index without rescanning.
            searched = service.material('task-7', str(archive_path), query='createDockerContainer')
            self.assertEqual(searched['status'], 'succeeded')
            self.assertFalse(executed[2][1]['create'])
            self.assertEqual(searched['material']['matched_entries'], 1)
            self.assertEqual(
                searched['material']['entries'][0]['name'],
                'opt/akana_sw/stage/install/createDockerContainer.py',
            )

            # 4. Metadata-only indexed=True with wrong leading '/' also returns candidate_members.
            meta_miss = service.material(
                'task-7', str(archive_path), indexed=True,
                member='/opt/akana_sw/stage/install/createDockerContainer.py',
            )
            self.assertEqual(meta_miss['status'], 'succeeded')
            self.assertFalse(executed[3][1]['create'])
            self.assertEqual(meta_miss['material']['selection']['match_count'], 0)
            self.assertEqual(
                meta_miss['material']['selection']['candidate_members'],
                ['opt/akana_sw/stage/install/createDockerContainer.py'],
            )

            # 5. Non-archive plain text file falls back cleanly to SFTP transport.material().
            plain_path = Path(directory) / 'README.txt'
            plain_path.write_text('hello plain readme\n', encoding='utf-8')
            plain = service.material('task-7', str(plain_path))
            self.assertEqual(plain['status'], 'succeeded')
            self.assertEqual(plain['material']['format'], 'text')
            self.assertEqual(len(sftp_calls), 1)

    def test_auto_indexed_handles_gzip_tar_zip_and_unwritable_workspace(self):
        with tempfile.TemporaryDirectory() as directory:
            tgz_path = Path(directory) / 'bundle.tar.gz'
            tgz_path.write_bytes(_make_tar_bytes([
                ('opt/app/install.sh', b'#!/bin/sh\necho hi\n'),
            ], mode='w:gz'))
            zip_path = Path(directory) / 'app.jar'
            zip_path.write_bytes(_make_zip_bytes([
                ('META-INF/MANIFEST.MF', b'Manifest-Version: 1.0\n'),
                ('BOOT-INF/classes/application.yml', b'server:\n  port: 8080\n'),
            ]))

            service, _store, _root, _sftp = self._setup_service(directory)
            tgz_res = service.material('task-7', str(tgz_path), member='opt/app/install.sh')
            self.assertEqual(tgz_res['status'], 'succeeded')
            self.assertEqual(tgz_res['material']['metadata']['compression'], 'gzip')
            self.assertIn('echo hi', tgz_res['material']['member']['text'])

            jar_res = service.material('task-7', str(zip_path), member='BOOT-INF/classes/application.yml')
            self.assertEqual(jar_res['status'], 'succeeded')
            self.assertEqual(jar_res['material']['format'], 'jar')
            self.assertIn('port: 8080', jar_res['material']['member']['text'])

        # Unwritable workspace falls back to ephemeral in-memory node-local scan cleanly
        # (even when tests run as root, verify via PermissionError on index_path).
        with tempfile.TemporaryDirectory() as directory:
            tar_path = Path(directory) / 'small.tar'
            tar_path.write_bytes(_make_tar_bytes([('opt/run.py', b'print(42)\n')]))
            with patch.object(archive_index_runner, 'index_path', side_effect=PermissionError('read-only')):
                reply = archive_index_runner.execute({
                    'path': str(tar_path), 'member': 'opt/run.py', 'offset': 0,
                    'create': True, 'workspace_root': directory,
                    'index_path': str(Path(directory) / 'idx.sqlite'),
                    'scan_profile': 'full', 'auto': True, 'read_member': True,
                })
            self.assertEqual(reply['status'], 'succeeded')
            self.assertTrue(reply['ephemeral_index'])
            self.assertEqual(reply['material']['member']['text'], 'print(42)\n')
            self.assertIsInstance(reply['material']['source_identity'], dict)

    def test_auto_indexed_preserves_enoent_path_guidance_corrupt_archive_and_runner_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            service, _store, _root, sftp_calls = self._setup_service(directory)
            # 1. Missing remote file preserves remote_path_missing + parent read_action.
            missing = service.material('task-7', str(Path(directory) / 'nope.tar'))
            self.assertEqual(missing['status'], 'failed')
            self.assertEqual(missing['code'], 'remote_path_missing')
            self.assertEqual(missing['read_action']['arguments']['path'], directory)
            self.assertEqual(sftp_calls, [])

            # 2. Corrupt gzip (not a tar) returns archive_metadata_invalid cleanly.
            bad_gz = Path(directory) / 'single.log.gz'
            import gzip as _gzip
            bad_gz.write_bytes(_gzip.compress(b'just a log line, not a tar archive\n'))
            invalid = service.material('task-7', str(bad_gz))
            self.assertEqual(invalid['status'], 'succeeded')
            self.assertEqual(invalid['material']['inspection_status'], 'invalid')
            self.assertEqual(invalid['material']['inspection_issue']['code'], 'archive_metadata_invalid')

            # 3. If node runner fails cleanly (e.g. python missing), auto mode falls back to SFTP.
            valid_tar = Path(directory) / 'ok.tar'
            valid_tar.write_bytes(_make_tar_bytes([('opt/a.txt', b'fallback ok\n')]))

            class BrokenRunnerWithSftpTransport:
                def __init__(self, _node=None):
                    pass

                def __enter__(self):
                    return self

                def __exit__(self, *_):
                    return False

                def run(self, _command, _cwd, **_kwargs):
                    return {'status': 'failed', 'exit_code': 127, 'stdout': '',
                            'stderr': 'python3: not found', 'cleanup_confirmed': True}

                def material(self, path, member=None, offset=0, *, query=None, cancelled=None, on_output=None):
                    sftp_calls.append(path)
                    body = inspect_material(_FakeSFTP({path: Path(path).read_bytes()}), path,
                                            member=member, offset=offset, query=query,
                                            cancelled=cancelled, on_output=on_output)
                    return {'status': 'succeeded', 'exit_code': 0, 'cleanup_confirmed': True,
                            'stdout': json.dumps(body, ensure_ascii=False), 'stderr': '', 'material': body}

            service.transport_factory = BrokenRunnerWithSftpTransport
            fallback = service.material('task-7', str(valid_tar), member='opt/a.txt')
            self.assertEqual(fallback['status'], 'succeeded')
            self.assertEqual(fallback['material']['member']['text'], 'fallback ok\n')
            self.assertEqual(len(sftp_calls), 1)


class PrerequisiteStalenessAndOrchestrationFixesTest(unittest.TestCase):
    def test_archive_extract_emits_and_persists_source_identity_preventing_false_staleness(self):
        with tempfile.TemporaryDirectory() as directory:
            tar_path = Path(directory) / '30f16.tar'
            tar_path.write_bytes(_make_tar_bytes([
                ('opt/akana_sw/stage/install/createDockerContainer.py', b'print("ok")\n'),
            ]))
            out_dir = Path(directory) / 'out'
            out_dir.mkdir()
            prep = preparation_runner.archive_extract(
                {'path': str(tar_path), 'members': ['opt/akana_sw/stage/install/createDockerContainer.py']},
                {'source_root': directory, 'output_root': str(out_dir)},
            )
            self.assertIn('source_identity', prep)
            self.assertEqual(prep['source_identity']['st_size'], tar_path.stat().st_size)

            # Verify capture_result stores source_identity even if request initially lacked it.
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            evidence = EvidenceStore(Path(directory) / 'evidence')
            ids = IdSequencer(path=Path(directory) / 'ids.db')
            store.create_task(Task('task-7', 'prod', 'goal', directory, 'simulation_only', status='running'))
            store._repo.save('task_capabilities', 'task-7', {
                'task_id': 'task-7', 'services': [],
                'deployment_policy': policy_from_config({'research_order': 'adaptive'}),
            }, 0)
            env_state = initialize_environment(store, ids, 'task-7')
            prereq_row = {
                'request_id': 'prereq-39', 'task_id': 'task-7',
                'shared_operation_id': 'lab-2227', 'action_kind': 'archive_extract',
                'source_refs': ['host-observation-1'],
                'source_scope': [str(tar_path)],
                'input_material_generation': 0, 'source_identity': None,
            }
            settled = capture_result(evidence, prereq_row, {
                'status': 'succeeded', 'cleanup_confirmed': True, 'evidence_ids': ['lab-2227-receipt'],
                'preparation': {'status': 'succeeded', 'action_kind': 'archive_extract', **prep},
            })
            self.assertEqual(settled['status'], 'satisfied')
            self.assertEqual(settled['source_identity'], prep['source_identity'])
            merged_prereq = {**prereq_row, **settled}

            # Record a host observation with matching source_identity (as auto-indexed material now emits).
            store._repo.save('host_tool_calls', 'sess-1:call-1', {
                'task_id': 'task-7', 'work_order_id': 'wo-43', 'session_id': 'sess-1',
                'name': 'plumb_lab_material', 'status': 'finished', 'observed_at': 10.0,
                'arguments': {'path': str(tar_path)},
                'result': {
                    'status': 'succeeded',
                    'evidence_ids': ['host-observation-1'],
                    'host_observation_id': 'host-observation-1',
                    'material': {'path': str(tar_path), 'source_identity': prep['source_identity']},
                },
            }, 0)

            # Mutating container command bumps material_generation to 1; prereq-39 MUST stay current!
            next_env = begin_execution(env_state, 'run', expert_id='deployment_engineer')
            loaded_env = store._repo.load(ENV_COLLECTION, 'task-7')
            store._repo.save(ENV_COLLECTION, 'task-7', next_env, loaded_env[1])
            self.assertEqual(next_env['material_generation'], 1)
            self.assertTrue(unchanged_source_identity(store, merged_prereq))
            self.assertTrue(prerequisite_current(store, merged_prereq))

            # If a LATER observation records a mutated file identity, prereq-39 MUST become stale!
            changed_id = {**prep['source_identity'], 'st_mtime_ns': prep['source_identity']['st_mtime_ns'] + 999}
            store._repo.save('host_tool_calls', 'sess-1:call-2', {
                'task_id': 'task-7', 'work_order_id': 'wo-43', 'session_id': 'sess-1',
                'name': 'plumb_lab_material', 'status': 'finished', 'observed_at': 20.0,
                'arguments': {'path': str(tar_path)},
                'result': {
                    'status': 'succeeded',
                    'evidence_ids': ['host-observation-2'],
                    'host_observation_id': 'host-observation-2',
                    'material': {'path': str(tar_path), 'source_identity': changed_id},
                },
            }, 0)
            self.assertFalse(unchanged_source_identity(store, merged_prereq))
            self.assertFalse(prerequisite_current(store, merged_prereq))

    def test_tar_stdout_extract_classified_as_source_read_and_disk_extract_stays_shared(self):
        self.assertEqual(
            run_effect('tar -xOf /home/product/layer.tar opt/akana_sw/stage/install/createDockerContainer.py').classification,
            SOURCE_READ,
        )
        self.assertEqual(
            run_effect('tar -xOzf /home/product/pkg.tar.gz opt/app/start.sh | head -n 80').classification,
            SOURCE_READ,
        )
        self.assertEqual(
            run_effect('tar --extract --to-stdout --file=/home/product/layer.tar opt/a.py').classification,
            SOURCE_READ,
        )
        # Unsafe or disk-writing forms must remain SHARED_OR_UNKNOWN.
        for cmd in (
            'tar -xf /home/product/layer.tar opt/a.py',
            'tar -xzf /home/product/pkg.tar.gz',
            'tar -xOf /home/product/layer.tar',
            'tar -xOf /home/product/layer.tar -C /tmp opt/a.py',
            'tar -xOf /home/product/layer.tar --to-command=sh opt/a.py',
            'tar -txOf /home/product/layer.tar opt/a.py',
        ):
            self.assertEqual(run_effect(cmd).classification, SHARED_OR_UNKNOWN, cmd)

    def test_adaptive_v3_prompt_gets_lab_run_hint_and_material_recovery(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            evidence = EvidenceStore(Path(directory) / 'evidence')
            ids = IdSequencer(path=Path(directory) / 'ids.db')
            store.create_task(Task('task-7', 'prod', 'goal', directory, 'simulation_only', status='running'))
            store.create_work_order(WorkOrder(
                'wo-43', 'task-7', 'deploy', ('ready',), 'deployment_engineer', operation='research'
            ))
            session_dir = Path(directory) / 'sess-71'
            session_dir.mkdir()
            store.create_session(Session(
                session_id='sess-71', work_order_id='wo-43', task_id='task-7',
                role='expert', status='running', agent_id='agent-1',
            ))
            policy_v3 = policy_from_config({'research_order': 'adaptive'})
            self.assertEqual(policy_v3['version'], 3)
            store._repo.save('task_capabilities', 'task-7', {
                'task_id': 'task-7', 'services': [], 'environment_workflow': True,
                'deployment_policy': policy_v3,
            }, 0)
            env_state = initialize_environment(store, ids, 'task-7')
            config = SimpleNamespace(
                research={'deployment': {'research_order': 'adaptive'}},
                compute_node=lambda _node_id: None,
                service=lambda _name: SimpleNamespace(options={}),
            )
            tools = HostTools(config, store, evidence, ids)
            @dataclass
            class _FakeRequest:
                task_id: str
                role: str
                session_dir: str
                prompt: str
                dynamic_tools: tuple = ()
                tool_result_projection: str = 'full'
                documentation_search: bool = False
                call_tool: object = None

            request = _FakeRequest(
                task_id='task-7', role='expert', session_dir=str(session_dir),
                prompt='BASE',
            )
            with patch('plumb.service.tool_runtime.project_host_constraints', lambda req, _cfg: req):
                attached = tools.attach(request)
            self.assertIn('authorized archive inspection', attached.prompt)
            self.assertIn('use plumb_lab_run directly', attached.prompt)

            # Material recovery guidance must work in lead_managed (v3) mode too.
            recovered = inspection_recovery(
                {
                    'status': 'succeeded',
                    'material': {
                        'path': '/home/product/layer.tar',
                        'inspection_issue': {'code': 'archive_read_limit', 'message': 'limit'},
                    },
                },
                store.load_work_order('wo-43').record,
                env_state,
            )
            self.assertEqual(recovered['next_action']['action'], 'use_node_local_archive_inspection')
            self.assertIn('tar -xOf', recovered['next_action']['message'])

    def test_schema_host_call_streak_and_knowledge_docs_updated(self):
        specs = {spec['name']: spec for spec in environment_specs(_tool, version=3)}
        mat_spec = specs['plumb_lab_material']
        self.assertIn('query', mat_spec['inputSchema']['properties'])
        self.assertIn('without a leading "/"', mat_spec['description'])

        # Repeated identical deterministic member_not_found calls break out at SAME_ARGUMENT_FAILURE_LIMIT.
        state = SimpleNamespace(
            invalid_tool_calls={}, invalid_tool_call_counts={}, invalid_tool_call_ids=set(),
            successful_tool_call_ids=set(), successful_tool_calls={},
        )
        miss_output = {
            'status': 'failed', 'code': 'member_not_found', 'deterministic': True,
            'error': "Archive member '/opt/x.py' was not found (0 exact matches).",
        }
        for idx in range(1, SAME_ARGUMENT_FAILURE_LIMIT):
            _check_repeated_failure(
                state,
                {'tool': 'plumb_lab_material', 'callId': f'c-{idx}',
                 'arguments': {'path': '/p/a.tar', 'member': '/opt/x.py'}},
                miss_output, False,
            )
        with self.assertRaises(ExecutorError):
            _check_repeated_failure(
                state,
                {'tool': 'plumb_lab_material', 'callId': f'c-{SAME_ARGUMENT_FAILURE_LIMIT}',
                 'arguments': {'path': '/p/a.tar', 'member': '/opt/x.py'}},
                miss_output, False,
            )

        # Verify deployment_engineer KB updates and resource_hygiene body budget (<= 6144 bytes).
        kb_root = Path(__file__).resolve().parents[1] / 'src' / 'plumb' / 'modules' / 'knowledge' / 'content'
        agents_text = (kb_root / 'experts' / 'deployment_engineer' / 'AGENTS.md').read_text(encoding='utf-8')
        self.assertIn('无前导 `/`', agents_text)
        self.assertIn('tar -xOf', agents_text)
        hygiene_text = (
            kb_root / 'experts' / 'deployment_engineer' / 'methodology' / 'resource_hygiene.md'
        ).read_text(encoding='utf-8')
        self.assertIn('docker run --rm --entrypoint', hygiene_text)
        body_bytes = len(hygiene_text[hygiene_text.index('## 正文'):].encode('utf-8'))
        self.assertLessEqual(body_bytes, 6144)


if __name__ == '__main__':
    unittest.main()
