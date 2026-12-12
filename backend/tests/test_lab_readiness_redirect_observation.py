"""The fixed HTTP probe records redirect targets without inferring deployment health."""
import json
from plumb.adapters.lab_readiness import _http_result


def test_302_mismatch_is_a_probe_assertion_failure_not_a_deployment_verdict():
    passed, details = _http_result({'url': 'http://127.0.0.1:8080/', 'status': 200},
                                    302, None, {'ok': True}, location='/login')
    assert passed is False
    assert details['location'] == '/login'
    assert details['redirect_protocol_state'] == 'redirect_observed'
    assert details['redirects_followed'] is False
    assert details['probe_assertion_result'] == 'failed'
    assert 'Redirect Location=/login was observed but not followed' in details['error']
    assert 'deployment' not in details['error'].lower()


def test_redirect_status_can_be_explicitly_expected_by_the_contract():
    passed, details = _http_result({'url': 'http://127.0.0.1:8080/', 'status': 302},
                                   302, None, {'ok': True}, location='/login')
    assert passed is True
    assert details['location'] == '/login'
    assert details['redirect_protocol_state'] == 'redirect_observed'
    assert details['probe_assertion_result'] == 'passed'


def test_redirect_without_location_has_precise_protocol_state():
    passed, details = _http_result({'url': 'http://127.0.0.1:8080/', 'status': 200},
                                   302, None, {'ok': True}, location=None)
    assert passed is False
    assert details['location'] == ''
    assert details['redirect_protocol_state'] == 'redirect_missing_location'
    assert details['probe_assertion_result'] == 'failed'



def test_expected_redirect_without_location_is_still_a_protocol_failure():
    passed, details = _http_result({'url': 'http://127.0.0.1:8080/', 'status': 302},
                                   302, None, {'ok': True}, location=None)
    assert passed is False
    assert details['redirect_protocol_state'] == 'redirect_missing_location'
    assert details['probe_assertion_result'] == 'failed'
    assert details['error'] == 'HTTP redirect protocol was invalid: redirect_missing_location.'


def test_fixed_probe_result_marks_assertion_failure_without_losing_observation():
    from plumb.service.readiness_result import probe_result

    checks = {'ready': False, 'stop_reason': 'not_ready', 'checks': [
        {'kind': 'service', 'passed': True, 'details': {'pid': 123, 'state': 'running'}},
        {'kind': 'tcp', 'passed': True, 'details': {'port': 8080}},
        {'kind': 'http', 'passed': False,
         'details': _http_result({'url': 'http://127.0.0.1:8080/', 'status': 200},
                                 302, None, {'ok': True}, location='/login')[1]},
    ]}
    result = probe_result({'status': 'succeeded', 'cleanup_confirmed': True,
                           'stdout': json.dumps(checks)},
                          {'ports': [8080]})
    assert result['ready'] is False
    assert result['probe_assertion_failed'] is True
    assert result['error'].startswith('http: HTTP status 302')
    assert 'Redirect Location=/login was observed' in result['error']


def test_real_runner_nonzero_exit_still_marks_the_assertion_failure():
    from plumb.service.readiness_result import probe_result

    rows = {'service': {'kind': 'service', 'passed': True, 'details': {'pid': 123, 'state': 'running'}},
            'tcp': {'kind': 'tcp', 'passed': True, 'details': {'port': 8080}}}
    rows['http'] = {'kind': 'http', 'passed': False,
                    'details': _http_result({'url': 'http://127.0.0.1:8080/', 'status': 200},
                                             302, None, {'ok': True}, location='/login')[1]}
    checks = {'ready': False, 'stop_reason': 'not_ready', 'checks': list(rows.values())}
    result = probe_result({'status': 'failed', 'cleanup_confirmed': True,
                           'stdout': json.dumps(checks), 'error': 'exit 1'},
                          {'ports': [8080]})
    assert result['ready'] is False
    assert result['probe_assertion_failed'] is True
    assert result['error'].startswith('exit 1')
    assert 'HTTP status 302' in result['error']
    assert 'Redirect Location=/login was observed' in result['error']



def test_incomplete_cleanup_and_redirect_observation_are_both_reported():
    from plumb.service.readiness_result import probe_result


    checks = {'ready': False, 'stop_reason': 'not_ready', 'checks': [
        {'kind': 'service', 'passed': True, 'details': {'pid': 123, 'state': 'running'}},
        {'kind': 'tcp', 'passed': True, 'details': {'port': 8080}},
        {'kind': 'http', 'passed': False,
         'details': _http_result({'url': 'http://127.0.0.1:8080/', 'status': 200},
                                 302, None, {'ok': True}, location='/login')[1]},
    ]}
    result = probe_result({'status': 'succeeded', 'cleanup_confirmed': False,
                           'stdout': json.dumps(checks)},
                          {'ports': [8080]})
    assert result['ready'] is False
    assert result['probe_assertion_failed'] is True
    assert result['error'].startswith('Readiness probe cleanup is not confirmed.')
    assert 'HTTP status 302' in result['error']



def test_environment_failure_is_classified_as_a_probe_contract_mismatch_not_a_service_death():
    from types import SimpleNamespace

    from plumb.service.environment import EnvironmentService

    state = {'generation': 7, 'compatibility': {'status': 'compatible'},
             'evidence_ids': ['old-evidence']}
    work = SimpleNamespace(work_order_id='wo-verify')
    checks = {'ready': False, 'probe_assertion_failed': True,
              'error': 'http: HTTP status 302; expected 200.'}
    next_state, text = EnvironmentService._verified_state(
        state, work, {'ports': [8080], 'http': {'status': 200}}, checks, {'evidence_ids': ['ev-1']})
    assert next_state['deployment_failure']['failure_class'] == 'probe_assertion_mismatch'
    assert next_state['deployment_failure']['probe_assertion_failed'] is True
    assert next_state['compatibility']['status'] == 'compatible'
    assert text.startswith('Fixed probe assertion')
    assert 'HTTP status 302' in text
