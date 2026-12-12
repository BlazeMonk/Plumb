import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'src/plumb/modules/knowledge/content/experts/chain_analyst'
AGENTS = ROOT / 'AGENTS.md'
OVERVIEW = ROOT / 'overview.md'
PITFALLS = ROOT / 'pitfalls/known_misjudgments.md'
METHOD = ROOT / 'methodology/csrf_control_resolution.md'


class ChainAnalystCsrfSemanticsTest(unittest.TestCase):
    def test_chain_gate_is_lightweight_and_verified_vulnerability_denominator_only(self):
        agents = AGENTS.read_text(encoding='utf-8')
        self.assertEqual(agents.count('- {id: "g'), 2)
        self.assertIn('row_state=active', agents)
        self.assertIn('chain_readiness=ready', agents)
        self.assertIn('直接交付 chain_index.csv 空表和 attack_chain_report.md 的 no-chain 结论', agents)
        for phrase in ('13 族分母固定', '3 轮构造', 'families/<family_id>') :
            self.assertNotIn(phrase, agents)

    def test_csrf_control_is_a_resolvable_chain_step_not_a_terminal_blocker(self):
        agents = AGENTS.read_text(encoding='utf-8')
        method = METHOD.read_text(encoding='utf-8')
        self.assertIn('experts/chain_analyst/methodology/csrf_control_resolution',
                      agents)
        self.assertIn('把它写成 terminal blocker 是交付错误', method)
        self.assertIn('terminal blocker', method)
        self.assertIn('runtime_prerequisite_gaps', method)

    def test_csrf_resolution_uses_generic_channels_and_explicit_owners(self):
        method = METHOD.read_text(encoding='utf-8')
        for phrase in (
            'token 获取与复用', 'token 泄露', '请求形状差异',
            '路由与方法族绕过', '认证/身份桥', 'Origin/Referer 消解',
            '状态前置', '控制边界缺口', '引擎/协议副作用'
        ):
            self.assertIn(phrase, method)
        for owner in ('dynamic_prober', 'auth_auditor', 'api_extractor',
                      'arch_analyst'):
            self.assertIn(owner, method)

    def test_csrf_bypass_requires_runtime_evidence_and_remains_gap_without_it(self):
        method = METHOD.read_text(encoding='utf-8')
        agents = AGENTS.read_text(encoding='utf-8')
        self.assertIn('禁止在未验证时把拦截视为已绕过', method)
        self.assertIn('真实请求证据', agents)
        self.assertIn('candidate', method)
        self.assertIn('negative', method)
        self.assertIn('授权 lab', method)

    def test_pitfall_and_bookshelf_expose_the_rule(self):
        pitfalls = PITFALLS.read_text(encoding='utf-8')
        overview = OVERVIEW.read_text(encoding='utf-8')
        self.assertIn('把 CSRF/anti-CSRF/请求伪造拦截当终点', pitfalls)
        self.assertIn('| CSRF 变终点 |', pitfalls)
        self.assertIn('csrf_control_resolution.md', overview)
        self.assertIn('已落地 8 篇必读正文', overview)

    def test_primitive_consumer_binding_is_target_directed_and_generic(self):
        agents = AGENTS.read_text(encoding='utf-8')
        method = (ROOT / 'methodology/primitive_consumer_binding.md').read_text(encoding='utf-8')
        technique = (ROOT / 'techniques/applicability_matrix.md').read_text(encoding='utf-8')
        self.assertIn('primitive_consumer_binding.md', overview := OVERVIEW.read_text(encoding='utf-8'))
        self.assertIn('已验原语不是某个 URL', method)
        self.assertIn('runtime_verified', method)
        self.assertIn('statically_supported', method)
        self.assertIn('statically_supported', technique)
        self.assertIn('witness 不是消费者全集', (ROOT / 'methodology/investigation_protocol.md').read_text(encoding='utf-8'))
        self.assertIn('| witness 等于全境 |', (ROOT / 'pitfalls/known_misjudgments.md').read_text(encoding='utf-8'))

    def test_runtime_snapshot_mismatch_is_a_bounded_binding_gap(self):
        binding = (ROOT / 'methodology/primitive_consumer_binding.md').read_text(encoding='utf-8')
        agents = AGENTS.read_text(encoding='utf-8')
        pitfalls = PITFALLS.read_text(encoding='utf-8')
        for phrase in (
            'Runtime-snapshot mismatch',
            'expected_binding',
            'observed_binding',
            'runtime_snapshot_mismatch',
            'do not continue source or environment exploration',
            'mutate_target_runtime_to_match_historical_evidence',
            '历史快照当现境',
            '环境重建追旧证',
        ):
            self.assertIn(phrase, binding + agents + pitfalls)

    def test_tool_call_failures_do_not_become_reachability_conclusions(self):
        protocol = (ROOT / 'methodology/investigation_protocol.md').read_text(encoding='utf-8')
        self.assertIn('tool-call stabilization', protocol)
        self.assertIn('Do not guess artifact paths', protocol)
        self.assertIn('A failed read/search/evidence call is a tool result', protocol)
        self.assertIn('at most once', protocol)
        self.assertIn('Do not turn a single tool failure', protocol)
        self.assertIn('工具参数凭猜测', PITFALLS.read_text(encoding='utf-8'))

    def test_rule_is_not_product_or_language_specific(self):
        combined = '\n'.join(path.read_text(encoding='utf-8') for path in
                             (AGENTS, OVERVIEW, PITFALLS, METHOD))
        for hard_coded in ('Akana', 'JAX-RS', 'Java/', 'X-Csrf-Token:'):
            self.assertNotIn(hard_coded, combined)


if __name__ == '__main__':
    unittest.main()
