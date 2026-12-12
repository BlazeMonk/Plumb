"""Validate evidence-backed installation assumptions without claiming service readiness."""

from plumb.contracts.deployment_compatibility import ASPECTS, ASSESSMENTS, EXECUTION_MODES
from plumb.contracts.preparation_evidence import material_observation_current

_HOST_OBSERVATIONS = {'plumb_lab_inspect', 'plumb_lab_read', 'plumb_lab_material',
                      'plumb_lab_run', 'plumb_lab_prepare', 'plumb_prerequisite_execute',
                      'plumb_prerequisite_request'}


def execution_environment(details, *, policy=None):
    environment = details.get('execution_environment')
    if not isinstance(environment, dict) or set(environment) != {'mode', 'description', 'rationale'}:
        raise ValueError('A plan needs execution_environment with only mode, description and rationale.')
    if environment['mode'] not in EXECUTION_MODES:
        raise ValueError('Unknown execution environment mode.')
    if policy and policy.get('version') == 2 and environment['mode'] not in policy['allowed_modes']:
        raise ValueError('Execution mode is outside this task deployment policy: ' + ', '.join(policy['allowed_modes']))
    for field in ('description', 'rationale'):
        if not isinstance(environment[field], str) or not environment[field].strip():
            raise ValueError('Describe the selected execution environment and why it fits the product.')
    return dict(environment)


def require_planned_handoff(details, observations, *, node_id):
    if 'runtime' in details or 'readiness' in details:
        raise ValueError('The planner records planned handoffs; deployment_engineer registers deployment_spec later.')
    if not isinstance(details.get('steps'), list) or not details['steps'] or not all(
            _text(step) for step in details['steps']):
        raise ValueError('The isolated plan needs a nonempty steps array.')
    originals = {row['result']['evidence_ids'][-1] for row in observations}
    service = details.get('service_identity')
    if (not _fields(service, {'plan', 'source_ref'}) or not _text(service['plan'])
            or not _text(service['source_ref']) or service['source_ref'] not in originals):
        raise ValueError('Planned service_identity needs plan and a submitted original source_ref.')
    health = details.get('health_checks')
    if not isinstance(health, list) or not health:
        raise ValueError('The isolated plan needs planned health_checks.')
    for check in health:
        if (not _fields(check, {'kind', 'state', 'source_ref'}) or check['state'] != 'planned'
                or check['kind'] not in ('process', 'tcp', 'http')
                or not _text(check['source_ref']) or check['source_ref'] not in originals):
            raise ValueError('Health checks must remain planned and cite a submitted original source_ref.')
    teardown = details.get('teardown')
    if not _fields(teardown, {'scope', 'state'}) or teardown['state'] != 'planned' or not _text(teardown['scope']):
        raise ValueError('The isolated plan needs teardown={scope,state:planned}.')
    _require_blueprint(details, originals, node_id)
    if not any(row['result'].get('status') == 'succeeded' and
               (row['name'] in ('plumb_docs_read', 'plumb_lab_read') or row['name'] == 'plumb_lab_material'
                and row['result'].get('material', {}).get('member')) for row in observations):
        raise ValueError('An isolated plan needs captured installation document contents.')


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _fields(value, fields):
    return isinstance(value, dict) and set(value) == fields


def _require_blueprint(details, originals, node_id):
    blueprint = details.get('isolation_blueprint')
    if not isinstance(blueprint, dict) or not node_id or blueprint.get('selected_machine_ref') != node_id:
        raise ValueError('isolation_blueprint must select the single task-authorized node_id.')
    carrier = blueprint.get('carrier')
    modes = {'container': 'container', 'qemu_vm': 'emulation',
             'dedicated_vm': 'emulation', 'isolated_rootfs': 'container'}
    if carrier not in modes or details['execution_environment']['mode'] != modes[carrier]:
        raise ValueError('The isolation carrier must match execution_environment.mode.')
    compatibility = details.get('compatibility')
    if not isinstance(compatibility, dict):
        raise ValueError('The isolated plan needs compatibility with a status and checks.')
    if carrier not in ('container', 'qemu_vm') and compatibility.get('status') != 'unsupported':
        raise ValueError('This host has no lifecycle for that carrier; record unsupported instead of promising execution.')
    if not _text(blueprint.get('rationale')):
        raise ValueError('Explain the selected isolation carrier.')
    base = blueprint.get('primary_base_os')
    fields = {'name', 'version', 'arch', 'format', 'source_ref', 'evidence_ref'}
    if not _fields(base, fields) or any(value is not None and not _text(value) for value in base.values()):
        raise ValueError('primary_base_os needs name, version, arch, format, source_ref and evidence_ref; unknown is null.')
    if base['format'] not in (None, 'container', 'vm_image', 'iso', 'rootfs'):
        raise ValueError('Unknown primary base format.')
    if base['evidence_ref'] is not None and base['evidence_ref'] not in originals:
        raise ValueError('The primary base needs its submitted original evidence_ref.')
    _require_gaps(blueprint.get('capability_gaps'))


def require_ready_blueprint(plan):
    blueprint = plan['isolation_blueprint']
    if blueprint['carrier'] not in ('container', 'qemu_vm'):
        raise ValueError('The selected carrier has no supported host lifecycle.')
    if any(not value for value in blueprint['primary_base_os'].values()):
        raise ValueError('The primary base is unresolved; ask the planner for an evidenced image/guest before deployment.')


def _require_gaps(gaps):
    if not isinstance(gaps, list):
        raise ValueError('isolation_blueprint needs a capability_gaps array, empty when none are known.')
    for gap in gaps:
        if (not _fields(gap, {'tool', 'gap_owner', 'install_source', 'recheck'})
                or gap['tool'] not in ('docker', 'qemu', 'qemu-img', 'podman')
                or gap['gap_owner'] != 'env_doctor'
                or not _text(gap['install_source']) or not _text(gap['recheck'])):
            raise ValueError('Each carrier tool gap needs an env_doctor owner, installation source and recheck.')


def assessment(details, observations, state, *, expected=None):
    compatibility = details.get('compatibility')
    if not isinstance(compatibility, dict) or set(compatibility) != {'status', 'checks'}:
        raise ValueError('Compatibility needs status and an evidence-backed checks array.')
    checks = compatibility['checks']
    if not isinstance(checks, list) or len(checks) != len(ASPECTS):
        raise ValueError('Compatibility must cover every required aspect exactly once: ' + ','.join(ASPECTS))
    originals = {row['result']['evidence_ids'][-1]: row for row in observations}
    for check in checks:
        _check(check, originals, state)
    if {check['aspect'] for check in checks} != set(ASPECTS):
        raise ValueError('Compatibility checks have missing or repeated aspects.')
    status = next(status for status in reversed(ASSESSMENTS) if any(row['status'] == status for row in checks))
    if compatibility['status'] != status:
        raise ValueError('Compatibility status must reflect the unresolved or incompatible checks.')
    if expected is not None:
        requirements = lambda rows: {row['aspect']: row['requirement'] for row in rows}
        if requirements(checks) != requirements(expected['checks']):
            raise ValueError('Recheck the original plan requirements; ask predeploy_planner to revise them.')
    evidence_ids = list(dict.fromkeys(ref for check in checks for ref in check['evidence_ids']))
    return {'status': status, 'checks': checks, 'generation': state['generation'],
            'evidence_ids': evidence_ids}


def _check(check, originals, state):
    fields = {'aspect', 'requirement', 'observed', 'status', 'evidence_ids'}
    if not isinstance(check, dict) or set(check) != fields:
        raise ValueError('Each compatibility check needs aspect, requirement, observed, status and evidence_ids.')
    if check['aspect'] not in ASPECTS or check['status'] not in ASSESSMENTS:
        raise ValueError('Invalid compatibility aspect or status.')
    if any(not isinstance(check[field], str) or not check[field].strip()
           for field in ('requirement', 'observed')):
        raise ValueError('Explain the product requirement and actual environment observation for each aspect.')
    refs = check['evidence_ids']
    if not isinstance(refs, list) or not refs or not all(isinstance(ref, str) for ref in refs):
        raise ValueError('Every compatibility check needs actual host evidence_ids.')
    if any(ref not in originals for ref in refs):
        raise ValueError('Compatibility cites an observation outside the submitted host evidence_ids.')
    if not any(_current_host(originals[ref], ref, state, check['status']) for ref in refs):
        raise ValueError('Recheck every compatibility aspect with current host environment observations; '
                         'documents, stale checks and command claims alone are insufficient.')


def _current_host(row, ref, state, status):
    if row['name'] not in _HOST_OBSERVATIONS:
        return False
    if row['name'] == 'plumb_prerequisite_request' and (
            row['result'].get('status') != 'succeeded' or row['result'].get('fixed_action_completed') is not True):
        return False
    if row['name'] in ('plumb_prerequisite_execute', 'plumb_prerequisite_request'):
        from plumb.contracts.prerequisite import DIAGNOSTICS

        request = row['result'].get('prerequisite', {})
        if request.get('status') != 'satisfied' or request.get('action_kind') not in DIAGNOSTICS:
            return False
    if status == 'compatible' and row['result'].get('status') != 'succeeded':
        return False
    if material_observation_current(row, state):
        return True
    failure = state.get('deployment_failure') or {}
    return status != 'compatible' and ref in failure.get('evidence_ids', [])


def require_service_mode(plan, compatibility, *, readiness=None):
    mode = plan['execution_environment']['mode']
    if compatibility['status'] != 'compatible':
        return
    kind = (readiness if readiness is not None else plan['readiness'])['service']['kind']
    if mode == 'container' and kind != 'docker' or mode == 'native' and kind == 'docker':
        raise ValueError('The selected execution environment must match the planned service identity.')
    if plan.get('isolation_blueprint', {}).get('carrier') == 'qemu_vm' and kind not in ('systemd', 'process'):
        raise ValueError('QEMU verification needs a managed emulator process and host-loopback service ports.')


def require_changed_attempt(store, state, action, arguments):
    if not state.get('deployment_failure') or (state.get('compatibility') or {}).get('status') == 'compatible':
        return
    calls = [row for _, row, _ in store._repo.list_collection('host_tool_calls', task_id=state['task_id'])
             if row['status'] == 'finished' and not row.get('reused_from')]
    signature = ('plumb_lab_' + action, arguments)
    failures = [row for row in calls if (row['name'], row['arguments']) == signature
                and row['result'].get('status') in ('failed', 'cancelled')
                and row['result'].get('operation_id') and row.get('environment_generation') is not None]
    if not failures:
        return
    generation = max(row['environment_generation'] for row in failures)
    # A new call ID is not a repair. Permit another attempt after an observed successful
    # change. Only lab operation receipts count as failures, never this gate's own refusal.
    changed = any(row['result'].get('status') == 'succeeded'
                  and (row.get('environment_generation') or -1) > generation
                  and _preparation_progress(row, signature) for row in calls)
    if not changed:
        raise ValueError('This exact environment command already failed. Diagnose and complete a different '
                         'preparation step or record fresh compatibility before repeating it.')


def _preparation_progress(row, signature):
    if row['name'] in ('plumb_lab_run', 'plumb_lab_prepare'):
        return (row['name'], row['arguments']) != signature
    if row['name'] != 'plumb_environment_record':
        return False
    args = row['arguments']
    return (args['stage'] == 'compatible' or args['stage'] == 'documented'
            and args['details'].get('compatibility', {}).get('status') == 'compatible')
