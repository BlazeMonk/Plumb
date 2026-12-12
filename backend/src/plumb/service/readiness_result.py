"""Keep fixed probe findings separate from command success and host acceptance."""

import json

from plumb.contracts.lab_verify import observation_details, probe_capabilities


def probe_result(result, spec):
    try:
        checks = json.loads(result.get('stdout', ''))
    except (ValueError, TypeError):
        return rejected({}, result.get('error') or 'No valid readiness receipt.')
    if not isinstance(checks, dict) or not isinstance(checks.get('checks'), list):
        return rejected({}, 'Malformed readiness receipt.')
    checks = {**checks, 'probe_capabilities': probe_capabilities()}
    rows = checks['checks']
    kinds = ['service', *(['tcp'] * len(spec['ports'])), 'http']
    if (len(rows) != len(kinds) or not all(isinstance(row, dict) for row in rows)
            or [row.get('kind') for row in rows] != kinds):
        return rejected(checks, 'Malformed readiness checks; expected service, configured ports and HTTP.')
    required = rows if 'http' in spec else rows[:-1]
    ready = (checks.get('ready') is True and all(row.get('passed') is True for row in required)
             and checks.get('stop_reason', 'ready') == 'ready')
    if result['status'] != 'succeeded':
        assertion_failed = probe_assertion_failed(checks)
        reason = checks.get('error') or result.get('error')
        if assertion_failed:
            probe_reason = failure_reason(checks)
            reason = (f'{reason} {probe_reason}' if reason else probe_reason)
        if not reason:
            reason = failure_reason(checks) if not ready else f'Readiness probe command {result["status"]}.'
        return rejected(checks, reason, probe_assertion_failed=assertion_failed)
    if result.get('cleanup_confirmed') is not True:
        assertion_failed = probe_assertion_failed(checks)
        reason = 'Readiness probe cleanup is not confirmed.'
        if assertion_failed:
            reason += ' ' + failure_reason(checks)
        return rejected(checks, reason, probe_assertion_failed=assertion_failed)
    if not ready:
        return rejected(checks, failure_reason(checks), probe_assertion_failed=probe_assertion_failed(checks))
    return {**checks, 'ready': True}


def rejected(checks, reason, **details):
    return {**checks, 'ready': False, 'checks': checks.get('checks', []), 'error': reason, **details}


def probe_assertion_failed(checks):
    """Mark a probe mismatch without converting it into a product-health conclusion."""
    return any(row.get('kind') == 'http'
               and isinstance(row.get('details'), dict)
               and row['details'].get('probe_assertion_result') == 'failed'
               for row in checks.get('checks', []))


def failure_reason(checks):
    if checks.get('error'):
        return checks['error']
    for row in checks.get('checks', []):
        if row.get('passed') is not False:
            continue
        details = row.get('details', {})
        if details.get('error'):
            return f'{row["kind"]}: {details["error"]}'
        if row['kind'] == 'http':
            if details.get('contains_matched') is False:
                return 'HTTP response did not contain the required readiness content.'
            if 'status' in details:
                return f'HTTP status {details["status"]}; expected {details.get("expected_status", "configured status")}.'
        return f'{row["kind"]} readiness check failed.'
    return 'The fixed probe did not establish service readiness.'


def tool_result(result, checks, state):
    # Keep the original command status/output in its append-only lab receipt. The host
    # result answers whether this verification passed, including current acceptance gates.
    return {**result, 'status': 'succeeded' if checks['ready'] else 'failed',
            **({'error': checks['error']} if not checks['ready'] else {}),
            'readiness': checks, 'environment': state}


def verification_summary(state):
    verification = state.get('verification')
    if not verification or verification['generation'] != state['generation']:
        return {}
    return {'verification': {**observation_details(verification['checks']),
                             'evidence_ids': list(verification['evidence_ids'])}}
