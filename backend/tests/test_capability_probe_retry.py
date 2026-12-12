import unittest

from plumb.contracts.executor import SessionRequest, SessionResult, UsageRecord
from plumb.executor.capability_probe import _probe_prompt, _retry_without_required_checks
from plumb.executor.lead_tools import probe_prompt, specifications
from plumb.executor.tool_contracts import PROBE_SEMANTICS_VERSION


class CapabilityProbeRetryTest(unittest.TestCase):
    def _request(self):
        return SessionRequest('capability-probe', '/session', '', 'probe',
            role='lead', tool_profile='lead', dynamic_tools=specifications())

    def _result(self, *, stop_reason=None):
        return SessionResult('capability-probe', {'probe': 'complete'} if stop_reason is None else None,
            UsageRecord(), stop_reason=stop_reason)

    def test_completed_turn_without_required_calls_is_retryable_once(self):
        self.assertTrue(_retry_without_required_checks(self._request(), self._result(), []))
        self.assertFalse(_retry_without_required_checks(
            self._request(), self._result(),
            [{'check': 'lead_impact', 'status': 'succeeded'}]))
        self.assertFalse(_retry_without_required_checks(
            self._request(), self._result(stop_reason='cancelled'), []))

    def test_non_lead_profiles_without_required_checks_do_not_retry(self):
        request = replace_with_expert_profile(self._request(), profile='native_read')
        self.assertFalse(_retry_without_required_checks(request, self._result(), []))

    def test_turn_without_required_checks_retries_across_profiles(self):
        request = replace_with_expert_profile(self._request(), dynamic_tools=(
            {'name': 'plumb_session_read', 'inputSchema': {'type': 'object'}},))
        self.assertTrue(_retry_without_required_checks(request, self._result(), []))

    def test_prompt_requires_every_tool_call_before_final_output(self):
        prompt = _probe_prompt('lead', 'app-server', specifications())
        self.assertIn('Before emitting any assistant text', prompt)
        self.assertIn('without every required tool call', prompt)
        self.assertIn('Finally return exactly {"probe":"complete"}', prompt)
        self.assertEqual(PROBE_SEMANTICS_VERSION, 5)

    def test_every_declared_lead_tool_has_required_arguments(self):
        for tool in specifications():
            with self.subTest(tool=tool['name']):
                self.assertTrue(tool['inputSchema'].get('required'))
                self.assertTrue(tool['inputSchema'].get('properties'))


def replace_with_expert_profile(request, dynamic_tools=(), *, profile='structured', **changes):
    from dataclasses import replace

    return replace(request, role='expert', tool_profile=profile, dynamic_tools=dynamic_tools, **changes)


if __name__ == '__main__':
    unittest.main()
