"""Focused checks for the compact deployment conclusion JSON."""

import json
import unittest

from plumb.kernel.artifact_validation import artifact_content_problem


VALID = {
    'server_address': 'http://127.0.0.1:8080/',
    'username': 'admin',
    'password': 'secret',
    'has_installation_flow': True,
    'installation_completed': True,
    'login_verified': True,
    'login_page_is_install_state': False,
    'pages_after_login_accessible': True,
}


class DeploymentResultValidationTest(unittest.TestCase):
    def _problem(self, value):
        return artifact_content_problem(
            'deployment_result.json', json.dumps(value), {})

    def test_valid_compact_result_passes(self):
        self.assertEqual(self._problem(VALID), '')

    def test_product_without_install_flow_can_pass_when_no_install_gate_remains(self):
        self.assertEqual(self._problem({**VALID, 'has_installation_flow': False}), '')

    def test_missing_required_field_is_rejected(self):
        result = dict(VALID)
        del result['password']
        self.assertIn('Deployment result requires password.', self._problem(result))

    def test_extra_evidence_or_process_field_is_rejected(self):
        result = {**VALID, 'deploy_log': []}
        self.assertIn('deploy_log', self._problem(result))

    def test_non_boolean_conclusion_is_rejected(self):
        self.assertIn(
            'login_verified must be a boolean',
            self._problem({**VALID, 'login_verified': 'true'}))

    def test_install_state_after_login_is_rejected(self):
        self.assertIn(
            'login_page_is_install_state must be false',
            self._problem({**VALID, 'login_page_is_install_state': True}))

    def test_partial_or_unauth_readiness_with_non_http_or_empty_creds_is_accepted(self):
        self.assertEqual(
            self._problem({
                **VALID,
                'server_address': 'tcp://127.0.0.1:9000',
                'username': '',
                'password': '',
                'installation_completed': False,
                'login_verified': False,
                'pages_after_login_accessible': False,
            }),
            '',
        )


if __name__ == '__main__':
    unittest.main()
