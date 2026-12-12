"""Regression checks for static vulnerability-audit baseline and reverse-trace contracts."""

import tempfile
from pathlib import Path
import unittest

from plumb.contracts.plan import ProposedWorkOrder
from plumb.kernel import statuses
from plumb.kernel.records import (
    ACCEPTANCE_SCOPE_DELIVERY_REPAIR, Task, WorkOrder,
)
from plumb.kernel.static_audit_validation import STATIC_AUDIT_SCHEMA
from plumb.kernel.store import KernelStore
from plumb.kernel.work_replacement import (
    inherit_replacement, replacement_profile_entry, replacement_work,
)
from plumb.kernel.expert_policy import bind_exit_gate, expert_policy
from plumb.persistence.repository import Repository


class StaticAuditContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.expert = (
            root / 'src/plumb/modules/knowledge/content/experts/vuln_server_injection')

    def test_common_static_gate_group_contract_matches_kernel_field(self):
        contract = (
            Path(__file__).resolve().parents[1]
            / 'src/plumb/modules/knowledge/content/common/contract/vuln_static_audit_gate.md'
        ).read_text(encoding='utf-8')
        self.assertIn('member_coverage_ids', contract)
        self.assertNotIn('"members":[]', contract)
        self.assertIn('专家特有', contract)

    def test_server_injection_requires_baseline_coverage_and_non_interface_ledger(self):
        agents = (self.expert / 'AGENTS.md').read_text(encoding='utf-8')
        methodology = (
            self.expert / 'methodology' / 'investigation_protocol.md').read_text(
                encoding='utf-8')
        pitfalls = (
            self.expert / 'pitfalls' / 'known_misjudgments.md').read_text(
                encoding='utf-8')
        combined = agents + '\n' + methodology

        for required in (
            'analysis_report.md',
            'coverage_matrix.csv',
            'coverage_reconciliation.json',
            'context/product_material_index/static_baselines.json',
            'attack_surface',
            'interface_inventory',
            'sink→source reverse_trace',
            'unmapped_baseline_gap',
            'non_interface_surface_analysis_status',
            'vulnerability_count',
        ):
            self.assertIn(required, combined)

        for required in (
            'missing(B-M)',
            'synthetic(M-B)',
            'candidate|refuted|not_applicable|unresolved',
            '自定义 TCP/UDP 端口与二进制协议',
            'scheduler/job/queue',
        ):
            self.assertIn(required, methodology)

        for forbidden in (
            '全库 grep 生成分母',
            '数字循环、历史报告',
        ):
            self.assertIn(forbidden, methodology)

        for required in (
            '反向链缺失',
            'B/M 身份差集',
            '非接口面 ledger',
            'top_gaps',
        ):
            self.assertIn(required, pitfalls)

    def test_server_injection_cannot_claim_complete_without_reverse_trace(self):
        methodology = (
            self.expert / 'methodology' / 'investigation_protocol.md').read_text(
                encoding='utf-8')
        self.assertIn(
            '只给正向链或只给 sink 计数，g3/g5 不允许写 `complete/achieved`',
            methodology)
        self.assertIn(
            '反向链不得停在 handler、facade、service、DAO、注解或配置 setter',
            methodology)


if __name__ == '__main__':
    unittest.main()


class StaticAuditReplacementContractTest(unittest.TestCase):
    def test_replacement_keeps_the_current_mount_entry(self):
        work = WorkOrder('wo-new', 'task', 'authorization work', ('authorization criterion',),
                         'vuln_authz_horizontal', status='pending', operation='research',
                         profile_source_session_id='sess-old')
        entry = {'expert_id': 'vuln_authz_horizontal',
                 'path': '/current/knowledge/experts/vuln_authz_horizontal'}

        self.assertEqual(replacement_profile_entry(object(), work, entry)['path'], entry['path'])

    def test_delivery_repair_replacement_keeps_its_repair_scope(self):
        policy = expert_policy({
            'path': Path(__file__).resolve().parents[1]
                / 'src/plumb/modules/knowledge/content/experts/vuln_authz_horizontal',
        })
        work = WorkOrder(
            'wo-repair', 'task', 'repair old delivery', ('repair criterion',),
            'vuln_authz_horizontal', operation='research', parent_delivery='del-old',
            replacement_of='wo-old', acceptance_scope=ACCEPTANCE_SCOPE_DELIVERY_REPAIR)

        bound = bind_exit_gate(work, policy)

        self.assertNotIn('static_audit', bound.artifact_contract)
        self.assertEqual(bound.artifact_contract, {})

    def test_static_replacement_gets_the_current_machine_contract(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            materials_path = root / 'index.json'
            materials_path.write_text('{"entries": []}', encoding='utf-8')
            store = KernelStore(Repository(root / 'store.db'))
            store.create_task(Task('task', 'product', 'authorization work', 'authorized',
                                    'simulation_only', status='running'))
            legacy_artifact_contract = {
                'required_paths': ('coverage_matrix.csv', 'coverage_reconciliation.json')
            }
            store.create_work_order(WorkOrder(
                'wo-old', 'task', 'authorization work', ('authorization criterion',),
                'vuln_authz_horizontal', status=statuses.BLOCKED, operation='research',
                targets=(str(materials_path),), artifact_contract=legacy_artifact_contract))

            proposal = ProposedWorkOrder('', '', 0, operation='research', replacement_of='wo-old',
                                         replacement_reason='source root is available')
            inherited = inherit_replacement(store, 'task', proposal)
            replacement = replacement_work(store, WorkOrder(
                'wo-new', 'task', 'authorization work', inherited.acceptance,
                'vuln_authz_horizontal', status='pending', operation='research',
                targets=(str(materials_path),)), inherited)
            policy = expert_policy({
                'path': Path(__file__).resolve().parents[1]
                    / 'src/plumb/modules/knowledge/content/experts/vuln_authz_horizontal',
            })
            replacement = bind_exit_gate(replacement, policy, store=store)

            self.assertEqual(replacement.replacement_of, 'wo-old')
            self.assertEqual(replacement.artifact_contract['static_audit']['schema'],
                             STATIC_AUDIT_SCHEMA)
            self.assertIn('analysis_report.md',
                          replacement.artifact_contract['required_paths'])
            self.assertEqual(replacement.artifact_contract['csv_columns']['coverage_matrix.csv'][0],
                             'coverage_id')
