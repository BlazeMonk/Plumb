"""Dynamic prober must continue testing request-forgery control resolution."""

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2] / 'backend/src/plumb/modules/knowledge/content'
EXPERT = ROOT / 'experts/dynamic_prober'
AGENTS = EXPERT / 'AGENTS.md'
OVERVIEW = EXPERT / 'overview.md'
PITFALLS = EXPERT / 'pitfalls/known_misjudgments.md'
METHOD = EXPERT / 'methodology/csrf_control_verification.md'


class DynamicProberCsrfSemanticsTest(unittest.TestCase):
    def test_csrf_control_is_a_continued_verification_step_not_terminal_blocker(self):
        agents = AGENTS.read_text(encoding='utf-8')
        method = METHOD.read_text(encoding='utf-8')
        self.assertIn('id: "g4"', agents)
        self.assertIn('terminal blocker', method)
        self.assertIn('`control_resolution`', method)
        self.assertIn('继续在授权 lab 中实测', method)

    def test_resolution_channels_are_generic(self):
        method = METHOD.read_text(encoding='utf-8')
        for channel in (
            'token_acquisition_reuse',
            'token_leak',
            'request_shape_variance',
            'route_method_family',
            'identity_session_bridge',
            'origin_referer_resolution',
            'state_prerequisite',
            'exemption_boundary_gap',
            'engine_protocol_side_effect',
        ):
            self.assertIn(channel, method)
        self.assertIn('一次只验证一个 channel 的一个 representative shape', method)
        self.assertIn('| `resolution_channel` |', method)

    def test_csrf_mitigation_remains_inconclusive_without_controls_and_marker(self):
        method = METHOD.read_text(encoding='utf-8')
        self.assertIn('baseline', method)
        self.assertIn('candidate', method)
        self.assertIn('negative', method)
        self.assertIn('机器可见、可归因、可复现 marker', method)
        self.assertIn('普通 200、错误文案或模型自述都不是 marker', method)
        self.assertIn('写 `inconclusive`', method)
        self.assertIn('不得把“控制存在”重写为 `not_exists`', method)
        self.assertIn('也不得因控制生效就改写原定义', method)
        self.assertIn('不自动证明最终漏洞或完整链路', method)

    def test_runlog_and_verdict_record_resolution_evidence_and_next_owner(self):
        method = METHOD.read_text(encoding='utf-8')
        for field in (
            'control_kind',
            'resolution_channel',
            'candidate_shape',
            'negative_shape',
            'verified_resolution',
            'evidence_refs',
            'next_owner',
        ):
            self.assertIn(field, method)
        self.assertIn('condition_kind=control_resolution_unverified', method)
        self.assertIn('next_owner=dynamic_prober', method)
        self.assertIn('next_owner=auth_auditor', method)
        self.assertIn('next_owner=api_extractor', method)
        self.assertIn('next_owner=arch_analyst', method)
        self.assertIn('next_owner=deployment_engineer', method)
        self.assertIn('notes', method)

    def test_bookshelf_and_pitfall_expose_the_rule(self):
        overview = OVERVIEW.read_text(encoding='utf-8')
        pitfalls = PITFALLS.read_text(encoding='utf-8')
        self.assertIn('dynamic_verification_result.json', overview)
        self.assertIn('no dynamically reproduced audited vulnerability', overview)
        self.assertIn('状态码差异就把候选写成 exists', pitfalls)
        self.assertIn('非状态码 marker', pitfalls)
        self.assertIn('把 inconclusive 写成 exists', pitfalls)

    def test_rule_is_not_product_or_language_specific(self):
        combined = '\n'.join(path.read_text(encoding='utf-8')
                             for path in (AGENTS, OVERVIEW, PITFALLS, METHOD))
        for hard_coded in (
            'Akana', 'Java/', 'JAX-RS', 'X-Csrf-Token:',
            'X-Requested-With:', '/csrf/error.html', 'scriptTestServ',
        ):
            self.assertNotIn(hard_coded, combined)


if __name__ == '__main__':
    unittest.main()
