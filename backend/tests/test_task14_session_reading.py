"""Frozen navigation and same-reader reuse through actual local host receipts."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from plumb.contracts.budget import Budget
from plumb.contracts.executor import SessionRequest
from plumb.contracts.taskpack import Capability, TaskPack
from plumb.kernel import IdSequencer, KernelStore
from plumb.kernel.input_files import write_inputs
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.session_resources import resource_catalog
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.service.tool_runtime import HostTools


class SessionReadingTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.store = KernelStore(Repository(self.root / 'test.db'))
        self.evidence = EvidenceStore(self.root / 'evidence')
        self.ids = IdSequencer()
        self.store.create_task(Task('task', 'product', 'Read originals', 'local fixture',
                                   'simulation_only', status='running'))
        self.evidence.put('task', 'ev-text', b'Original text', kind='observation')
        self.evidence.put('task', 'ev-json', b'{"items": ["original"], "empty": []}', kind='observation')
        config = SimpleNamespace(workspace=self.root, research={}, compute={})
        self.host = HostTools(config, self.store, self.evidence, self.ids,
                              lab=object(), search=object(), captcha=object())
        self.request, self.work, self.descriptors = self._session('one')

    def _session(self, suffix):
        session_id, work_id, agent_id = 'sess-' + suffix, 'wo-' + suffix, 'agent-' + suffix
        directory = self.root / session_id
        directory.mkdir()
        (directory / 'AGENTS.md').write_text('Read assigned originals.', encoding='utf-8')
        work = WorkOrder(work_id, 'task', 'Read originals', ('Read',), 'reader', status='running',
                         inputs=('ev-text',), dependency_inputs=('ev-json',))
        self.store.create_work_order(work)
        self.store.create_session(Session(session_id, work_id, 'task', 'expert',
                                          status='running', agent_id=agent_id))
        self.store._repo.save('agents', agent_id, {'agent_id': agent_id, 'task_id': 'task',
                              'expert_id': 'reader', 'active_session_id': session_id}, 0)
        descriptors = write_inputs(work, self.evidence, directory)
        request = SessionRequest('task', str(directory), str(directory / 'taskpack.json'),
                                 'Read originals', agent_id=agent_id, allowed_read_roots=(str(directory),))
        return self.host._attach_local_reader(request), work, descriptors

    def _read(self, args, *, request=None, call_id=None):
        request = request or self.request
        return request.call_tool('plumb_session_read', args, call_id or self.ids.mint('call'))

    def test_one_complete_input_index_replaces_both_inline_navigation_lists(self):
        directory = Path(self.request.session_dir)
        resources = resource_catalog(directory, ())
        pack = TaskPack('task', self.work.work_order_id, self.work.goal, self.work.inputs,
                        Capability('reader', ()), Budget.unbounded(), self.work.acceptance,
                        input_descriptors=self.descriptors, session_resources=resources)
        body = json.loads(pack.write(directory).read_text())
        self.assertNotIn('input_descriptors', body)
        self.assertNotIn('inputs', body['session_resources'])
        index = body['session_resources']['input_index']
        self.assertEqual(index['entry_count'], 2)
        rows = self._read(index['read_action']['arguments'])['value']
        for descriptor, row in zip(self.descriptors, rows):
            self.assertEqual({key: row[key] for key in descriptor.as_dict()}, descriptor.as_dict())
            self.assertEqual((directory / row['path']).read_bytes(),
                             self.evidence.read_bytes('task', row['evidence_id']))
        self.assertEqual(body['inputs'], list(self.work.inputs))
        legacy = TaskPack('task', 'direct', 'Read', self.work.inputs, Capability('reader', ()),
                          Budget.unbounded(), ('Read',), input_descriptors=self.descriptors)
        self.assertEqual(legacy.as_dict()['input_descriptors'], [row.as_dict() for row in self.descriptors])

    def test_reuse_retains_receipts_explicit_reread_and_independent_readers(self):
        args = {'path': 'inputs/ev-text.txt'}
        first = self._read(args, call_id='first')
        repeated = self._read(args, call_id='repeat')
        self.assertEqual(first['text'], 'Original text')
        self.assertTrue(repeated['content_omitted'])
        self.assertNotIn('text', repeated)
        self.assertEqual(repeated['previous_host_observation_id'], first['host_observation_id'])
        self.assertEqual(repeated['reused_from_call_id'], 'first')
        self.assertEqual(repeated['source_evidence_id'], 'ev-text')
        restored = self._read(repeated['reread_action']['arguments'])
        self.assertEqual(restored['text'], first['text'])
        archived = json.loads(self.evidence.read_bytes('task', repeated['host_observation_id']))
        self.assertTrue(archived['result']['content_omitted'])
        self.assertNotEqual(repeated['host_observation_id'], first['host_observation_id'])
        second, _, _ = self._session('independent')
        self.assertEqual(self._read(args, request=second)['text'], first['text'])
        self.assertEqual(self._read(args, call_id='subagent:child:read')['text'], first['text'])
        self._read({'path': 'AGENTS.md'})
        fixed_doc = self._read({'path': 'AGENTS.md'})
        self.assertTrue(fixed_doc['content_omitted'])
        self.assertNotIn('source_evidence_id', fixed_doc)

    def test_changed_empty_failed_search_and_mutable_reads_remain_real_reads(self):
        directory = Path(self.request.session_dir)
        text_args = {'path': 'inputs/ev-text.txt'}
        self._read(text_args)
        (directory / text_args['path']).write_text('Changed original snapshot', encoding='utf-8')
        self.assertEqual(self._read(text_args)['text'], 'Changed original snapshot')
        (directory / 'scratch.txt').write_text('Mutable scratch', encoding='utf-8')
        cases = ({'path': 'inputs/ev-json.json', 'pointer': '/empty'},
                 {'path': 'inputs/ev-json.json', 'pointer': '/missing'},
                 {'path': 'inputs/ev-text.txt', 'query': 'original', 'limit': 1},
                 {'path': 'scratch.txt'}, {'path': '.'})
        for args in cases:
            with self.subTest(args=args):
                first, repeated = self._read(args), self._read(args)
                self.assertNotIn('content_omitted', first)
                self.assertNotIn('content_omitted', repeated)
        selected = {'path': 'inputs/ev-json.json', 'pointer': '/items'}
        self.assertEqual(self._read(selected)['value'], ['original'])
        self.assertTrue(self._read(selected)['content_omitted'])
