"""File-backed delivery regression: real staging/store, isolated fake SSH filesystem."""

from contextlib import contextmanager
from dataclasses import replace
import hashlib
import io
import json
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from plumb.adapters.lab_ssh import SSHLab
from plumb.contracts.lab import LabAuthorization
from plumb.contracts.artifact_source import MAX_ARTIFACT_SOURCE_BYTES, default_media_type
from plumb.contracts.tool_errors import ToolArgumentError
from plumb.executor.probe_tools import ArtifactProbe, artifact_probe_inputs
from plumb.executor.tool_contracts import TOOL_CONTRACT_VERSION, schema_shape
from plumb.kernel.artifact_staging import (
    artifact_batch_submit_spec, artifact_submit_spec, batch_replay, stage_artifact,
    staged_submissions, stage_artifact_batch)
from plumb.kernel.artifacts import collect_artifacts
from plumb.kernel.ids import IdSequencer
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.store import KernelStore
from plumb.kernel.store import Stored
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.service.lab import LabService
from plumb.service.lab_resources import LabCallContext
from plumb.service.tool_runtime import HostTools


class RemoteFile(io.BytesIO):
    def __init__(self, data, *, stat_size=None, mtime=1):
        super().__init__(data)
        self._stat_size, self._mtime = stat_size, mtime

    def stat(self):
        size = self._stat_size if self._stat_size is not None else len(self.getvalue())
        return SimpleNamespace(st_mode=stat.S_IFREG | 0o600, st_size=size, st_mtime=self._mtime)


class FakeSFTP:
    def __init__(self, files, file_sizes=None):
        self.files, self.symlinks = files, set()
        self.file_sizes, self.file_opens = file_sizes or {}, {}

    def lstat(self, path):
        return SimpleNamespace(st_mode=stat.S_IFLNK if path in self.symlinks else stat.S_IFREG)

    def open(self, path, mode):
        self.file_opens[path] = self.file_opens.get(path, 0) + 1
        return RemoteFile(self.files[path], stat_size=self.file_sizes.get(path))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


class SourceDeliveryTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = KernelStore(Repository(self.root / 'test.db'))
        self.evidence, self.ids = EvidenceStore(self.root / 'evidence'), IdSequencer()
        self.store.create_task(Task('task', 'product', 'Extract', 'fixture', 'simulation_only', status='running'))
        self.store.create_work_order(WorkOrder('old-work', 'task', 'Extract', (), 'extractor', status='blocked'))
        self.store.create_work_order(WorkOrder('work', 'task', 'Extract', (), 'extractor', status='running',
            replacement_of='old-work', artifact_contract={'csv_columns': {'manifest.csv': ['id', 'description']}}))
        self.session = Session('current', 'work', 'task', 'expert', delivery_contract_version=2,
                               logical_delivery_id='current', agent_id='agent')
        self.store.create_session(self.session)
        self.store.create_session(Session('previous', 'old-work', 'task', 'expert', status='blocked'))
        self.data = ('id,description\n' + ''.join(f'{i},"中文 entry {i}, detail"\n' for i in range(100000))).encode()
        self.source = {'kind': 'lab_file', 'source_ref': 'previous', 'path': 'out/manifest.csv',
                       'expected_bytes': len(self.data), 'expected_sha256': hashlib.sha256(self.data).hexdigest()}
        self.args = {'relative_path': 'manifest.csv', 'media_type': 'text/csv',
                     'source': self.source, 'evidence_refs': []}
        self.grant = LabAuthorization('task', {'remote_root': '/lab', 'node_id': 'node'}, (), owner='fixture')
        self.remote_path = self.grant.session_directory('previous') + '/out/manifest.csv'
        self.sftp = FakeSFTP({self.remote_path: self.data})
        self.node = SimpleNamespace(node_id='node', host='node', port=22, auth=SimpleNamespace(password=None))
        self.opens = 0

        @contextmanager
        def transport_factory(node):
            self.opens += 1
            transport = SSHLab(node)
            transport._sftp = lambda: self.sftp
            yield transport

        self.lab = LabService(store=self.store, evidence=self.evidence, ids=self.ids,
                              node_resolver=lambda _: self.node, transport_factory=transport_factory)
        self.lab._grant = lambda *args, **kwargs: (self.grant, self.node)
        self.owner = LabCallContext('task', 'work', 'agent', 'current').held()

    def submit(self, args=None, call_id='call'):
        return stage_artifact(self.store, self.evidence, self.ids, self.session, args or self.args, call_id,
                              resolve_source=lambda source: self.lab.receive_artifact('task', source, context=self.owner))

    def test_multimegabyte_csv_roundtrip_and_replay_without_remote_file(self):
        self.assertGreater(len(self.data), 2600581)
        result = self.submit()
        self.assertEqual(result['status'], 'succeeded')
        self.assertEqual(result['sha256'], self.source['expected_sha256'])
        self.assertNotIn('content', result)
        self.sftp.files.clear()
        self.assertEqual(result, self.submit())
        self.assertEqual(self.opens, 1)
        manifest = collect_artifacts({'artifacts': [], 'artifact_refs': [result['artifact_ref']]}, self.root,
            self.evidence, task_id='task', session_id='current', work_order_id='work', attempt=1,
            store=self.store, session=self.session)
        self.assertEqual((self.root / 'out-current/manifest.csv').read_bytes(), self.data)
        self.assertEqual(self.evidence.read_bytes('task', manifest[0]['artifact_ref']), self.data)
        # Durable transport receipts contain only metadata, not the source CSV/base64.
        operation = self.store._repo.list_collection('lab_operations')[0][1]
        self.assertEqual(operation['bytes'], len(self.data))
        self.assertNotIn('description', json.dumps(operation))
        self.assertTrue(operation['cleanup_confirmed'])

    def test_missing_evidence_refs_becomes_explicit_empty_citation(self):
        result = self.submit({key: value for key, value in self.args.items()
                              if key != 'evidence_refs'}, call_id='implicit-citation')
        self.assertEqual(result['status'], 'succeeded')
        row, = staged_submissions(self.store, self.evidence, self.session, [result['artifact_ref']])
        self.assertEqual(row['evidence_refs'], [])
        self.assertEqual(self.store._repo.list_collection('host_tool_refusals'), [])

    def test_provider_location_metadata_is_dropped(self):
        result = self.submit({**self.args, 'absolute_path': '/lab/out/manifest.csv',
                              'workspace': '/lab'}, call_id='location-metadata')
        self.assertEqual(result['status'], 'succeeded')
        row, = staged_submissions(self.store, self.evidence, self.session, [result['artifact_ref']])
        self.assertEqual(row['relative_path'], 'manifest.csv')
        self.assertNotIn('absolute_path', row)
        self.assertNotIn('workspace', row)

    def test_selected_refs_cannot_publish_two_revisions_of_one_path(self):
        first = self.submit(call_id='first')
        second = self.submit(call_id='second')
        self.assertNotEqual(first['artifact_ref'], second['artifact_ref'])
        reads = []
        original_read = self.evidence.read_bytes

        def counted_read(task_id, reference):
            reads.append(reference)
            return original_read(task_id, reference)

        with patch.object(self.evidence, 'read_bytes', side_effect=counted_read):
            with self.assertRaisesRegex(ValueError, 'artifact paths must be unique'):
                staged_submissions(self.store, self.evidence, self.session,
                                   [first['artifact_ref'], second['artifact_ref']])
        self.assertEqual(reads, [])

    def test_selected_refs_cannot_cross_a_logical_delivery(self):
        first = self.submit(call_id='first')
        other = replace(self.session, session_id='other-session',
                        logical_delivery_id='other-logical')
        self.store.create_session(other)
        with self.assertRaisesRegex(
                ValueError, 'not staged for this author and logical delivery'):
            staged_submissions(self.store, self.evidence, other, [first['artifact_ref']])

    def test_inline_probe_remains_compatible(self):
        checks = []
        probe = ArtifactProbe(self.root, checks, artifact_submit_spec())
        for index, args in enumerate(artifact_probe_inputs()):
            probe.submit(args, str(index))
        self.assertTrue(all(row['status'] == 'succeeded' for row in checks))

    def test_current_session_source(self):
        path = self.grant.session_directory('current') + '/out/manifest.csv'
        self.sftp.files[path] = self.data
        result = self.submit({**self.args, 'source': {**self.source, 'source_ref': 'current'}})
        self.assertEqual(result['status'], 'succeeded')

    def test_pause_after_reception_prevents_staging(self):
        def receive(source):
            task = self.store.load_task('task')
            self.store.save_task(Stored(replace(task.record, status='paused'), task.revision))
            return self.data

        with self.assertRaises(ValueError):
            stage_artifact(self.store, self.evidence, self.ids, self.session, self.args, 'pause',
                           resolve_source=receive)
        self.assertEqual(self.store._repo.list_collection('artifact_staging'), [])

    def test_source_integrity_format_and_utf8_fail_before_staging(self):
        for data, source in [(self.data, {**self.source, 'expected_sha256': '0' * 64}), (b'\xff\xfe', None)]:
            with self.subTest(data=data[:20]):
                self.sftp.files[self.remote_path] = data
                source = source or {**self.source, 'expected_bytes': len(data),
                                    'expected_sha256': hashlib.sha256(data).hexdigest()}
                with self.assertRaises(ToolArgumentError):
                    self.submit({**self.args, 'source': source})
                self.assertEqual(self.store._repo.list_collection('artifact_staging'), [])

        xml_output = b'wrong,header\n1,2\n'
        self.sftp.files[self.remote_path] = xml_output
        source = {**self.source, 'expected_bytes': len(xml_output),
                  'expected_sha256': hashlib.sha256(xml_output).hexdigest()}
        result = self.submit({**self.args, 'source': source})
        self.assertEqual(result['code'], 'artifact_validation_failed')
        self.assertEqual(result['staging_status'], 'not_staged')
        self.assertEqual(self.store._repo.list_collection('artifact_staging'), [])

    def test_same_call_cannot_change_source_or_switch_mode(self):
        self.submit()
        with self.assertRaises(ValueError):
            self.submit({**self.args, 'source': {**self.source, 'path': 'out/other.csv'}})
        with self.assertRaises(ValueError):
            self.submit({'relative_path': 'manifest.csv', 'media_type': 'text/csv',
                         'content': self.data.decode(), 'evidence_refs': []})
        self.assertEqual(self.opens, 1)

    def test_crash_after_intent_replays_pinned_bytes(self):
        with patch.object(self.evidence, 'put', side_effect=OSError('disk failure')):
            # Bypass lab receipts to inject failure specifically after the staging intent.
            with self.assertRaises(OSError):
                stage_artifact(self.store, self.evidence, self.ids, self.session, self.args, 'call',
                               resolve_source=lambda _: self.data)
        self.sftp.files.clear()
        self.assertEqual(self.submit()['status'], 'succeeded')
        self.assertEqual(self.opens, 0)

    def test_cancel_during_transfer_leaves_no_staging_and_clean_receipt(self):
        count = 0

        def cancelled():
            nonlocal count
            count += 1
            return count > 10

        with self.assertRaises(InterruptedError):
            stage_artifact(self.store, self.evidence, self.ids, self.session, self.args, 'cancel',
                resolve_source=lambda source: self.lab.receive_artifact('task', source,
                    context=self.owner, cancelled=cancelled))
        self.assertEqual(self.store._repo.list_collection('artifact_staging'), [])
        operation = self.store._repo.list_collection('lab_operations')[0][1]
        self.assertEqual(operation['status'], 'cancelled')
        self.assertTrue(operation['cleanup_confirmed'])

    def test_unknown_unrelated_cross_task_and_live_sessions_rejected(self):
        self.store.create_work_order(WorkOrder('other-work', 'task', 'Other', (), 'extractor'))
        for sid, wid, tid, status in [('unrelated', 'other-work', 'task', 'finished'),
                                      ('foreign', 'work', 'other-task', 'finished'),
                                      ('live', 'work', 'task', 'running')]:
            self.store.create_session(Session(sid, wid, tid, 'expert', status=status))
        for sid in ('missing', 'unrelated', 'foreign', 'live'):
            with self.subTest(sid=sid), self.assertRaises(ValueError):
                self.submit({**self.args, 'source': {**self.source, 'source_ref': sid}})
        self.assertEqual(self.opens, 0)

    def test_source_shape_path_and_size_rejected_before_io(self):
        for override in ({'path': '/etc/passwd'}, {'path': 'out/../secret'}, {'path': 'work/a'},
                         {'path': 'out//a'}, {'expected_bytes': True}, {'expected_bytes': 0},
                         {'expected_bytes': 64 * 1024 * 1024 + 1}, {'expected_sha256': 'bad'},
                         {'kind': 'local_file'}, {'source_ref': '../other'}, {'extra': 'field'}):
            with self.subTest(override=override), self.assertRaises(ToolArgumentError):
                self.submit({**self.args, 'source': {**self.source, **override}})
        for args in ({**self.args, 'content': 'id,description\n'},
                     {key: value for key, value in self.args.items() if key != 'source'}):
            with self.assertRaises(ToolArgumentError):
                self.submit(args)
        self.assertEqual(self.opens, 0)

    def test_symlink_and_size_mismatch_fail_cleanly(self):
        self.sftp.symlinks.add('/lab/task-fixture/sessions/previous/out')
        with self.assertRaisesRegex(ValueError, 'symlinks'):
            self.submit()
        self.sftp.symlinks.clear()
        with self.assertRaisesRegex(ValueError, 'byte size'):
            self.submit({**self.args, 'source': {**self.source, 'expected_bytes': len(self.data) - 1}})
        self.assertEqual(self.store._repo.list_collection('artifact_staging'), [])

    def test_model_visible_v4_schema_matches_provider_normalization(self):
        shape = schema_shape(artifact_submit_spec()['inputSchema'])
        self.assertEqual(shape['oneOf'], [
            {'type': 'object', 'properties': {}, 'required': ['content']},
            {'type': 'object', 'properties': {}, 'required': ['source']},
        ])
        self.assertEqual(TOOL_CONTRACT_VERSION, 7)

    def test_batch_plan_roundtrip_text_and_binary(self):
        args, items, data = self._batch_fixture()
        path = self.grant.session_directory('current') + '/out/artifact_batch_plan.json'
        self.sftp.files[path] = json.dumps(items, ensure_ascii=False).encode()
        tools = HostTools.__new__(HostTools)
        tools.store, tools.evidence, tools.ids, tools.lab = self.store, self.evidence, self.ids, self.lab
        tools._owner = lambda _: self.owner
        tools._specs = lambda *args: (artifact_batch_submit_spec(),)
        self.store._repo.save('agents', 'agent', {'active_session_id': 'current'}, 0)
        request = SimpleNamespace(task_id='task', role='expert', session_dir=str(self.root / 'current'),
                                  agent_id='agent', is_cancelled=lambda: False)
        with patch('plumb.service.tool_runtime.grant_for', return_value={'node': {'node_id': 'node'}}):
            args = {key: value for key, value in args.items() if key != 'evidence_refs'}
            result = tools.call(request, 'plumb_artifact_submit_batch', args, 'batch-call')
        self.assertEqual(result['status'], 'succeeded')
        self.assertEqual(self.opens, 2)  # one plan read, one shared SFTP stream for all items
        self.assertEqual(result['count'], 3)
        self.assertEqual(result['bytes'], sum(map(len, data.values())))
        collected = collect_artifacts({'artifact_refs': result['artifact_refs']}, self.root,
            self.evidence, task_id='task', session_id='current', work_order_id='work', attempt=1,
            store=self.store, session=self.session)
        self.assertEqual((self.root / 'out-current/analysis_report.md').read_bytes(), data['analysis'])
        self.assertEqual((self.root / 'out-current/backend/app.jar').read_bytes(), data['binary'])
        self.assertEqual(collected[2]['binary'], True)
        operation = self.store._repo.list_collection('lab_operations')[-1][1]
        receipt = json.dumps(operation, ensure_ascii=False)
        self.assertNotIn('binary-jar-content', receipt)
        self.assertEqual(operation['operation'], 'artifact_receive_batch')
        self.assertEqual(operation['duration_s'] >= 0, True)

        with patch('plumb.service.tool_runtime.grant_for', return_value={'node': {'node_id': 'node'}}):
            replay = tools.call(request, 'plumb_artifact_submit_batch', args, 'batch-call')
        self.assertEqual(replay['status'], 'succeeded')
        staged = staged_submissions(self.store, self.evidence, self.session, replay['artifact_refs'])
        self.assertTrue(staged)
        self.assertTrue(all(row['evidence_refs'] == [] for row in staged))
        normalized = [event for event in self.store.list_events('task')
                      if event['kind'] == 'artifact_evidence_refs_normalized']
        self.assertEqual(len(normalized), 1)
        self.assertEqual(normalized[0]['tool'], 'plumb_artifact_submit_batch')
        self.assertEqual(replay['artifact_refs'], result['artifact_refs'])
        self.assertEqual(self.opens, 3)  # only the compact plan is reread; no item transfer

    def test_batch_rejects_invalid_item_and_leaves_no_visible_staged_output(self):
        args, items, data = self._batch_fixture()
        path = self.grant.session_directory('current') + '/out/artifact_batch_plan.json'
        self.sftp.files[path] = json.dumps(items, ensure_ascii=False).encode()
        result = stage_artifact_batch(self.store, self.evidence, self.ids, self.session, args, 'bad-batch',
            [{'path': 'out/analysis_report.md', 'relative_path': 'analysis.csv',
              'media_type': 'text/csv',
              'data_loader': lambda: b'entry_id,path\n1'}])
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(result['code'], 'artifact_validation_failed')
        self.assertEqual(result['staging_status'], 'not_staged')
        visible = [row for _, row, _ in self.store._repo.list_collection('artifact_staging')
                  if row.get('status') == 'staged']
        self.assertEqual(visible, [])

        visible = [row for _, row, _ in self.store._repo.list_collection('artifact_staging')
                  if row.get('status') == 'staged']
        self.assertEqual(visible, [])

    def test_batch_preflights_all_items_before_staging(self):
        args, items, data = self._batch_fixture()
        path = self.grant.session_directory('current') + '/out/artifact_batch_plan.json'
        self.sftp.files[path] = json.dumps(items, ensure_ascii=False).encode()
        prepared = [
            {'path': 'out/analysis_report.md', 'relative_path': 'analysis.csv',
             'media_type': 'text/csv', 'data_loader': lambda: b'entry_id,path\n1,valid\n'},
            {'path': 'out/bad.csv', 'relative_path': 'bad.csv', 'media_type': 'text/csv',
             'data_loader': lambda: b'id,description\n1,\"broken\"x\n'},
        ]
        result = stage_artifact_batch(self.store, self.evidence, self.ids, self.session, args,
                                      'bad-second-item', prepared)
        self.assertEqual(result['code'], 'artifact_validation_failed')
        self.assertEqual(result['validation']['relative_path'], 'bad.csv')
        self.assertEqual(result['validation']['item_index'], 1)
        self.assertEqual(self.store._repo.list_collection('artifact_staging'), [])

    def test_batch_stages_three_items_and_finalizes_the_whole_batch(self):
        args, _items, _data = self._batch_fixture()
        prepared = [
            {'path': 'out/analysis_report.md', 'relative_path': 'analysis_report.md',
             'media_type': 'text/markdown', 'data': b'# report\ncomplete\n'},
            {'path': 'out/extraction_manifest.csv', 'relative_path': 'extraction_manifest.csv',
             'media_type': 'text/csv', 'data': b'entry_id,path\n1,backend/app.jar\n'},
            {'path': 'out/backend/app.jar', 'relative_path': 'backend/app.jar',
             'media_type': 'application/java-archive', 'data': b'binary-jar-content'},
        ]
        result = stage_artifact_batch(self.store, self.evidence, self.ids, self.session, args,
                                      'three-items', prepared)
        self.assertEqual(result['status'], 'succeeded')
        self.assertEqual(result['count'], 3)
        rows = sorted((row for _, row, _ in self.store._repo.list_collection('artifact_staging')
                       if row.get('batch_call_id') == 'three-items'), key=lambda row: row['batch_index'])
        self.assertEqual([row['status'] for row in rows], ['staged'] * 3)
        self.assertEqual([row['batch_index'] for row in rows], [0, 1, 2])
        for row, item in zip(rows, prepared):
            self.assertEqual(self.evidence.read_bytes('task', row['artifact_ref']), item['data'])

    def test_incomplete_batch_cannot_substitute_a_changed_suffix(self):
        args, _items, _data = self._batch_fixture()
        prefix = [
            {'path': 'out/analysis_report.md', 'relative_path': 'analysis_report.md',
             'media_type': 'text/markdown', 'data': b'# report\ncomplete\n'},
            {'path': 'out/extraction_manifest.csv', 'relative_path': 'extraction_manifest.csv',
             'media_type': 'text/csv', 'data': b'entry_id,path\n1,backend/app.jar\n'},
        ]
        suffix = {'path': 'out/backend/app.jar', 'relative_path': 'backend/app.jar',
                  'media_type': 'application/java-archive', 'data': b'binary-jar-content'}
        original_put = self.evidence.put
        puts = []

        def fail_after_two(task_id, evidence_id, content, **kwargs):
            puts.append(evidence_id)
            if len(puts) == 2:
                raise OSError('simulated crash after the second blob')
            return original_put(task_id, evidence_id, content, **kwargs)

        with patch.object(self.evidence, 'put', side_effect=fail_after_two):
            with self.assertRaises(OSError):
                stage_artifact_batch(self.store, self.evidence, self.ids, self.session, args,
                                     'pinned-call', prefix + [suffix])
        changed_suffix = {**suffix, 'data': b'changed-later-content'}
        with self.assertRaisesRegex(ValueError, 'different complete batch'):
            stage_artifact_batch(self.store, self.evidence, self.ids, self.session, args,
                                 'pinned-call', prefix + [changed_suffix])
        rows = [row for _, row, _ in self.store._repo.list_collection('artifact_staging')
                if row.get('batch_call_id') == 'pinned-call']
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(row['status'] == 'intent' for row in rows))

    def test_failed_finalization_leaves_no_partially_staged_batch(self):
        args, _items, _data = self._batch_fixture()
        prepared = [
            {'path': 'out/analysis_report.md', 'relative_path': 'analysis_report.md',
             'media_type': 'text/markdown', 'data': b'# report 1\n'},
            {'path': 'out/extraction_manifest.csv', 'relative_path': 'extraction_manifest.csv',
             'media_type': 'text/csv', 'data': b'entry_id,path\n1,backend/app.jar\n'},
            {'path': 'out/backend/app.jar', 'relative_path': 'backend/app.jar',
             'media_type': 'application/java-archive', 'data': b'binary-jar-content'},
        ]
        original_read = self.evidence.read_bytes
        reads = []

        def fail_second_read(task_id, evidence_id):
            reads.append(evidence_id)
            if len(reads) == 2:
                raise OSError('simulated corruption before publication')
            return original_read(task_id, evidence_id)

        with patch.object(self.evidence, 'read_bytes', side_effect=fail_second_read):
            with self.assertRaises(OSError):
                stage_artifact_batch(self.store, self.evidence, self.ids, self.session, args,
                                     'failed-finalize', prepared)
        rows = [row for _, row, _ in self.store._repo.list_collection('artifact_staging')
                if row.get('batch_call_id') == 'failed-finalize']
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(row['status'] == 'intent' for row in rows))

    def test_interrupted_batch_resumes_from_pinned_bytes(self):
        args, _items, _data = self._batch_fixture()
        prepared = [
            {'path': 'out/analysis_report.md', 'relative_path': 'analysis_report.md',
             'media_type': 'text/markdown', 'data': b'# report 1\n'},
            {'path': 'out/extraction_manifest.csv', 'relative_path': 'extraction_manifest.csv',
             'media_type': 'text/csv', 'data': b'entry_id,path\n1,backend/app.jar\n'},
            {'path': 'out/backend/app.jar', 'relative_path': 'backend/app.jar',
             'media_type': 'application/java-archive', 'data': b'binary-jar-content'},
        ]
        original_put = self.evidence.put
        puts = []

        def fail_after_first(task_id, evidence_id, content, **kwargs):
            puts.append(evidence_id)
            if len(puts) == 1:
                raise OSError('simulated crash after the first blob')
            return original_put(task_id, evidence_id, content, **kwargs)

        with patch.object(self.evidence, 'put', side_effect=fail_after_first):
            with self.assertRaises(OSError):
                stage_artifact_batch(self.store, self.evidence, self.ids, self.session, args,
                                     'resume-call', prepared)
        result = stage_artifact_batch(self.store, self.evidence, self.ids, self.session, args,
                                      'resume-call', prepared)
        self.assertEqual(result['status'], 'succeeded')
        self.assertEqual(result['count'], 3)
        self.assertEqual([row['status'] for row in sorted(
            (row for _, row, _ in self.store._repo.list_collection('artifact_staging')
             if row.get('batch_call_id') == 'resume-call'), key=lambda row: row['batch_index'])],
            ['staged'] * 3)

    def _batch_fixture(self):
        data = {
            'analysis': b'# report\ncomplete\n',
            'manifest': b'entry_id,path\n1,backend/app.jar\n',
            'binary': b'binary-jar-content',
        }
        items = {'version': 1, 'items': [
            {'kind': 'file', 'path': 'out/analysis_report.md', 'relative_path': 'analysis_report.md'},
            {'kind': 'file', 'path': 'out/extraction_manifest.csv', 'relative_path': 'extraction_manifest.csv'},
            {'kind': 'file', 'path': 'out/backend/app.jar', 'relative_path': 'backend/app.jar'},
        ]}
        for source_path in items['items']:
            self.sftp.files[self.grant.session_directory('current') + '/' + source_path['path']] = \
                data[{'out/analysis_report.md': 'analysis', 'out/extraction_manifest.csv': 'manifest',
                      'out/backend/app.jar': 'binary'}[source_path['path']]]
        args = {'source': {'kind': 'lab_file', 'source_ref': 'current',
                           'path': 'out/artifact_batch_plan.json'},
                'evidence_refs': ['lab-1-receipt']}
        return args, items, data

    def test_batch_replay_rejects_changed_source_or_evidence(self):
        args, items, _data = self._batch_fixture()
        path = self.grant.session_directory('current') + '/out/artifact_batch_plan.json'
        self.sftp.files[path] = json.dumps(items, ensure_ascii=False).encode()
        prepared = [
            {'path': 'out/analysis_report.md', 'relative_path': 'analysis_report.md',
             'media_type': 'text/markdown', 'data': b'# report\ncomplete\n'},
            {'path': 'out/extraction_manifest.csv', 'relative_path': 'extraction_manifest.csv',
             'media_type': 'text/csv', 'data': b'entry_id,path\n1,backend/app.jar\n'},
            {'path': 'out/backend/app.jar', 'relative_path': 'backend/app.jar',
             'media_type': 'application/java-archive', 'data': b'binary-jar-content'},
        ]
        stage_artifact_batch(self.store, self.evidence, self.ids, self.session, args,
                             'replay-call', prepared)
        replay_items = [{**item, 'media_type': item.get('media_type')
                         or default_media_type(item['relative_path'])} for item in items['items']]
        self.assertIsNotNone(batch_replay(self.store, self.evidence, self.session, args,
                                           'replay-call', len(replay_items),
                                           plan_items=replay_items))
        changed_source = {**args, 'source': {**args['source'], 'source_ref': 'previous'}}
        self.assertIsNone(batch_replay(self.store, self.evidence, self.session, changed_source,
                                       'replay-call', len(replay_items), plan_items=replay_items))
        changed_evidence = {**args, 'evidence_refs': ['lab-2-receipt']}
        self.assertIsNone(batch_replay(self.store, self.evidence, self.session, changed_evidence,
                                       'replay-call', len(replay_items), plan_items=replay_items))
        for change in (
            {'path': 'out/changed.md'},
            {'relative_path': 'changed.md'},
            {'media_type': 'text/plain'},
            {'kind': 'http'},
        ):
            with self.subTest(change=change):
                changed_plan = [dict(replay_items[0]), dict(replay_items[1]),
                                {**replay_items[2], **change}]
                self.assertIsNone(batch_replay(self.store, self.evidence, self.session, args,
                                               'replay-call', len(replay_items), plan_items=changed_plan))
        self.assertIsNone(batch_replay(self.store, self.evidence, self.session, args,
                                       'replay-call', len(replay_items),
                                       plan_items=list(reversed(replay_items))))
        self.assertIsNotNone(batch_replay(self.store, self.evidence, self.session, args,
                                           'replay-call', len(replay_items),
                                           plan_items=replay_items))

    def test_batch_item_over_limit_fails_before_reading(self):
        path = self.grant.session_directory('current') + '/out/oversize.bin'
        sftp = FakeSFTP({path: b'claimed-large-object'},
                        file_sizes={path: MAX_ARTIFACT_SOURCE_BYTES + 1})
        transport = SSHLab(self.node)
        transport._sftp = lambda: sftp
        with self.assertRaisesRegex(ValueError, 'exceeds'):
            transport.receive_artifact_batch(
                [{'index': 0, 'relative_path': 'oversize.bin',
                  'media_type': 'application/octet-stream', 'path': path}],
                lambda receipt, data: self.fail('oversize item must not be delivered'),
                max_bytes=MAX_ARTIFACT_SOURCE_BYTES)
        self.assertEqual(sftp.file_opens, {path: 1})

    def test_host_tool_dispatch_and_invalid_envelope_feedback(self):
        tools = HostTools.__new__(HostTools)
        tools.store, tools.evidence, tools.ids, tools.lab = self.store, self.evidence, self.ids, self.lab
        tools._owner = lambda _: self.owner
        self.store._repo.save('agents', 'agent', {'active_session_id': 'current'}, 0)
        # Use real current-session/role/schema authorization with a fixed tool grant.
        tools._specs = lambda *args: (artifact_submit_spec(),)
        request = SimpleNamespace(task_id='task', role='expert', session_dir=str(self.root / 'current'),
                                  agent_id='agent', is_cancelled=lambda: False)
        with patch('plumb.service.tool_runtime.grant_for', return_value={'node': {'node_id': 'node'}}):
            result = tools.call(request, 'plumb_artifact_submit', self.args, 'host-call')
            self.assertEqual(result['status'], 'succeeded')
            defaulted = tools.call(request, 'plumb_artifact_submit',
                                   {key: value for key, value in self.args.items()
                                    if key != 'evidence_refs'}, 'implicit-host-code')
            self.assertEqual(defaulted['status'], 'succeeded')
            submitted, = staged_submissions(self.store, self.evidence, self.session,
                                             [defaulted['artifact_ref']])
            self.assertEqual(submitted['evidence_refs'], [])
            normalized = [event for event in self.store.list_events('task')
                           if event['kind'] == 'artifact_evidence_refs_normalized']
            self.assertEqual(len(normalized), 1)
            self.assertEqual(normalized[0]['tool'], 'plumb_artifact_submit')
            self.assertEqual(normalized[0]['default'], [])
            error = tools.call(request, 'plumb_artifact_submit', {**self.args, 'unexpected': True}, 'bad')
            self.assertEqual(error['code'], 'invalid_tool_arguments')
        with patch('plumb.service.tool_runtime.grant_for', return_value={'services': []}):
            error = tools.call(request, 'plumb_artifact_submit', self.args, 'no-node')
            self.assertEqual(error['code'], 'invalid_tool_arguments')


if __name__ == '__main__':
    unittest.main()
