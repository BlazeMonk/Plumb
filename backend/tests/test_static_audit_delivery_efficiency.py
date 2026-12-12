"""Host-owned delivery efficiency and cross-class integrity contracts."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from plumb.kernel.records import WorkOrder, replace
from plumb.kernel.session_prompt import compact_gate_checks, static_integrity_directive
from plumb.kernel.static_audit_validation import (
    _cross_class_integrity_problems, bind_cross_class_integrity_snapshot,
    bind_static_audit_contract,
)
from plumb.persistence.evidence_store import EvidenceStore
from plumb.service.tool_runtime import HostTools
from static_audit_test_support import checker_source


class _Ids:
    counter = 0

    def mint(self, prefix):
        self.counter += 1
        return f'{prefix}-{self.counter}'


class _Events:
    def __init__(self):
        self.rows = []

    def append_event(self, event_id, body):
        body = {'event_id': event_id, **body}
        self.rows.append(body)
        return event_id


class StaticAuditDeliveryEfficiencyTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.evidence = EvidenceStore(self.root / 'evidence')
        self.task_id = 'task-current'
        self.materials = self.root / 'materials' / 'index.json'
        self.materials.parent.mkdir()
        self._write_materials()
        self.work = self._work()

    def tearDown(self):
        self.temp.cleanup()

    def _write_materials(self):
        self.evidence.put('task-previous', 'accepted-artifact', b'accepted baseline', kind='artifact')
        document = {'version': 1, 'product_id': 'fixture-product', 'entries': [
            {'key': 'prior-static-audit', 'type': 'static_baseline', 'status': 'available',
             'evidence_refs': ['accepted-artifact'],
             'source': {'task_id': 'task-previous', 'work_order_id': 'wo-1',
                        'delivery_id': 'del-1', 'artifact_ref': 'accepted-artifact'}},
            {'key': 'ignored', 'type': 'architecture'},
        ]}
        self.evidence.put(self.task_id, 'accepted-materials-index',
                           __import__('json').dumps(document).encode(), kind='static_material_index_snapshot')
        self.materials.write_text(__import__('json').dumps(document), encoding='utf-8')

    def _work(self):
        work = WorkOrder(work_order_id='wo-current', task_id=self.task_id,
                         goal='static audit', acceptance=('close baseline',),
                         expert_id='vuln_authz_horizontal', operation='research',
                         targets=(str(self.materials),))
        work = bind_static_audit_contract(work, checker_source=checker_source(work.expert_id))
        contract = {**work.artifact_contract['static_audit'],
                    'materials_index_ref': 'accepted-materials-index'}
        return replace(work, artifact_contract={**work.artifact_contract,
                                                'static_audit': contract})

    def test_catalog_mode_binds_materials_without_cross_class_integrity(self):
        events = _Events()
        bound = bind_cross_class_integrity_snapshot(
            events, self.evidence, _Ids(), self.work)
        static = bound.artifact_contract['static_audit']
        self.assertTrue(static['materials_index_ref'])
        self.assertNotIn('cross_class_integrity', static)
        self.assertEqual(events.rows, [])

    def test_legacy_contract_preserves_the_cross_class_integrity_snapshot(self):
        events = _Events()
        static = {**self.work.artifact_contract['static_audit']}
        static.pop('review_mode', None)
        work = replace(self.work, artifact_contract={**self.work.artifact_contract,
                                                     'static_audit': static})
        bound = bind_cross_class_integrity_snapshot(events, self.evidence, _Ids(), work)
        integrity = bound.artifact_contract['static_audit']['cross_class_integrity']
        self.assertEqual(integrity['artifact_count'], 1)
        self.assertTrue(integrity['evidence_id'])
        self.assertEqual(events.rows[0]['evidence_id'], integrity['evidence_id'])
        self.assertEqual(_cross_class_integrity_problems(
            bound.artifact_contract['static_audit'], self.evidence, self.task_id), [])
        self.assertIn(integrity['evidence_id'], static_integrity_directive(bound))

    def test_snapshot_rejects_a_mutated_prior_artifact(self):
        manifest = {
            'schema': 'static-audit-cross-class-integrity/v1', 'accepted_artifacts': [{
                'source_task_id': 'task-previous', 'artifact_ref': 'missing-artifact',
                'bytes': 1, 'sha256': '0' * 64}],
        }
        content = __import__('json').dumps(manifest).encode()
        self.evidence.put(self.task_id, 'snapshot-bad', content,
                          kind='cross_class_integrity_snapshot')
        import hashlib
        config = {'cross_class_integrity': {
            'evidence_id': 'snapshot-bad',
            'sha256': hashlib.sha256(content).hexdigest(), 'artifact_count': 1}}
        problems = _cross_class_integrity_problems(config, self.evidence, self.task_id)
        self.assertEqual([problems[0]['code'], problems[0]['repair_kind']],
                         ['cross_class_integrity.artifact', 'runtime'])

    def test_retry_prompt_compacts_many_repeated_static_gate_rows(self):
        static = [{'gate_id': 'static-audit', 'item_id': 'matrix.trace_ref',
                    'verdict': 'unmet', 'reason': f'row {index} references no trace',
                    'check_kind': 'schema'} for index in range(601)]
        ordinary = [{'gate_id': 'artifacts', 'item_id': 'artifact:report.md',
                     'verdict': 'met', 'reason': 'verified'}]
        compacted = compact_gate_checks([*ordinary, *static])
        self.assertEqual(len(compacted), 2)
        self.assertEqual(compacted[0]['gate_id'], 'artifacts')
        self.assertEqual(compacted[1]['count'], 601)
        self.assertEqual(len(compacted[1]['samples']), 2)
        self.assertLess(len(repr(compacted)), len(repr(static)))

    def test_static_audit_gets_a_registered_batch_stage_and_nonstatic_work_does_not(self):
        grant = {'node': {}, 'services': []}
        session = type('Session', (), {'role': 'expert'})()

        def spec_names(work):
            host = HostTools.__new__(HostTools)
            host.store = object()
            with patch('plumb.service.tool_runtime.assigned_evidence_review', return_value=False), \
                 patch('plumb.service.tool_runtime.tool_names_for', return_value=None), \
                 patch('plumb.service.tool_runtime.tool_specs', return_value=()), \
                 patch('plumb.service.tool_runtime.can_stage_artifacts', return_value=True):
                return [
                    row['name']
                    for row in HostTools._specs(host, grant, work, session)
                ]

        static_work = self.work
        nonstatic_work = WorkOrder(work_order_id='wo-2', task_id=self.task_id,
                                   goal='read', acceptance=(), expert_id='arch_analyst',
                                   operation='research', targets=())
        self.assertIn('plumb_artifact_submit_batch', spec_names(static_work))
        self.assertNotIn('plumb_artifact_submit_batch', spec_names(nonstatic_work))
        self.assertIn('plumb_artifact_submit', spec_names(nonstatic_work))




class StaticReworkEfficiencyKnowledgeTest(unittest.TestCase):
    def test_focus_experts_do_not_direct_remote_execution_of_kb_tools(self):
        root = Path(__file__).resolve().parents[1] / (
            'src/plumb/modules/knowledge/content/experts')
        for expert in ('vuln_authz_horizontal', 'vuln_crypto_misuse'):
            agents = (root / expert / 'AGENTS.md').read_text(encoding='utf-8')
            methodology = (root / expert / 'methodology/investigation_protocol.md').read_text(encoding='utf-8')
            combined = agents + methodology
            self.assertNotIn('normalize_static_delivery.py --root out', combined)
            self.assertIn('不是远端', combined)
            self.assertIn('plumb_lab_upload', agents)
            self.assertIn('previous-attempt artifacts', agents)
        contract = (Path(__file__).resolve().parents[1] / (
            'src/plumb/modules/knowledge/content/common/contract/'
            'vuln_static_audit_gate.md')).read_text(encoding='utf-8')
        self.assertIn('本地 context 边界', contract)
        self.assertIn('不是远端实验机 `/home/product` 里的可执行文件', contract)
        self.assertIn('plumb_session_read', contract)
        self.assertIn('canonical source root', contract)


if __name__ == '__main__':
    unittest.main()
