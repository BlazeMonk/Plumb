"""Session resource catalogs expose large historical indexes without inlining every row."""

import json
from pathlib import Path
import tempfile
import unittest


from plumb.kernel.session_resources import resource_catalog
from plumb.kernel.lab_context import prepare_lab_context
from plumb.kernel.records import WorkOrder
from plumb.kernel.store import KernelStore
from plumb.persistence.repository import Repository


class SessionResourceCatalogTest(unittest.TestCase):
    def test_historical_originals_are_index_only(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            originals = root / 'context' / 'originals'
            originals.mkdir(parents=True)
            rows = [
                {'evidence_id': f'host-observation-{index}',
                 'path': f'context/originals/host-observation-{index}.json',
                 'media_type': 'application/json',
                 'content_role': 'historical_host_receipt', 'bytes': 100 + index}
                for index in range(1804)
            ]
            (originals / '_index.json').write_text(
                json.dumps(rows), encoding='utf-8')

            catalog = resource_catalog(root, ())

        self.assertEqual(catalog['originals'], {
            'available': True,
            'entry_count': 1804,
            'resource_type': 'historical_evidence_index',
            'path': 'context/originals/_index.json',
            'read_action': {
                'tool': 'plumb_session_read',
                'arguments': {'path': 'context/originals/_index.json'},
            },
        })
        index = next(row for row in catalog['indices'] if row['path'] == 'context/originals/_index.json')
        self.assertEqual(index['resource_type'], 'index')
        self.assertEqual(index['read_action'], catalog['originals']['read_action'])

    def test_missing_original_index_has_explicit_empty_summary(self):
        with tempfile.TemporaryDirectory() as directory:
            catalog = resource_catalog(Path(directory), ())
        self.assertEqual(catalog['originals'], {'available': False, 'entry_count': 0})
        self.assertNotIn('context/originals/_index.json',
                         [row['path'] for row in catalog['indices']])


class LabContextSnapshotTest(unittest.TestCase):
    def test_lab_context_indexes_durable_receipts_without_copying_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = KernelStore(Repository(root / 'store.db'))
            reference = 'host-observation-1'
            store._repo.save('host_tool_calls', reference, {
                'task_id': 'task-47', 'name': 'plumb_lab_material', 'status': 'finished',
                'arguments': {'path': '/product/example.tar.gz'}, 'environment_generation': 1,
                'result': {'status': 'succeeded', 'evidence_ids': [reference]},
            }, 0)
            store.append_event('evt-1', {
                'kind': 'host_tool', 'task_id': 'task-47', 'tool': 'plumb_lab_material',
                'status': 'succeeded', 'evidence_id': reference,
            })
            context_root = root / 'context'
            originals = context_root / 'originals'
            originals.mkdir(parents=True)
            seed = [{'evidence_id': 'historical-reference', 'path': 'context/originals/historical-reference.json'}]
            (originals / '_index.json').write_text(json.dumps(seed), encoding='utf-8')
            work = WorkOrder('wo-1', 'task-47', 'lab:static', (), 'vuln_file_access',
                             status='running', operation='read', research_stage='lab:static')
            result = prepare_lab_context(work, store, object(), context_root)

            self.assertFalse((originals / f'{reference}.json').exists())
            index = json.loads((context_root / 'lab-observations.json').read_text(encoding='utf-8'))
            self.assertEqual(index[0]['evidence_id'], reference)
            self.assertEqual(index[0]['local_snapshot_guaranteed'], False)
            self.assertEqual(index[0]['read_action'], {
                'tool': 'plumb_observations', 'arguments': {'evidence_id': reference},
            })
            self.assertEqual(json.loads((originals / '_index.json').read_text(encoding='utf-8')), seed)
            self.assertNotIn('Local index entries', result)


if __name__ == '__main__':
    unittest.main()
