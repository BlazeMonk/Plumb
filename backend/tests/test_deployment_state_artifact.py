import json
import unittest

from plumb.kernel.artifact_validation import artifact_content_problem


class DeploymentStateArtifactTest(unittest.TestCase):
    def _state(self, **overrides):
        state = {
            'target': {
                'product': 'generic-product',
                'version': '1',
                'carrier': 'docker',
                'declared_entry_count': 1,
            },
            'access_validation': {
                'status': 'passed',
                'protocol': 'http',
                'entry_url': 'http://authorized-origin/path',
                'credential_required': True,
                'credentials': [
                    {'kind': 'username', 'value': 'authorized-user'},
                    {'kind': 'password', 'value': 'authorized-password'},
                ],
            },
            'runtime_status': 'ready',
            'startup_health': {
                'initialization_state': 'completed',
                'fatal_signals': [],
                'evidence_refs': ['host-observation-1'],
            },
            'entry_contract': [{
                'protocol': 'http',
                'address': 'http://127.0.0.1:1/path',
                'role': 'public-entry',
                'validation': {'status': 'passed'},
                'evidence_refs': ['host-observation-2'],
            }],
            'state_evidence': ['host-observation-1', 'host-observation-2'],
        }
        state.update(overrides)
        return state

    def _problem(self, state):
        return artifact_content_problem('env_state.json', json.dumps(state), {})

    def test_ready_state_requires_clean_initialization_and_all_declared_entries(self):
        self.assertEqual(self._problem(self._state()), '')

    def test_ready_state_cannot_hide_a_product_fatal_signal(self):
        state = self._state(startup_health={
            'initialization_state': 'failed',
            'fatal_signals': ['ContainerException: Exception Building Container'],
            'evidence_refs': ['host-observation-1'],
        })
        self.assertIn('ready requires initialization_state=completed', self._problem(state))

    def test_ready_state_rejects_a_declared_but_unavailable_entry(self):
        state = self._state()
        state['target']['declared_entry_count'] = 2
        state['entry_contract'].append({
            'protocol': 'http', 'address': 'http://127.0.0.1:2', 'role': 'service-entry',
            'validation': {'status': 'failed'}, 'evidence_refs': ['host-observation-3'],
        })
        self.assertIn('validation.status=passed for every declared entry', self._problem(state))

    def test_partial_state_can_record_a_runtime_gap_without_recording_ready(self):
        state = self._state(
            runtime_status='partial',
            access_validation={'status': 'passed'},
            startup_health={
                'initialization_state': 'failed',
                'fatal_signals': ['DBInstallError: Error building database'],
                'evidence_refs': ['host-observation-1'],
            },
        )
        self.assertEqual(self._problem(state), '')

    def test_entry_contract_must_cover_the_declared_entry_count(self):
        state = self._state()
        state['target']['declared_entry_count'] = 2
        self.assertIn('expected 2, got 1', self._problem(state))

    def test_ready_state_needs_initialization_and_state_evidence(self):
        state = self._state(startup_health={
            'initialization_state': 'completed',
            'fatal_signals': [],
            'evidence_refs': [],
        }, state_evidence=[])
        problem = self._problem(state)
        self.assertIn('startup_health evidence_refs', problem)
        state['startup_health']['evidence_refs'] = ['host-observation-1']
        self.assertIn('requires state_evidence', self._problem(state))


    def test_ready_state_needs_semantic_entry_and_reusable_credentials(self):
        state = self._state()
        state['entry_contract'][0].pop('protocol')
        state['entry_contract'][0].pop('address')
        problem = self._problem(state)
        self.assertIn('valid protocol, address and validation.status=passed', problem)
        state = self._state(access_validation={
            'status': 'passed', 'protocol': 'http', 'entry_url': 'http://authorized-origin/path',
            'credential_required': True, 'credentials': [],
        })
        self.assertIn('reusable credentials', self._problem(state))


    def test_missing_core_ready_state_is_rejected(self):
        state = {'access_validation': {'status': 'passed'}}
        self.assertIn('Deployment state requires', self._problem(state))


if __name__ == '__main__':
    unittest.main()
