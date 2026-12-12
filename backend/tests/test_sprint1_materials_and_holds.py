"""Sprint 1 Track 1A regressions: material slow-read, cleanup livelock, and legacy hold settlement."""

import ast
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

from plumb.adapters import lab_material
from plumb.adapters.lab_material import ARCHIVE_BYTES, FULL_ARCHIVE_BYTES, _Reader, inspect_material
from plumb.contracts.lab import LabAuthorization
from plumb.kernel.effective_tags import (
    ENVIRONMENT_CHANGING, RUNTIME_DEPENDENT, STATIC_MATERIAL_DEPENDENT,
)
from plumb.kernel.ids import IdSequencer
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.research_contract import bind as bind_research_contract
from plumb.kernel.store import KernelStore, Stored
from plumb.persistence.environment_state import initialize as initialize_environment
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.service import material_index
from plumb.service.environment_changes import (
    HELD, RELEASED, _call_cleanup_confirmed, _consumer_cleanup_refusal,
    _owner_cleanup_confirmed, active_holds, prepare_repair_refusal,
    record_change_admission, repair_hold_refusal, repair_session_held,
)
from plumb.service.environment_hold_settlement import (
    _in_scope, _known_resources_clear, reconcile_holds,
)
from plumb.service.facade import PlumbService
from plumb.service.lab import LabService
from plumb.service.lab_effects import PRIVATE_PROCESSING, SHARED_OR_UNKNOWN, SOURCE_READ, operation_effect
from plumb.service.lab_resources import LabCallContext
from plumb.service.recovery import recover_task
from plumb.service.tool_runtime import HostTools
from plumb.workflow.conductor.impact import work_basis


class _NonAdvancingReadvStream:
    """Emulate Paramiko SFTPFile: readv(blocks) reads offsets without advancing tell()."""

    def __init__(self, payload: bytes):
        self._payload = payload
        self._pos = 0
        self.readv_calls = []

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
        if size is None or size < 0:
            chunk = self._payload[self._pos:]
        else:
            chunk = self._payload[self._pos:self._pos + size]
        self._pos += len(chunk)
        return chunk

    def readv(self, blocks, max_concurrent_prefetch_requests=None):
        _ = max_concurrent_prefetch_requests
        self.readv_calls.append(list(blocks))
        # Deliberately do NOT mutate self._pos; _Reader._packets must seek(start + batch).
        for offset, length in blocks:
            yield self._payload[offset:offset + length]


class _FakeSFTP:
    def __init__(self, files: dict[str, bytes]):
        self._files = files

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
        return _NonAdvancingReadvStream(self._files[path])


def _make_tar_gz_bytes(entries: list[tuple[str, bytes]]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w:gz') as archive:
        for name, content in entries:
            info = tarfile.TarInfo(name)
            info.size = len(content)
            archive.addfile(info, io.BytesIO(content))
    return buffer.getvalue()


def _make_uncompressed_tar_bytes(entries: list[tuple[str, bytes]]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w:') as archive:
        for name, content in entries:
            info = tarfile.TarInfo(name)
            info.size = len(content)
            archive.addfile(info, io.BytesIO(content))
    return buffer.getvalue()


def _make_zip_bytes(entries: list[tuple[str, bytes]]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, mode='w', compression=zipfile.ZIP_STORED) as archive:
        for name, content in entries:
            archive.writestr(name, content)
    return buffer.getvalue()


class MaterialReaderAndScanProfileTest(unittest.TestCase):
    def test_readv_advances_stream_cursor_across_multiple_batches(self):
        # 420 KiB payload > 4 * 32 KiB (128 KiB), forcing multiple readv batches in one read().
        payload = bytes((index * 31) % 251 for index in range(420 * 1024))
        stream = _NonAdvancingReadvStream(payload)
        reader = _Reader(stream, cancelled=lambda: False, file_size=len(payload))

        first = reader.read(300 * 1024)
        self.assertEqual(first, payload[:300 * 1024])
        self.assertEqual(stream.tell(), 300 * 1024)
        self.assertGreaterEqual(len(stream.readv_calls), 3)

        # Follow-up small read (<= 32 KiB) uses stream.read() and must continue at 300 KiB.
        second = reader.read(16 * 1024)
        self.assertEqual(second, payload[300 * 1024:316 * 1024])
        self.assertEqual(stream.tell(), 316 * 1024)

    def test_inspect_material_reads_large_archive_over_non_advancing_readv_sftp(self):
        entries = [(f'pkg/module-{idx:03d}.txt', f'item-{idx}-'.encode() * 6000)
                   for idx in range(12)]
        archive_bytes = _make_uncompressed_tar_bytes(entries)
        self.assertGreater(len(archive_bytes), 256 * 1024)
        sftp = _FakeSFTP({'/remote/pkg.tar': archive_bytes})

        result = inspect_material(sftp, '/remote/pkg.tar', member='pkg/module-011.txt')
        self.assertEqual(result['inspection_status'], 'complete')
        self.assertTrue(result['inspection_complete'])
        self.assertIn('item-11-', result['member']['text'])

    def test_cancel_check_is_throttled_for_high_frequency_reads_and_preserves_cancellation(self):
        payload = b'x' * (512 * 1024)
        stream = _NonAdvancingReadvStream(payload)
        fake_clock = [100.0]
        calls = [0]
        should_cancel = [False]

        def cancelled():
            calls[0] += 1
            return should_cancel[0]

        with patch.object(lab_material.time, 'monotonic', side_effect=lambda: fake_clock[0]):
            reader = _Reader(stream, cancelled=cancelled, file_size=len(payload))
            for _ in range(400):
                chunk = reader.read(512)
                self.assertEqual(len(chunk), 512)
            # 400 reads within 0.0s monotonic window must only invoke cancelled() once!
            self.assertEqual(calls[0], 1)

            # Flip cancellation before interval elapses: still throttled inside the 0.25s window,
            # then triggers immediately once >= 0.25s passes.
            should_cancel[0] = True
            fake_clock[0] = 100.10
            reader.read(512)
            self.assertEqual(calls[0], 1)

            fake_clock[0] = 100.26
            with self.assertRaises(InterruptedError):
                reader.read(512)
            self.assertEqual(calls[0], 2)

    def test_inspect_material_catches_immediate_and_sub_interval_cancellation(self):
        archive_bytes = _make_zip_bytes([('README.md', b'hello world')])
        sftp = _FakeSFTP({'/remote/app.zip': archive_bytes})

        with self.assertRaises(InterruptedError):
            inspect_material(sftp, '/remote/app.zip', cancelled=lambda: True)

        # Even if an entire in-memory inspection finishes in < 0.25s, a cancellation that flips
        # mid-flight is caught by the final forced check before returning 'finished'.
        checks = [0]

        def flip_after_start():
            checks[0] += 1
            return checks[0] >= 2

        with self.assertRaises(InterruptedError):
            inspect_material(sftp, '/remote/app.zip', cancelled=flip_after_start)
        self.assertEqual(checks[0], 2)

    def test_scan_profile_bounded_vs_full_in_inspect_material_and_lab_service(self):
        self.assertEqual(ARCHIVE_BYTES, 16 * 1024 * 1024)
        self.assertEqual(FULL_ARCHIVE_BYTES, 64 * 1024 * 1024)

        entries = [(f'dir/file-{idx}.bin', b'A' * 40000) for idx in range(5)]
        archive_bytes = _make_tar_gz_bytes(entries)  # ~200 KiB decoded stream through _Reader

        with patch.object(lab_material, 'ARCHIVE_BYTES', 64 * 1024), \
             patch.object(lab_material, 'FULL_ARCHIVE_BYTES', 512 * 1024):
            sftp = _FakeSFTP({'/remote/bundle.tar.gz': archive_bytes})
            bounded = inspect_material(sftp, '/remote/bundle.tar.gz')
            self.assertEqual(bounded['inspection_status'], 'limited')
            self.assertFalse(bounded['inspection_complete'])
            self.assertEqual(bounded['inspection_issue']['code'], 'archive_read_limit')
            self.assertEqual(bounded['inspection_issue']['read_limit_bytes'], 64 * 1024)

            full = inspect_material(sftp, '/remote/bundle.tar.gz', scan_profile='full')
            self.assertEqual(full['inspection_status'], 'complete')
            self.assertTrue(full['inspection_complete'])
            self.assertEqual(full['total_entries'], 5)

        # Verify LabService.material(indexed=False) persists scan_profile in request AND works
        # both with kwargs-aware transports and legacy fixed-signature SSHLab.material transports.
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(lab_material, 'ARCHIVE_BYTES', 64 * 1024), \
             patch.object(lab_material, 'FULL_ARCHIVE_BYTES', 512 * 1024):
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            evidence = EvidenceStore(Path(directory) / 'evidence')
            ids = IdSequencer(path=Path(directory) / 'ids.db')
            store.create_task(Task('task-m', 'prod', 'goal', '/remote', 'simulation_only',
                                   status='running'))
            node = SimpleNamespace(
                node_id='node-1', host='203.0.113.10', port=22, python=sys.executable,
                auth=SimpleNamespace(password=None, identity_file=None), proxy=None,
                public=lambda: {'node_id': 'node-1', 'host': '203.0.113.10', 'port': 22,
                                'remote_root': '/remote'},
            )
            store._repo.save(
                'lab_authorizations', 'task-m',
                LabAuthorization('task-m', node.public(), (), ('/remote',),
                                 allow_setup=True, owner='task-m').as_dict(),
                0,
            )

            class LegacySignatureTransport:
                """Matches SSHLab.material signature without an explicit scan_profile kwarg."""

                def __enter__(self):
                    return self

                def __exit__(self, *_):
                    return False

                def material(self, path, member=None, offset=0, *, cancelled=None, on_output=None):
                    sftp_conn = _FakeSFTP({'/remote/bundle.tar.gz': archive_bytes})
                    body = inspect_material(sftp_conn, path, member=member, offset=offset,
                                            cancelled=cancelled, on_output=on_output)
                    return {'status': 'succeeded', 'exit_code': 0, 'cleanup_confirmed': True,
                            'stdout': json.dumps(body), 'stderr': '', 'material': body}

            service = LabService(store=store, evidence=evidence, ids=ids,
                                 node_resolver=lambda _nid: node,
                                 transport_factory=lambda _node: LegacySignatureTransport())
            res_full = service.material('task-m', '/remote/bundle.tar.gz', indexed=False,
                                        scan_profile='full')
            self.assertEqual(res_full['status'], 'succeeded')
            self.assertEqual(res_full['material']['inspection_status'], 'complete')
            op_row = store._repo.load('lab_operations', res_full['operation_id'])[0]
            self.assertEqual(op_row['request']['scan_profile'], 'full')

            res_bounded = service.material('task-m', '/remote/bundle.tar.gz', indexed=False,
                                           scan_profile='bounded')
            self.assertEqual(res_bounded['material']['inspection_status'], 'limited')
            op_bounded = store._repo.load('lab_operations', res_bounded['operation_id'])[0]
            self.assertEqual(op_bounded['request']['scan_profile'], 'bounded')

            seen_kwargs = {}

            class KwargAwareTransport:
                def __enter__(self):
                    return self

                def __exit__(self, *_):
                    return False

                def material(self, **kwargs):
                    seen_kwargs.update(kwargs)
                    return {'status': 'succeeded', 'exit_code': 0, 'cleanup_confirmed': True,
                            'stdout': '{}', 'stderr': '', 'material': {'path': kwargs['path']}}

            service.transport_factory = lambda _node: KwargAwareTransport()
            service.material('task-m', '/remote/bundle.tar.gz', indexed=False, scan_profile='full')
            self.assertEqual(seen_kwargs['scan_profile'], 'full')


class MaterialIndexReuseTest(unittest.TestCase):
    def test_resolve_index_reuses_ready_index_and_rebuilds_when_source_identity_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            archive_path = Path(directory) / 'product.tar.gz'
            archive_path.write_bytes(_make_tar_gz_bytes([
                ('opt/app/README.md', b'readme'),
                ('opt/app/bin/start.sh', b'#!/bin/sh\necho ok\n'),
            ]))
            remote_root = Path(directory) / 'remote-root'
            remote_root.mkdir()

            store = KernelStore(Repository(Path(directory) / 'store.db'))
            evidence = EvidenceStore(Path(directory) / 'evidence')
            ids = IdSequencer(path=Path(directory) / 'ids.db')
            store.create_task(Task('task-idx', 'prod', 'goal', str(directory),
                                   'simulation_only', status='running'))
            node = SimpleNamespace(
                node_id='node-1', host='203.0.113.10', port=22, python=sys.executable,
                auth=SimpleNamespace(password=None, identity_file=None), proxy=None,
                public=lambda: {'node_id': 'node-1', 'host': '203.0.113.10', 'port': 22,
                                'remote_root': str(remote_root)},
            )
            grant = LabAuthorization('task-idx', node.public(), (), (str(directory),),
                                     allow_setup=True, owner='task-idx')
            store._repo.save('lab_authorizations', 'task-idx', grant.as_dict(), 0)

            executed_requests = []

            class LocalSubprocessTransport:
                def __enter__(self):
                    return self

                def __exit__(self, *_):
                    return False

                def run(self, command, cwd, **_kwargs):
                    proc = subprocess.run(command, shell=True, cwd=cwd,
                                          capture_output=True, text=True, timeout=20)
                    return {'status': 'succeeded' if proc.returncode == 0 else 'failed',
                            'exit_code': proc.returncode, 'stdout': proc.stdout,
                            'stderr': proc.stderr, 'cleanup_confirmed': True}

            service = LabService(store=store, evidence=evidence, ids=ids,
                                 node_resolver=lambda _nid: node,
                                 transport_factory=lambda _node: LocalSubprocessTransport())

            orig_perform = service._perform

            def spy_perform(g, n, op, req, invoke, **kw):
                executed_requests.append(dict(req))
                return orig_perform(g, n, op, req, invoke, **kw)

            service._perform = spy_perform

            first = service.material('task-idx', str(archive_path), indexed=True)
            self.assertEqual(first['status'], 'succeeded')
            first_index_id = first['material']['index_id']
            self.assertTrue(executed_requests[0]['create'])

            # Second call WITHOUT index_id must reuse the ready index (create=False).
            second = service.material('task-idx', str(archive_path), offset=1, indexed=True)
            self.assertEqual(second['status'], 'succeeded')
            self.assertEqual(second['material']['index_id'], first_index_id)
            self.assertFalse(executed_requests[1]['create'])
            self.assertEqual(len(second['material']['entries']), 1)

            # Direct resolve_index check with mismatched source_identity must mint a new index.
            different_id = {**first['material']['source_identity'], 'st_size': 9999999}
            new_key, _ = material_index.resolve_index(
                service, grant, str(archive_path), None, 0, source_identity=different_id,
            )
            self.assertNotEqual(new_key, first_index_id)

            # Out-of-band file modification on disk: auto-reuse self-heals by marking old stale
            # and building a fresh index transparently.
            archive_path.write_bytes(_make_tar_gz_bytes([
                ('opt/app/README.md', b'updated readme content'),
                ('opt/app/NEW.txt', b'new file'),
                ('opt/app/THIRD.txt', b'third file'),
            ]))
            third = service.material('task-idx', str(archive_path), indexed=True)
            self.assertEqual(third['status'], 'succeeded')
            self.assertNotEqual(third['material']['index_id'], first_index_id)
            self.assertEqual(third['material']['total_entries'], 3)
            old_record = store._repo.load('material_indexes', first_index_id)[0]
            self.assertEqual(old_record['status'], 'stale')


class CleanupLivelockAndEffectPropagationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = KernelStore(Repository(self.root / 'store.db'))
        self.evidence = EvidenceStore(self.root / 'evidence')
        self.ids = IdSequencer(path=self.root / 'ids.db')

    def tearDown(self):
        self.temp.cleanup()

    def _seed_task_with_node(self, task_id, *, status='running'):
        task = Task(task_id, 'prod-1', 'research target', '203.0.113.5:/opt/target',
                    'simulation_only', status=status)
        self.store.create_task(task)
        bind_research_contract(self.store, task, 1.0)
        node = {'node_id': 'node-1', 'host': '203.0.113.5', 'port': 22,
                'dedicated': True, 'authorized': True, 'allow_setup': True,
                'remote_root': '/home/plumb'}
        self.store._repo.save('task_capabilities', task_id, {
            'task_id': task_id, 'node': node, 'services': [],
            'environment_workflow': True, 'remote_target': {'path': '/opt/target'},
        }, 0)
        self.store._repo.save('lab_authorizations', task_id, LabAuthorization(
            task_id, node, ('/opt/target',), allow_setup=True, owner=task_id,
        ).as_dict(), 0)
        initialize_environment(self.store, self.ids, task_id)
        self.store.append_decision(self.ids.mint('op'), {
            'task_id': task_id, 'by': 'operator', 'disposition': 'approved',
        })
        return task

    def test_repair_session_held_skips_session_and_work_loads_when_no_holds_active(self):
        self._seed_task_with_node('task-fast')
        work = WorkOrder('wo-fast', 'task-fast', 'extract', ('extract',), 'extractor',
                         status='running', research_stage='lab:static')
        self.store.create_work_order(work)
        sess = Session('sess-fast', 'wo-fast', 'task-fast', 'expert', status='running')
        self.store.create_session(sess)

        with patch.object(self.store, 'load_session', wraps=self.store.load_session) as spy_sess, \
             patch.object(self.store, 'load_work_order', wraps=self.store.load_work_order) as spy_wo:
            self.assertFalse(repair_session_held(self.store, 'task-fast', 'sess-fast'))
            self.assertEqual(spy_sess.call_count, 0)
            self.assertEqual(spy_wo.call_count, 0)

        # Even with an active hold on another task, passing session= avoids a second load_session.
        self._seed_task_with_node('task-holder')
        self.store.append_event(self.ids.mint('evt'), {
            'kind': HELD, 'task_id': 'task-holder', 'work_order_id': 'wo-holder',
            'session_id': 'sess-holder', 'hold_id': 'environment-hold-fast',
            'node': {'node_id': 'node-1', 'host': '203.0.113.5', 'port': 22},
            'tool': 'plumb_lab_run', 'arguments': {'command': 'true'},
            'affected_consumers': [], 'route_ids': [], 'simulation': True,
        })
        loaded = self.store.load_session('sess-fast')
        with patch.object(self.store, 'load_session', wraps=self.store.load_session) as spy_sess:
            self.assertFalse(repair_session_held(
                self.store, 'task-fast', 'sess-fast', session=loaded))
            self.assertEqual(spy_sess.call_count, 0)

    def test_concurrent_healthy_readonly_and_private_ops_do_not_trigger_consumer_cleanup_pending(self):
        self._seed_task_with_node('task-deploy')
        self._seed_task_with_node('task-reader')
        deploy_wo = WorkOrder('wo-deploy', 'task-deploy', 'deploy', ('deploy',),
                              'deployment_engineer', status='running', operation='research',
                              research_stage='lab:environment:deployment',
                              effective_tags=(ENVIRONMENT_CHANGING, RUNTIME_DEPENDENT))
        reader_wo = WorkOrder('wo-reader', 'task-reader', 'inspect archive', ('inspect',),
                              'extractor', status='running', operation='research',
                              research_stage='lab:static',
                              effective_tags=(STATIC_MATERIAL_DEPENDENT,))
        self.store.create_work_order(deploy_wo)
        self.store.create_work_order(reader_wo)
        self.store.create_session(Session('sess-deploy', 'wo-deploy', 'task-deploy', 'expert',
                                          status='running', lease_owner='owner',
                                          lease_expires_at=9_999_999_999.0, heartbeat_at=1.0))
        self.store.create_session(Session('sess-reader', 'wo-reader', 'task-reader', 'expert',
                                          status='running', lease_owner='owner',
                                          lease_expires_at=9_999_999_999.0, heartbeat_at=1.0))
        for wo_id, sess_id, tid in (
            ('wo-deploy', 'sess-deploy', 'task-deploy'),
            ('wo-reader', 'sess-reader', 'task-reader'),
        ):
            persisted_w = self.store.load_work_order(wo_id).record
            self.store.append_event(self.ids.mint('evt'), {
                'kind': 'research_work_claimed', 'task_id': tid,
                'work_order_id': wo_id, 'session_id': sess_id,
                'lease_owner': 'owner', 'approved_contract': work_basis(persisted_w),
                'bound_contract': work_basis(persisted_w),
                'action_permit': {'kind': 'ordinary'}, 'simulation': True,
            })

        # Concurrent healthy material, read, inspect, and private process operations on the node.
        for op_id, op_name, classification in (
            ('lab-mat-1', 'material', SOURCE_READ),
            ('lab-read-1', 'read', SOURCE_READ),
            ('lab-insp-1', 'inspect', SOURCE_READ),
            ('lab-proc-1', 'process', PRIVATE_PROCESSING),
        ):
            self.store._repo.save('lab_operations', op_id, {
                'operation_id': op_id, 'task_id': 'task-reader', 'work_order_id': 'wo-reader',
                'session_id': 'sess-reader', 'node_id': 'node-1',
                'resource': ['203.0.113.5', 22], 'operation': op_name,
                'operation_effect': {'version': 1, 'classification': classification, 'tokens': []},
                'status': 'running', 'cleanup_confirmed': False,
            }, 0)

        refusal = prepare_repair_refusal(
            self.store, self.ids, self.store.load_work_order('wo-deploy').record,
            'plumb_lab_run', {'command': 'systemctl restart target'}, 'call-deploy-1',
            session_id='sess-deploy',
            effect=operation_effect('plumb_lab_run', {'command': 'systemctl restart target'}),
        )
        self.assertIsNone(refusal)
        holds = active_holds(self.store)
        self.assertEqual(len(holds), 1)
        hold = holds[0]

        # Now verify a genuinely unclean shared/unknown run OR failed op STILL triggers refusal!
        self.store._repo.save('lab_operations', 'lab-dirty-run', {
            'operation_id': 'lab-dirty-run', 'task_id': 'task-reader', 'work_order_id': 'wo-reader',
            'session_id': 'sess-reader', 'node_id': 'node-1',
            'resource': ['203.0.113.5', 22], 'operation': 'run',
            'operation_effect': {'version': 1, 'classification': SHARED_OR_UNKNOWN, 'tokens': []},
            'status': 'running', 'cleanup_confirmed': False,
        }, 0)
        self.assertEqual(_consumer_cleanup_refusal(self.store, hold)['code'],
                         'consumer_cleanup_pending')

        # Confirm cleanup of lab-dirty-run, then add a failed unconfirmed operation -> still blocks.
        dirty, rev = self.store._repo.load('lab_operations', 'lab-dirty-run')
        self.store._repo.save('lab_operations', 'lab-dirty-run',
                              {**dirty, 'status': 'recovered', 'cleanup_confirmed': True}, rev)
        self.assertIsNone(_consumer_cleanup_refusal(self.store, hold))

        self.store._repo.save('lab_operations', 'lab-failed-unclean', {
            'operation_id': 'lab-failed-unclean', 'task_id': 'task-reader',
            'work_order_id': 'wo-reader', 'session_id': 'sess-reader', 'node_id': 'node-1',
            'resource': ['203.0.113.5', 22], 'operation': 'material_index',
            'operation_effect': {'version': 1, 'classification': SOURCE_READ, 'tokens': []},
            'status': 'failed', 'cleanup_confirmed': False,
        }, 0)
        self.assertEqual(_consumer_cleanup_refusal(self.store, hold)['code'],
                         'consumer_cleanup_pending')

    def test_tool_runtime_call_owned_forwards_effect_to_admit_invocation(self):
        self._seed_task_with_node('task-eff')
        local_file = self.root / 'input.bin'
        local_file.write_bytes(b'data')
        wo = WorkOrder('wo-eff', 'task-eff', 'extract', ('extract',), 'extractor',
                       status='running', operation='research', research_stage='lab:static',
                       targets=(str(self.root),),
                       effective_tags=(STATIC_MATERIAL_DEPENDENT,))
        self.store.create_work_order(wo)
        sess = Session('sess-eff', 'wo-eff', 'task-eff', 'expert', status='running',
                       agent_id='agent-eff', lease_owner='owner',
                       lease_expires_at=9_999_999_999.0, heartbeat_at=1.0)
        self.store.create_session(sess)
        self.store._repo.save('agents', 'agent-eff', {
            'agent_id': 'agent-eff', 'task_id': 'task-eff', 'expert_id': 'extractor',
            'active_session_id': 'sess-eff',
        }, 0)
        persisted_wo = self.store.load_work_order('wo-eff').record
        self.store.append_event(self.ids.mint('evt'), {
            'kind': 'research_work_claimed', 'task_id': 'task-eff',
            'work_order_id': 'wo-eff', 'session_id': 'sess-eff',
            'lease_owner': 'owner', 'approved_contract': work_basis(persisted_wo),
            'bound_contract': work_basis(persisted_wo),
            'action_permit': {'kind': 'ordinary'}, 'simulation': True,
        })
        # Also set material_ready + ready so executing gate passes into _admit_invocation.
        env_state, env_rev = self.store._repo.load('lab_environments', 'task-eff')
        self.store._repo.save('lab_environments', 'task-eff',
                              {**env_state, 'status': 'ready', 'material_ready': True}, env_rev)

        config = SimpleNamespace(
            workspace=self.root, research={}, compute={},
            compute_node=lambda *_a: None, secret_paths=lambda: (),
            service=lambda _name: None,
        )
        fake_lab = SimpleNamespace(
            upload=lambda task_id, **kw: {
                'status': 'succeeded', 'cleanup_confirmed': True,
                'remote_path': '/home/plumb/sess-eff/inputs/input.bin',
                'files': [{'path': '/home/plumb/sess-eff/inputs/input.bin', 'bytes': 4}],
                'evidence_ids': ['lab-intent-1', 'lab-receipt-1'],
            },
            resource=None,
        )
        host = HostTools(config, self.store, self.evidence, self.ids,
                         lab=fake_lab, search=object(), captcha=object())
        # Override _specs to include plumb_lab_upload for this session test.
        host._specs = lambda _grant, _work, _sess: ({
            'name': 'plumb_lab_upload',
            'inputSchema': {'type': 'object', 'properties': {'local_path': {'type': 'string'}},
                            'required': ['local_path'], 'additionalProperties': False},
        },)

        from contextlib import contextmanager

        @contextmanager
        def fake_resource(_req, _grant, _name, owner, _eff):
            yield owner.held(exclusive=False)

        host._resource = fake_resource
        session_dir = self.root / 'sessions' / 'sess-eff'
        session_dir.mkdir(parents=True)
        request = SimpleNamespace(
            task_id='task-eff', role='expert', agent_id='agent-eff',
            session_dir=str(session_dir), is_cancelled=lambda: False,
            publish_runtime=None, allowed_read_roots=(str(self.root),), denied_read_paths=(),
        )

        # Previously _call_owned omitted effect=effect on _admit_invocation, causing private
        # plumb_lab_upload to fail with ActionAdmissionError('environment_hold_missing')!
        seen_effects = []
        orig_admit = host._admit_invocation

        def spy_admit(*a, **kw):
            seen_effects.append(kw.get('effect'))
            return orig_admit(*a, **kw)

        host._admit_invocation = spy_admit
        reply = host.call(request, 'plumb_lab_upload', {'local_path': str(local_file)}, 'call-up-1')
        self.assertEqual(reply['status'], 'succeeded', reply)
        self.assertEqual(len(seen_effects), 1)
        self.assertIsNotNone(seen_effects[0])
        self.assertEqual(seen_effects[0].classification, PRIVATE_PROCESSING)
        self.assertEqual(active_holds(self.store), [])


class LegacyTaskHoldSettlementAndRecoveryTest(unittest.TestCase):
    """Reproduce legacy task-43 hold-34 blocking new task-47 while task-47 reads materials."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = KernelStore(Repository(self.root / 'store.db'))
        self.evidence = EvidenceStore(self.root / 'evidence')
        self.ids = IdSequencer(path=self.root / 'ids.db')

    def tearDown(self):
        self.temp.cleanup()

    def _seed_shared_node_task(self, task_id, *, status='running'):
        task = Task(task_id, 'prod-1', 'audit and deploy', '203.0.113.43:/opt/app',
                    'simulation_only', status=status)
        self.store.create_task(task)
        bind_research_contract(self.store, task, 1.0)
        node = {'node_id': 'ecs-shared', 'host': '203.0.113.43', 'port': 22,
                'dedicated': True, 'authorized': True, 'allow_setup': True,
                'remote_root': '/home/plumb'}
        self.store._repo.save('task_capabilities', task_id, {
            'task_id': task_id, 'node': node, 'services': [],
            'environment_workflow': True, 'remote_target': {'path': '/opt/app'},
        }, 0)
        self.store._repo.save('lab_authorizations', task_id, LabAuthorization(
            task_id, node, ('/opt/app',), allow_setup=True, owner=task_id,
        ).as_dict(), 0)
        initialize_environment(self.store, self.ids, task_id)
        self.store.append_decision(self.ids.mint('op'), {
            'task_id': task_id, 'by': 'operator', 'disposition': 'approved',
        })
        return node

    def _seed_legacy_task43_with_admitted_hold34(self, *, task43_status, recovered_cleanup):
        node = self._seed_shared_node_task('task-43', status='running')
        wo43 = WorkOrder('wo-43-deploy', 'task-43', 'deploy app', ('deploy',),
                         'deployment_engineer', status='blocked' if task43_status != 'paused' else 'paused',
                         operation='research', research_stage='lab:environment:deployment',
                         effective_tags=(ENVIRONMENT_CHANGING, RUNTIME_DEPENDENT))
        self.store.create_work_order(wo43)
        sess43 = Session('sess-43', 'wo-43-deploy', 'task-43', 'expert', status='blocked')
        self.store.create_session(sess43)

        hold = {
            'kind': HELD, 'task_id': 'task-43', 'work_order_id': 'wo-43-deploy',
            'session_id': 'sess-43', 'call_id': 'call-34', 'hold_id': 'environment-hold-34',
            'node': {'node_id': node['node_id'], 'host': node['host'], 'port': node['port']},
            'tool': 'plumb_lab_run', 'arguments': {'command': './install.sh'},
            'affected_consumers': [], 'route_ids': [], 'simulation': True,
        }
        self.store.append_event(self.ids.mint('evt'), hold)
        record_change_admission(
            self.store, self.ids, wo43, 'plumb_lab_run', {'command': './install.sh'},
            'call-34', session_id='sess-43',
            effect=operation_effect('plumb_lab_run', {'command': './install.sh'}),
        )
        # Historical host_tool_calls row still carries cleanup_confirmed=False from interruption,
        # linked via result.operation_id='lab-op-43' to lab_operations!
        call_result = {'status': 'failed', 'cleanup_confirmed': False,
                       'operation_id': 'lab-op-43', 'error': 'SSH stream interrupted'}
        self.store._repo.save('host_tool_calls', 'sess-43:call-34', {
            'task_id': 'task-43', 'work_order_id': 'wo-43-deploy', 'session_id': 'sess-43',
            'call_id': 'call-34', 'name': 'plumb_lab_run',
            'arguments': {'command': './install.sh'}, 'status': 'finished',
            'invoked_at': 10.0, 'result': call_result, 'raw_result': dict(call_result),
            'operation_effect': operation_effect('plumb_lab_run', {'command': './install.sh'}).as_dict(),
        }, 0)
        self.store._repo.save('lab_operations', 'lab-op-43', {
            'operation_id': 'lab-op-43', 'task_id': 'task-43', 'work_order_id': 'wo-43-deploy',
            'session_id': 'sess-43', 'node_id': 'ecs-shared',
            'resource': ['203.0.113.43', 22], 'operation': 'run',
            'operation_effect': operation_effect('plumb_lab_run', {'command': './install.sh'}).as_dict(),
            'status': 'recovered' if recovered_cleanup else 'failed',
            'cleanup_confirmed': bool(recovered_cleanup),
        }, 0)
        stored_task43 = self.store.load_task('task-43')
        self.store.save_task(Stored(stored_task43.record.with_status(task43_status),
                                    stored_task43.revision))
        return hold

    def _seed_task47_with_inflight_material_read(self):
        self._seed_shared_node_task('task-47', status='running')
        wo47_static = WorkOrder('wo-47-static', 'task-47', 'read package', ('read',),
                                'extractor', status='running', operation='research',
                                research_stage='lab:static',
                                effective_tags=(STATIC_MATERIAL_DEPENDENT,))
        wo47_deploy = WorkOrder('wo-47-deploy', 'task-47', 'deploy target', ('deploy',),
                                'deployment_engineer', status='running', operation='research',
                                research_stage='lab:environment:deployment',
                                effective_tags=(ENVIRONMENT_CHANGING, RUNTIME_DEPENDENT))
        self.store.create_work_order(wo47_static)
        self.store.create_work_order(wo47_deploy)
        self.store.create_session(Session('sess-47-static', 'wo-47-static', 'task-47',
                                          'expert', status='running', lease_owner='owner',
                                          lease_expires_at=9_999_999_999.0, heartbeat_at=1.0))
        self.store.create_session(Session('sess-47-deploy', 'wo-47-deploy', 'task-47',
                                          'expert', status='running', lease_owner='owner',
                                          lease_expires_at=9_999_999_999.0, heartbeat_at=1.0))
        for wo_id, sid in (('wo-47-static', 'sess-47-static'),
                           ('wo-47-deploy', 'sess-47-deploy')):
            persisted = self.store.load_work_order(wo_id).record
            self.store.append_event(self.ids.mint('evt'), {
                'kind': 'research_work_claimed', 'task_id': 'task-47',
                'work_order_id': wo_id, 'session_id': sid,
                'lease_owner': 'owner', 'approved_contract': work_basis(persisted),
                'bound_contract': work_basis(persisted),
                'action_permit': {'kind': 'ordinary'}, 'simulation': True,
            })
        # Active material read in task-47 across lab_operations, host_tool_calls, and resource waits!
        mat_row = {
            'operation_id': 'lab-op-47-mat', 'task_id': 'task-47',
            'work_order_id': 'wo-47-static', 'session_id': 'sess-47-static',
            'node_id': 'ecs-shared', 'resource': ['203.0.113.43', 22],
            'operation': 'material',
            'operation_effect': {'version': 1, 'classification': SOURCE_READ, 'tokens': []},
            'status': 'running', 'cleanup_confirmed': False,
        }
        self.store._repo.save('lab_operations', 'lab-op-47-mat', mat_row, 0)
        self.store._repo.save('host_tool_calls', 'sess-47-static:call-mat-1', {
            'task_id': 'task-47', 'work_order_id': 'wo-47-static',
            'session_id': 'sess-47-static', 'call_id': 'call-mat-1',
            'name': 'plumb_lab_material', 'arguments': {'path': '/opt/app/pkg.tar.gz'},
            'status': 'running',
            'operation_effect': {'version': 1, 'classification': SOURCE_READ, 'tokens': []},
        }, 0)
        self.store._repo.save('session_resource_waits', 'sess-47-static', {
            'task_id': 'task-47', 'work_order_id': 'wo-47-static',
            'session_id': 'sess-47-static', 'tool': 'plumb_lab_material',
            'status': 'acquired', 'resource': 'laboratory_node',
        }, 0)
        return mat_row

    def test_call_cleanup_confirmed_recognizes_recovered_plain_operation_id(self):
        hold = self._seed_legacy_task43_with_admitted_hold34(
            task43_status='blocked', recovered_cleanup=False)
        call_row = self.store._repo.load('host_tool_calls', 'sess-43:call-34')[0]
        self.assertFalse(_call_cleanup_confirmed(self.store, call_row))
        self.assertFalse(_owner_cleanup_confirmed(self.store, hold))

        op_row, rev = self.store._repo.load('lab_operations', 'lab-op-43')
        self.store._repo.save('lab_operations', 'lab-op-43',
                              {**op_row, 'status': 'recovered', 'cleanup_confirmed': True}, rev)
        self.assertTrue(_call_cleanup_confirmed(self.store, call_row))
        self.assertTrue(_owner_cleanup_confirmed(self.store, hold))

    def test_terminal_peer_task43_hold_is_reclaimed_while_task47_runs_material_read(self):
        hold = self._seed_legacy_task43_with_admitted_hold34(
            task43_status='blocked', recovered_cleanup=True)
        mat_row = self._seed_task47_with_inflight_material_read()

        self.assertFalse(_in_scope(self.store, hold, mat_row))
        self.assertTrue(_known_resources_clear(self.store, hold))

        # Before reconciliation, hold-34 is active; prepare_repair_refusal on task-47 auto-reconciles
        # hold-34 AND does not livelock on task-47's own parallel material read!
        self.assertEqual([h['hold_id'] for h in active_holds(self.store)], ['environment-hold-34'])
        wo47_deploy = self.store.load_work_order('wo-47-deploy').record
        refusal = prepare_repair_refusal(
            self.store, self.ids, wo47_deploy,
            'plumb_lab_run', {'command': './deploy-47.sh'}, 'call-47-1',
            session_id='sess-47-deploy',
            effect=operation_effect('plumb_lab_run', {'command': './deploy-47.sh'}),
        )
        self.assertIsNone(refusal)
        released = [e for _, e, _ in self.store._repo.list_collection('events', kinds=(RELEASED,))
                    if e.get('hold_id') == 'environment-hold-34']
        self.assertEqual(len(released), 1)
        self.assertEqual(released[0]['reason_code'], 'peer_task_settled')
        self.assertIn('peer_task_settled', released[0]['reason'])
        # Only task-47's brand-new hold is now active.
        current_holds = active_holds(self.store)
        self.assertEqual([h['task_id'] for h in current_holds], ['task-47'])

    def test_paused_peer_task43_admitted_hold_is_reclaimed_only_when_clean_and_not_deadlocked_by_task47(self):
        # First verify that while lab-op-43 is NOT cleanup_confirmed, paused hold-34 is retained!
        hold = self._seed_legacy_task43_with_admitted_hold34(
            task43_status='paused', recovered_cleanup=False)
        self._seed_task47_with_inflight_material_read()

        with self.store.transaction() as tx:
            reconcile_holds(tx, self.ids, 'task-47')
        self.assertEqual([h['hold_id'] for h in active_holds(self.store)], ['environment-hold-34'])
        wo47_deploy = self.store.load_work_order('wo-47-deploy').record
        self.assertEqual(repair_hold_refusal(self.store, wo47_deploy)['code'],
                         'shared_environment_hold')

        # Mark task-43's environment ready beforehand to verify light invalidation on release.
        env43, env43_rev = self.store._repo.load('lab_environments', 'task-43')
        self.store._repo.save('lab_environments', 'task-43', {**env43, 'status': 'ready'}, env43_rev)

        # Now LabService.recover() confirms lab-op-43 cleanup -> reconcile_holds safely releases
        # paused task-43's hold-34 even while task-47's material read is actively running!
        op_row, op_rev = self.store._repo.load('lab_operations', 'lab-op-43')
        self.store._repo.save('lab_operations', 'lab-op-43',
                              {**op_row, 'status': 'recovered', 'cleanup_confirmed': True}, op_rev)
        self.assertTrue(_known_resources_clear(self.store, hold))

        with self.store.transaction() as tx:
            reconcile_holds(tx, self.ids, 'task-47')
        self.assertEqual(active_holds(self.store), [])
        released = [e for _, e, _ in self.store._repo.list_collection('events', kinds=(RELEASED,))
                    if e.get('hold_id') == 'environment-hold-34']
        self.assertEqual(len(released), 1)
        self.assertEqual(released[0]['reason_code'], 'paused_owner_cleanup_settled')
        env43_after = self.store._repo.load('lab_environments', 'task-43')[0]
        self.assertNotEqual(env43_after['status'], 'ready')
        self.assertIsNone(repair_hold_refusal(self.store, wo47_deploy))

    def test_recover_task_calls_reconcile_holds_and_releases_paused_task_hold(self):
        self._seed_legacy_task43_with_admitted_hold34(
            task43_status='pausing', recovered_cleanup=True)
        outcome = recover_task(
            store=self.store, evidence=self.evidence, ids=self.ids,
            task_id='task-43', resume=False,
            cleanup_callback=lambda _tid: {'cleanup_confirmed': True},
        )
        self.assertTrue(outcome['recovered'])
        self.assertEqual(outcome['status'], 'paused')
        self.assertEqual(active_holds(self.store), [])

    def test_plumb_service_list_holds_and_release_hold_safety_and_force(self):
        self._seed_legacy_task43_with_admitted_hold34(
            task43_status='paused', recovered_cleanup=False)
        service = object.__new__(PlumbService)
        service._store = self.store
        service._ids = self.ids
        service._kernel = SimpleNamespace(_product_id='prod-1')

        listed = service.list_holds()
        self.assertEqual(len(listed), 1)
        self.assertEqual(listed[0]['hold_id'], 'environment-hold-34')
        self.assertFalse(listed[0]['owner_cleanup_confirmed'])

        # Unforced release must refuse when cleanup is not confirmed.
        with self.assertRaisesRegex(ValueError, 'force=True'):
            service.release_hold('environment-hold-34', reason='manual check', force=False)

        # Forced release succeeds with audit trail and marks forced=True.
        receipt = service.release_hold('environment-hold-34', reason='emergency unlock', force=True)
        self.assertTrue(receipt['released'])
        self.assertTrue(receipt['forced'])
        self.assertEqual(receipt['reason_code'], 'operator_force_released')
        self.assertEqual(service.list_holds(), [])

        # Idempotent second call reports already_released.
        again = service.release_hold('environment-hold-34', reason='emergency unlock', force=True)
        self.assertFalse(again['released'])
        self.assertTrue(again['already_released'])

    def test_cli_holds_list_and_release_dispatch(self):
        from plumb.cli.main import main

        self._seed_legacy_task43_with_admitted_hold34(
            task43_status='blocked', recovered_cleanup=True)
        service = object.__new__(PlumbService)
        service._store = self.store
        service._ids = self.ids
        service._kernel = SimpleNamespace(_product_id='prod-1')
        service.shutdown_worker = lambda: None

        out_list = io.StringIO()
        code_list = main(['holds', 'list'], service_factory=lambda _args: service, out=out_list)
        self.assertEqual(code_list, 0)
        body_list = json.loads(out_list.getvalue())
        self.assertTrue(body_list['ok'])
        self.assertEqual(len(body_list['data']['holds']), 1)

        out_rel = io.StringIO()
        code_rel = main(['holds', 'release', 'environment-hold-34', '--reason', 'ops_clear'],
                        service_factory=lambda _args: service, out=out_rel)
        self.assertEqual(code_rel, 0)
        body_rel = json.loads(out_rel.getvalue())
        self.assertTrue(body_rel['ok'])
        self.assertTrue(body_rel['data']['released'])
        self.assertEqual(active_holds(self.store), [])


class LayeringDisciplineTest(unittest.TestCase):
    def test_contracts_and_persistence_have_zero_upward_imports(self):
        src_root = Path(__file__).resolve().parents[1] / 'src' / 'plumb'
        forbidden_for_contracts = {
            'persistence', 'kernel', 'service', 'workflow', 'adapters', 'executor', 'cli',
        }
        forbidden_for_persistence = {
            'kernel', 'service', 'workflow', 'adapters', 'executor', 'cli',
        }
        violations = []
        for layer, forbidden in (
            ('contracts', forbidden_for_contracts),
            ('persistence', forbidden_for_persistence),
        ):
            for py_file in (src_root / layer).rglob('*.py'):
                tree = ast.parse(py_file.read_text(encoding='utf-8'), filename=str(py_file))
                for node in ast.walk(tree):
                    modules = []
                    if isinstance(node, ast.Import):
                        modules.extend(alias.name for alias in node.names)
                    elif isinstance(node, ast.ImportFrom) and node.module:
                        modules.append(node.module)
                    for mod in modules:
                        parts = mod.split('.')
                        if len(parts) >= 2 and parts[0] == 'plumb' and parts[1] in forbidden:
                            violations.append(f'{py_file}: imports {mod}')
        self.assertEqual(violations, [])


if __name__ == '__main__':
    unittest.main()
