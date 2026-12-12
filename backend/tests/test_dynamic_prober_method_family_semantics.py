"""Dynamic probing must honor route method-family handoffs under dynamic-verifier/v2."""

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2] / 'backend/src/plumb/modules/knowledge/content'
AGENTS = ROOT / 'experts/dynamic_prober/AGENTS.md'
OVERVIEW = ROOT / 'experts/dynamic_prober/overview.md'
PROTOCOL = ROOT / 'experts/dynamic_prober/methodology/investigation_protocol.md'
TECHNIQUES = ROOT / 'experts/dynamic_prober/techniques/applicability_matrix.md'
CONTRACT = ROOT / 'common/contract/dynamic_vulnerability_verdict.md'


class DynamicMethodFamilySemanticsTest(unittest.TestCase):
    def test_dynamic_denominator_accepts_method_family_units(self):
        agents = AGENTS.read_text(encoding='utf-8')
        overview = OVERVIEW.read_text(encoding='utf-8')
        protocol = PROTOCOL.read_text(encoding='utf-8')
        self.assertIn('candidate or method-family id', agents)
        self.assertIn('method-family probe', overview)
        self.assertIn('`baseline`、`candidate`、`negative`', protocol)

    def test_route_probe_is_bound_to_representative_witness_not_interfaces(self):
        matrix = TECHNIQUES.read_text(encoding='utf-8')
        protocol = PROTOCOL.read_text(encoding='utf-8')
        self.assertIn('不扫描全接口', matrix)
        self.assertIn('不重新扫描全量接口', matrix)
        self.assertIn('scope_of_verdict=method_family', protocol)

    def test_common_contract_separates_method_family_exists_from_vulnerability(self):
        contract = CONTRACT.read_text(encoding='utf-8')
        self.assertIn('dynamic-verifier/v2', contract)
        self.assertIn('point_id', contract)
        self.assertIn('候选/方法族 ID', contract)
        self.assertIn('空数组不表示全产品无漏洞', contract)

    def test_route_bypass_exists_requires_actual_invocation_not_status_only(self):
        agents = AGENTS.read_text(encoding='utf-8')
        protocol = PROTOCOL.read_text(encoding='utf-8')
        matrix = TECHNIQUES.read_text(encoding='utf-8')
        contract = CONTRACT.read_text(encoding='utf-8')
        self.assertIn('非状态码类的可归因证据', agents)
        self.assertIn('非状态码证据', protocol)
        self.assertIn('禁止把 302、404、500 或通用转发页当作独立充分证据', protocol)
        self.assertIn('真实到达/调用 protected target 的非状态码证据', matrix)
        self.assertIn('把 inconclusive 或状态码差写成 exists 为事实错误', contract)


if __name__ == '__main__':
    unittest.main()
