import json
import tempfile
import unittest
from pathlib import Path

from plumb.persistence.evidence_store import EvidenceStore
from plumb.kernel.ids import IdSequencer
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.store import KernelStore
from plumb.persistence.repository import Repository
from plumb.service.accepted_inputs import (
    _copy_source_evidence_refs, _evidence_references, copy_delivery,
)


class AcceptedInputsTest(unittest.TestCase):
    def test_citations_are_collected_from_nested_delivery_refs(self):
        source = {
            'artifacts': [{'evidence_refs': ['host-1', 'host-2']}],
            'output': {'goal_coverage': [{'evidence_ref': 'host-1'},
                                        {'nested': {'evidence_ref': ['host-3']}}]},
        }
        self.assertEqual(set(_evidence_references(source)), {'host-1', 'host-2', 'host-3'})

    def test_source_citations_are_copied_into_target_task_namespace(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = EvidenceStore(Path(directory) / 'evidence')
            evidence.put('task-source', 'host-1', b'upstream observation', kind='host_observation')
            evidence.put('task-source', 'missing-ref', b'not cited', kind='host_observation')

            source_refs = ['host-1', 'host-2']
            copied = _copy_source_evidence_refs(evidence, 'task-source', 'task-target', source_refs)

            self.assertEqual(copied, ('host-1',))
            self.assertTrue(evidence.exists('task-target', 'host-1'))
            self.assertEqual(evidence.read_bytes('task-target', 'host-1'), b'upstream observation')
            self.assertFalse(evidence.exists('task-source', 'host-2'))


if __name__ == '__main__':
    unittest.main()


class CopyDeliverySourceSnapshotTest(unittest.TestCase):
    def test_repair_context_gets_an_authoritative_host_source_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            evidence = EvidenceStore(root / 'evidence')
            store = KernelStore(Repository(root / 'store.db'))
            store.create_task(Task('task-source', 'product', 'audit', 'authorized', 'simulation',
                                    status='completed'))
            store.create_work_order(WorkOrder(
                'wo-source', 'task-source', 'audit', ('complete',), 'vuln_code_exec',
                status='completed', attempts=1))
            store.create_session(Session('sess-source', 'wo-source', 'task-source', 'expert'))
            evidence.put('task-source', 'source-artifact', b'generic authoritative bytes',
                         kind='accepted_artifact')
            store.append_delivery('del-1', {
                'delivery_id': 'del-1', 'work_order_id': 'wo-source',
                'session_id': 'sess-source', 'attempt': 1,
                'disposition': 'accepted', 'reason': 'accepted source', 'output': {},
                'artifacts': [{'relative_path': 'analysis_report.md',
                               'artifact_ref': 'source-artifact',
                               'evidence_refs': []}],
            })

            ids = IdSequencer()
            references, context = copy_delivery(
                store, evidence, ids, source_task_id='task-source',
                target_task_id='task-target', expert_id='vuln_code_exec')

            snapshot = context['repair_source_snapshot']
            self.assertEqual(snapshot['schema'], 'delivery-repair-source/v1')
            self.assertEqual(snapshot['source_task_id'], 'task-source')
            self.assertEqual(snapshot['source_work_order_id'], 'wo-source')
            self.assertEqual(snapshot['source_delivery_id'], 'del-1')
            self.assertEqual(snapshot['mode'], 'byte-identical')
            self.assertEqual(snapshot['artifacts'], [{
                'relative_path': 'analysis_report.md',
                'source_artifact_ref': 'input-1',
            }])
            copied_ref = snapshot['artifacts'][0]['source_artifact_ref']
            self.assertEqual(evidence.read_bytes('task-target', copied_ref),
                             b'generic authoritative bytes')
            self.assertIn(copied_ref, references)
            self.assertIn(snapshot['source_context_ref'], references)
            context_body = json.loads(evidence.read_bytes(
                'task-target', snapshot['source_context_ref']))
            self.assertEqual(context_body['repair_source_snapshot'], snapshot)
