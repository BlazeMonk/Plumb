"""Product-agnostic code-restorer minimal location handoff tests."""

from pathlib import Path
import unittest

from plumb.kernel.port_gate import declarative_output_contract
from plumb.kernel.expert_policy import expert_policy


ROOT = Path(__file__).resolve().parents[1]
EXPERT = ROOT / 'src/plumb/modules/knowledge/content/experts/code_restorer'


def read(*parts):
    return EXPERT.joinpath(*parts).read_text(encoding='utf-8')


class CodeRestorerCoverageContractTest(unittest.TestCase):
    def test_contract_v3_defines_tree_and_single_location_handoff(self):
        contract = read('methodology/restoration_coverage_contract.md')
        self.assertIn('restoration-coverage/v3', contract)
        self.assertIn('tree-first handoff', contract)
        self.assertIn('"source_root_abs"', contract)
        self.assertIn('provenance-oriented fields such as input hash', contract.lower())
        self.assertIn('Optional process records', contract)
        self.assertIn('not default required deliverables', contract)
        self.assertIn('does not add a second mandatory handoff artifact', contract)

    def test_required_path_is_only_location_json(self):
        contract_out = declarative_output_contract('code_restorer')
        self.assertIn('restored_code/*/location.json',
                      contract_out['required_paths'] + contract_out['conditional_paths'])

    def test_staged_location_json_ignores_informational_tree_paths(self):
        from types import SimpleNamespace
        from plumb.kernel.delivery_correction import artifact_diagnostics

        work = SimpleNamespace(artifact_contract={
            'required_paths': ('restored_code/*/location.json',)})
        output = {'exit_gate_coverage': [{
            'gate_id': 'gate-code-restorer',
            'item_id': 'g8',
            'artifact_paths': ['restored_code/sample/location.json',
                               'restored_code/sample/src/bin/start.sh'],
        }]}
        artifacts = [{'relative_path': 'restored_code/sample/location.json'}]
        # Representative restored-tree paths are host-verifiable handoff evidence behind
        # source_root_abs. They must not require separate controller staging receipts.
        self.assertEqual((), artifact_diagnostics(
            None, None, output, artifacts, None, work=work))

    def test_restored_tree_paths_do_not_require_staging_for_g2(self):
        from types import SimpleNamespace

        from plumb.kernel.exit_gate import _item_problem

        row = {
            'verdict': 'met', 'reason': 'The source root contains the representative files.',
            'evidence_refs': ['evidence-1'],
            'artifact_paths': ['restored_code/sample/src/module/index.js'],
        }
        evidence = SimpleNamespace(exists=lambda task_id, ref: True)
        reason = _item_problem(
            row, {'restored_code/sample/location.json'}, evidence, 'task-1', {'id': 'g2'},
            restoration_location_handoff=True)

        self.assertEqual('', reason)

    def test_frontmatter_removes_identity_and_evidence_chain_gates(self):
        policy = expert_policy({'path': str(EXPERT)})
        gate = policy['exit_gate']
        items = {row['id']: row['assert'] for row in gate['items']}
        self.assertNotIn('g1', items)
        self.assertNotIn('g4', items)
        self.assertIn('coverage_contract=restoration-coverage/v3', items['g8'])
        self.assertIn('真实 source_root_abs', items['g8'])
        self.assertIn('仅是可选背景', items['g8'])
        investigation = read('methodology/investigation_protocol.md')
        self.assertIn('coverage_contract', investigation)
        self.assertIn('"source_root_abs"', investigation)

    def test_default_kb_does_not_force_report_or_hash_acceptance(self):
        profile = read('AGENTS.md')
        investigation = read('methodology/investigation_protocol.md')
        contract = read('methodology/restoration_coverage_contract.md')
        for text in (profile, investigation, contract):
            self.assertIn('analysis_report.md', text)
            self.assertNotIn('analysis_report.md 必须', text)
        self.assertIn('可选', profile)
        self.assertIn('可选', investigation)
        self.assertIn('not default required deliverables', contract)
        self.assertIn('final Delivery 的 `artifact_refs` 只引用该文件的本轮 staging ID', investigation)
        self.assertIn('唯一准出必填', investigation)
        self.assertIn('"source_root_abs"', investigation)

    def test_pipeline_and_pitfalls_do_not_create_a_full_success_ledger(self):
        pipeline = read('methodology/general_restoration_pipeline.md')
        pitfalls = read('pitfalls/known_misjudgments.md')
        jvm = read('methodology/jvm_artifact_recovery.md')
        managed = read('methodology/managed_assembly_recovery.md')
        for text in (pipeline, jvm, managed):
            self.assertIn('restoration-coverage/v3', text)
        self.assertIn('不为普通成功单元生成一行', pipeline)
        self.assertIn('不为 ordinary success unit 制造行', pitfalls)
        self.assertNotIn('coverage 必须采用 restoration-coverage/v2', pipeline)

    def test_optional_evidence_does_not_replace_source_tree(self):
        contract = read('methodology/restoration_coverage_contract.md')
        jvm = read('methodology/jvm_artifact_recovery.md')
        self.assertIn('must not be converted into a second full coverage ledger', contract)
        self.assertIn('not default mandatory requirements', contract)
        self.assertIn('不是完整 class 台账或替代 `src/`', jvm)

    def test_location_manifest_has_small_machine_readable_closure(self):
        from plumb.kernel.artifact_validation import artifact_content_problem
        import json

        contract = {'required_paths': ('restored_code/*/location.json',)}
        valid = json.dumps({
            'coverage_contract': 'restoration-coverage/v3',
            'artifact_id': 'sample',
            'source_root_abs': '/experiment-host/.../restored_code/sample/src',
            'carrier_closure': {
                'primary_code_carrier_count': 10,
                'restored_primary_carrier_count': 9,
                'unresolved_primary_carrier_count': 1,
                'unknown_code_carrier_count': 0,
            },
        })
        self.assertEqual(artifact_content_problem(
            'restored_code/sample/location.json', valid, contract), '')
        document = json.loads(valid)
        del document['carrier_closure']
        self.assertIn('carrier_closure', artifact_content_problem(
            'restored_code/sample/location.json', json.dumps(document), contract))
        document['carrier_closure'] = {
            'primary_code_carrier_count': 10,
            'restored_primary_carrier_count': 2,
            'unresolved_primary_carrier_count': 1,
            'unknown_code_carrier_count': 0,
        }
        self.assertIn('must reconcile', artifact_content_problem(
            'restored_code/sample/location.json', json.dumps(document), contract))

    def test_universal_runtime_carrier_closure_rule_is_required(self):
        closure = read('methodology/runtime_code_carrier_closure.md')
        self.assertIn('A complete outer archive is not a complete source restoration', closure)
        self.assertIn('Interface registries', closure)
        self.assertIn('primary runtime carrier', closure)
        self.assertIn('unresolved primary-carrier count', closure)
        self.assertIn('unresolved dependency-carrier count', closure)
        self.assertIn('must still participate in closure', closure)
        self.assertIn('JavaScript/TypeScript bundles', closure)
        self.assertIn('Native ELF/PE/Mach-O', closure)
        self.assertNotIn('scriptTestServ', closure, )
        self.assertNotIn('192.0.2.10', closure)

    def test_source_unit_closure_requires_mapping_not_raw_binary_count(self):
        closure = read('methodology/runtime_code_carrier_closure.md')
        contract = read('methodology/restoration_coverage_contract.md')

        self.assertIn('Source-unit equivalence', closure)
        self.assertIn('not on raw binary-unit count equality', closure)
        self.assertIn('source-unit mapping', closure)
        self.assertIn('raw class-file/source-file count mismatch is not, by itself', closure)
        self.assertIn('Closure is judged on **source-unit coverage**', contract)
        self.assertIn('a smaller source-file count is not sufficient evidence by itself', contract)

    def test_code_restorer_knowledge_is_product_neutral(self):
        forbidden_terms = (
            'akana', '192.0.2.10', '/ext/scripttestserv',
        )
        for path in sorted(EXPERT.rglob('*.md')):
            text = path.read_text(encoding='utf-8').lower()
            for term in forbidden_terms:
                self.assertNotIn(
                    term,
                    text,
                    msg=f'{path.relative_to(EXPERT)} contains product/runtime-specific term: {term}',
                )


if __name__ == '__main__':
    unittest.main()
