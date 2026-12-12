"""Regression tests for route-diagnostic completion semantics in expert KBs."""

from __future__ import annotations

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'src/plumb/modules/knowledge/content/experts'
DEPLOYMENT_AGENTS = ROOT / 'deployment_engineer/AGENTS.md'
DEPLOYMENT_METHOD = ROOT / 'deployment_engineer/methodology/runtime_prerequisite_recovery.md'
CONDUCTOR_PITFALLS = ROOT / 'conductor/pitfalls/deployment_unblocking.md'
CONDUCTOR_WORK_ORDERS = ROOT / 'conductor/methodology/work_order_dictionary.md'


class DeploymentDiagnosticDeliverySemanticsTest(unittest.TestCase):
    def test_route_not_live_is_a_runtime_result_not_incomplete_delivery(self):
        text = DEPLOYMENT_AGENTS.read_text(encoding='utf-8')
        self.assertIn('`Delivery.status` 只表示本单指定工作是否完成', text)
        self.assertIn('`route_status=not_live`、`recovery_status=not_restored`', text)
        self.assertIn('本单顶层 `status` 也写 `complete`', text)

    def test_runtime_prerequisite_methodology_separates_status_layers(self):
        text = DEPLOYMENT_METHOD.read_text(encoding='utf-8')
        self.assertIn('## 5. 交付状态分层', text)
        self.assertIn('`Delivery.status=complete`', text)
        self.assertIn('`Delivery.status=partial`', text)
        self.assertIn('`route_status=not_live` 的证据边界', text)
        self.assertIn('不得因路由仍不可用、恢复失败', text)

    def test_startup_port_roles_and_wrapper_completion_are_hard_requirements(self):
        method = (ROOT / 'deployment_engineer/methodology/deployment_configuration_recovery.md').read_text(encoding='utf-8')
        self.assertIn('## DEP-04A：启动期端口角色不可互换', method)
        self.assertIn('启动验证端口', method)
        self.assertIn('最终服务端口', method)
        self.assertIn('启动器未通过自身验收前', method)
        self.assertIn('wrapper 已完成成功验收', method)

    def test_conductor_does_not_encode_unrecovered_as_delivery_partial(self):
        pitfalls = CONDUCTOR_PITFALLS.read_text(encoding='utf-8')
        dictionary = CONDUCTOR_WORK_ORDERS.read_text(encoding='utf-8')
        self.assertIn('把诊断结果与交付完成度混写进 acceptance', pitfalls)
        self.assertIn('诊断工单可以 `complete` 且当前入口仍 `not_live`', pitfalls)
        self.assertIn('不得把“入口未恢复 / not_live”本身写成顶层 `partial` 或 `blocked`', dictionary)


if __name__ == '__main__':
    unittest.main()
