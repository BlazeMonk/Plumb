"""Frozen Lead delegation, anchored to a host-observed instance in this Task."""

import json

from plumb.contracts.environment import environment_for
from plumb.contracts.host_tools import grant_for
from plumb.kernel.execution import execution_block_reason
from plumb.kernel.environment_work import new_work_purpose, proposal_purpose_problem
from plumb.kernel.research_contract import enabled
from plumb.persistence.environment_state import host_observations

BOUND = 'environment_responsibility_bound'


class PlanResponsibilityProblem(str):
    """A plan rejection carrying JSON pointers for planning correction.

    The string keeps ``responsibility_problem`` backward compatible while
    ``diagnostics`` lets the conductor persist the upstream gate problem instead
    of collapsing it to an unrelated secondary "bad index" message.
    """

    __slots__ = ('diagnostics',)

    def __new__(cls, reason, diagnostics=()):
        problem = super().__new__(cls, reason)
        problem.diagnostics = tuple(diagnostics)
        return problem


def bindings(store, task_id):
    rows = store.list_events(task_id, kinds=(BOUND,))
    revoked = {row['revokes'] for row in rows if row['revokes']}
    return [row for row in rows if row['binding_id'] not in revoked]


def node_identity(store, task_id):
    node = (grant_for(store, task_id) or {}).get('node')
    return {key: node[key] for key in ('node_id', 'host', 'port')} if node else None


def instance_basis(store, task_id, reference):
    return resolve_instance_reference(store, task_id, reference)[1]


def resolve_instance_reference(store, task_id, reference):
    """Resolve only an exact committed host observation or its unique Lab receipt."""
    calls = host_observations(store, task_id, successful=False)
    state = environment_for(store, task_id)
    return _resolve_reference(store, task_id, reference, calls, state)


def _resolve_reference(store, task_id, reference, calls, state):
    host_ref = reference
    if reference not in calls:
        matches = [ref for ref, call in calls.items() if call['name'] == 'plumb_lab_verify'
                   and call['result'].get('operation_id')
                   and call['result'].get('canonical_evidence_id') == reference]
        if len(matches) != 1:
            if not matches and (problem := _unavailable_reference(store, task_id, reference)):
                return '', None, problem
            code = 'instance_reference_ambiguous' if matches else 'instance_reference_unknown'
            message = ('Lab receipt identifies multiple host observations.' if matches else
                       'Reference is not a fixed probe host observation or its committed Lab receipt.')
            return '', None, {'code': code, 'message': message, 'actual': reference,
                              'matching_host_observation_ids': matches}
        host_ref = matches[0]
    observation = calls[host_ref]
    latest = _latest_observations(store, task_id, calls, state)
    if problem := _observation_problem(host_ref, observation, state, latest):
        return host_ref, None, {**problem, 'actual': reference, 'host_observation_id': host_ref}
    return host_ref, _instance_basis(node_identity(store, task_id), observation, state), None


def _unavailable_reference(store, task_id, reference):
    matches = [call for _, call, _ in store._repo.list_collection('host_tool_calls', task_id=task_id)
               if reference and reference in (
                   (call.get('result') or {}).get('host_observation_id'),
                   (call.get('result') or {}).get('canonical_evidence_id'))]
    if len(matches) != 1:
        return None
    call, code = matches[0], 'instance_reference_uncommitted'
    message = 'Reference has no committed original host observation from the fixed probe.'
    if call.get('reused_from'):
        code, message = 'instance_reference_reused', 'Select the original fixed probe, not a reused result.'
    elif (call.get('result') or {}).get('refusal_id'):
        code, message = 'instance_reference_refused', 'A refused call cannot establish an instance observation.'
    elif call.get('remote_call_started') is False or ('invoked_at' in call and call['invoked_at'] is None):
        code, message = 'instance_reference_uninvoked', 'The referenced probe was not invoked.'
    return {'code': code, 'message': message, 'actual': reference}


def _latest_observations(store, task_id, calls, state):
    latest = {}
    if not state:
        return latest
    for event in store.list_events(task_id, kinds=('host_tool',)):
        reference = event['evidence_id']
        call = calls.get(reference)
        if (call and call['name'] == 'plumb_lab_verify'
                and call['result'].get('material_generation') == state['material_generation']):
            latest[json.dumps(call['arguments']['spec'], sort_keys=True)] = reference
    return latest


def _instance_basis(node, observation, state):
    return {'node': node, 'selector': observation['arguments']['spec'],
            'observed_identity': observed_identity(observation),
            'material_generation': state['material_generation'],
            'environment_generation': state['generation']}


def _observation_problem(reference, observation, state, latest):
    if observation['name'] != 'plumb_lab_verify':
        return {'code': 'instance_reference_wrong_tool',
                'message': 'Instance evidence must come from the fixed plumb_lab_verify tool.'}
    result = observation['result']
    if result.get('cleanup_confirmed') is not True:
        return {'code': 'instance_cleanup_unconfirmed',
                'message': 'The fixed probe has not confirmed command cleanup.'}
    if not state or result.get('material_generation') != state['material_generation']:
        return {'code': 'instance_material_stale',
                'message': 'The fixed probe does not describe the current material generation.',
                'observed_material_generation': result.get('material_generation'),
                'current_material_generation': state['material_generation'] if state else None}
    if not result.get('readiness', {}).get('checks') or observed_identity(observation) is None:
        return {'code': 'instance_identity_missing',
                'message': 'The fixed probe did not establish a service process or container identity.'}
    current = latest.get(json.dumps(observation['arguments']['spec'], sort_keys=True))
    if current != reference:
        return {'code': 'instance_observation_superseded',
                'message': 'Select the latest committed fixed probe for this exact selector.',
                'latest_host_observation_id': current}
    return None


def instance_choices(store, task_id):
    calls = host_observations(store, task_id, successful=False)
    state = environment_for(store, task_id)
    latest = _latest_observations(store, task_id, calls, state)
    node = node_identity(store, task_id)
    choices = []
    for reference, call in calls.items():
        if call['name'] != 'plumb_lab_verify':
            continue
        if _observation_problem(reference, call, state, latest):
            continue
        choices.append({'host_observation_id': reference, 'instance_basis': _instance_basis(node, call, state),
                        'lab_receipt_ref': call['result'].get('canonical_evidence_id'),
                        'operation_id': call['result'].get('operation_id')})
    return choices


def responsibility_problem(store, task_id, plan, verdicts, observed_results):
    problems = responsibility_problems(store, task_id, plan, verdicts, observed_results)
    return problems[0] if problems else ''


def responsibility_problems(store, task_id, plan, verdicts, observed_results):
    if not plan.environment_responsibilities:
        return []
    if not enabled(store, task_id) or execution_block_reason(store, task_id):
        return [_problem('Environment delegation requires an active task using the research contract.',
                         '$.environment_responsibilities')]
    active = bindings(store, task_id)
    problems, seen = [], {}
    for row_index, row in enumerate(plan.environment_responsibilities):
        source = _source_contract(store, task_id, row, verdicts, observed_results,
                                  responsibility_index=row_index)
        if isinstance(source, str):
            problems.append(_proposal_indexes(source, row))
            continue
        if problem := _binding_problem(store, task_id, row, row_index, active, seen):
            problems.append(problem)
    return problems


def _binding_problem(store, task_id, row, row_index, active, seen):
    path = f'$.environment_responsibilities[{row_index}]'
    indexes = [] if row['source_work_order_id'] else [row['work_order_index']]
    _, basis, diagnosis = resolve_instance_reference(store, task_id, row['instance_evidence_ref'])
    if diagnosis:
        diagnosis['eligible_host_observation_ids'] = [
            choice['host_observation_id'] for choice in instance_choices(store, task_id)]
        return PlanResponsibilityProblem(diagnosis['message'], ({
            **diagnosis, 'path': path + '.instance_evidence_ref', 'proposal_indexes': indexes},))
    key = _instance_key(basis)
    if key in seen:
        prior_path, prior_indexes = seen[key]
        indexes = sorted(set(indexes + prior_indexes))
        reason = 'Only one environment responsibility can own this observed service instance.'
        return PlanResponsibilityProblem(reason, tuple({
            'path': location, 'code': 'environment_responsibility_duplicate_instance',
            'message': reason, 'proposal_indexes': indexes} for location in (prior_path, path)))
    seen[key] = path, indexes
    owners = [item for item in active if _instance_key(item['instance_basis']) == key]
    if owners and [owner['binding_id'] for owner in owners] != [row['revokes']]:
        return _problem('Replace the exact existing environment binding; do not create competing owners.',
                        path + '.revokes', proposal_indexes=indexes)
    if row['revokes'] and not any(item['binding_id'] == row['revokes'] for item in active):
        return _problem('Environment responsibility revokes must identify a current binding.',
                        path + '.revokes', proposal_indexes=indexes)
    if row['change_actions'] and not (grant_for(store, task_id) or {}).get('node', {}).get('allow_setup'):
        return _problem('The task laboratory grant does not authorize delegated environment changes.',
                        path + '.change_actions', proposal_indexes=indexes)
    return None


def _instance_key(basis):
    # Probe selectors describe checks. Ownership belongs to the observed service instance.
    return json.dumps({'node': basis['node'], 'identity': basis['observed_identity']}, sort_keys=True)


def _proposal_indexes(problem, row):
    indexes = [] if row['source_work_order_id'] else [row['work_order_index']]
    return PlanResponsibilityProblem(problem, tuple(
        {**diagnostic, 'proposal_indexes': indexes} for diagnostic in problem.diagnostics))


def _source_contract(store, task_id, row, verdicts, observed_results, responsibility_index):
    responsibility_path = f'$.environment_responsibilities[{responsibility_index}]'
    if row['source_work_order_id']:
        stored = store.load_work_order(row['source_work_order_id'])
        if not stored or stored.record.task_id != task_id or stored.record.exit_review_for:
            return _problem('Environment responsibility must use original work in this task.',
                            responsibility_path + '.source_work_order_id')
        if stored.record.work_order_id not in (observed_results or {}):
            return _problem('The source environment work was not included in this Lead snapshot.',
                            responsibility_path + '.source_work_order_id')
        source = stored.record
        if not source.research_stage.startswith('lab:environment'):
            return _problem('Environment responsibility requires explicitly designated environment work.',
                            responsibility_path + '.source_work_order_id')
        return source
    index = row['work_order_index']
    if index < 0 or index >= len(verdicts):
        return _problem(f'Environment responsibility work_order_index {index} is outside this plan.',
                        responsibility_path + '.work_order_index')
    verdict = verdicts[index]
    if verdict.disposition != 'accepted':
        location = f'next_work_orders[{index}]' + (('.' + verdict.field) if verdict.field else '')
        upstream_path = f'$.next_work_orders[{index}]' + (('.' + verdict.field) if verdict.field else '')
        reason = f'Environment responsibility references rejected {location}: {verdict.reason}'
        diagnostic = {
            'path': responsibility_path + '.work_order_index',
            'code': 'environment_responsibility_reference_rejected_proposal',
            'message': 'The bound environment proposal was rejected before this responsibility could bind.',
            'upstream_path': upstream_path,
            'upstream_code': 'proposal_rejected',
            'upstream_message': verdict.reason,
        }
        return PlanResponsibilityProblem(reason, (diagnostic,))
    source = verdict.proposal
    if source.work_order_id or new_work_purpose(source.profile_id, source.purpose) != 'environment':
        return _problem('The delegated source must be new environment work or an explicit existing source.',
                        responsibility_path + '.work_order_index')
    if problem := proposal_purpose_problem(source):
        return _problem(problem, responsibility_path + '.work_order_index')
    return source


def _problem(reason, path, *, proposal_indexes=()):
    return PlanResponsibilityProblem(reason, ({
        'path': path,
        'code': 'environment_responsibility_invalid',
        'message': reason,
        'proposal_indexes': list(proposal_indexes),
    },))


def apply_responsibilities(store, ids, task_id, lead_session_id, plan, verdicts, materialized=(), *,
                           materialized_by_index=None):
    if materialized_by_index is None:
        indexes = [index for index, verdict in enumerate(verdicts)
                   if verdict.disposition == 'accepted' and not verdict.proposal.work_order_id]
        materialized_by_index = dict(zip(indexes, materialized))
    task = store.load_task(task_id).record
    for row in plan.environment_responsibilities:
        identifier = ids.mint('environment-owner')
        source_id = row['source_work_order_id'] or materialized_by_index[row['work_order_index']]
        source = store.load_work_order(source_id).record
        reference, basis, _ = resolve_instance_reference(store, task_id, row['instance_evidence_ref'])
        store.append_event(ids.mint('evt'), {
            **row, 'kind': BOUND, 'binding_id': identifier, 'task_id': task_id,
            'lead_session_id': lead_session_id, 'source_work_order_id': source_id,
            'instance_evidence_ref': reference, 'submitted_instance_evidence_ref': row['instance_evidence_ref'],
            'expert_id': source.expert_id, 'instance_basis': basis,
            'authorization': {'scope': task.scope, 'mode': task.mode, 'read_roots': list(task.read_roots)},
            'simulation': True})


def binding_current(store, binding, *, allowed_work_ids=(), investigation=False):
    task_id = binding['task_id']
    if not any(row['binding_id'] == binding['binding_id'] for row in bindings(store, task_id)):
        return False
    task = store.load_task(task_id).record
    authorization = {'scope': task.scope, 'mode': task.mode, 'read_roots': list(task.read_roots)}
    if authorization != binding['authorization'] or node_identity(store, task_id) != binding['instance_basis']['node']:
        return False
    state = environment_for(store, task_id)
    observations = _instance_observations(store, binding, state['material_generation'])
    if state['material_generation'] == binding['instance_basis']['material_generation']:
        return bool(observations and observations[-1]['result'].get('cleanup_confirmed') is True
                    and observed_identity(observations[-1]) == binding['instance_basis']['observed_identity'])
    if not _owned_changes(store, binding, allowed_work_ids):
        return False
    # The owner can collect a new fixed probe after its own admitted change. That
    # investigation permission is not evidence that the changed instance is usable.
    if investigation:
        return True
    return bool(observations and observations[-1]['result'].get('cleanup_confirmed') is True
                and observed_identity(observations[-1]) is not None)


def _instance_observations(store, binding, generation):
    calls = host_observations(store, binding['task_id'], successful=False)
    references = [row['evidence_id'] for row in store.list_events(binding['task_id'], kinds=('host_tool',))
                  if row.get('kind') == 'host_tool' and row['tool'] == 'plumb_lab_verify']
    return [calls[ref] for ref in references if ref in calls
            and calls[ref]['arguments']['spec'] == binding['instance_basis']['selector']
            and calls[ref]['result'].get('material_generation') == generation]


def observed_identity(observation):
    service = next((row.get('details', {}) for row in observation['result'].get('readiness', {}).get('checks', ())
                    if row['kind'] == 'service'), {})
    if service.get('container_id'):
        return {key: service.get(key) for key in ('container_id', 'started_at')}
    if service.get('boot_id') and type(service.get('start_ticks')) is int and type(service.get('pid')) is int:
        return {key: service[key] for key in ('pid', 'boot_id', 'start_ticks')}
    return None


def _owned_changes(store, binding, allowed_work_ids):
    admitted = {(row['session_id'], row['call_id'])
                for row in store.list_events(binding['task_id'], kinds=('environment_change_admitted',))
                if row.get('kind') == 'environment_change_admitted'
                and binding['binding_id'] in row['binding_ids']}
    calls = [row for _, row, _ in store._repo.list_collection('host_tool_calls', task_id=binding['task_id'])
             if row.get('environment_generation', -1) > binding['instance_basis']['environment_generation']
             and row['name'] in ('plumb_lab_run', 'plumb_lab_prepare', 'plumb_lab_upload')
             and row.get('operation_effect', {}).get('classification') == 'shared_or_unknown']
    return bool(calls and allowed_work_ids and all(
        row['work_order_id'] in allowed_work_ids and (row['session_id'], row['call_id']) in admitted
        and row['status'] == 'finished'
        and row['result'].get('cleanup_confirmed') is True for row in calls))


def responsibility_brief(store, task_id):
    if not enabled(store, task_id):
        return ()
    return ('environment_responsibilities: ' + json.dumps(bindings(store, task_id), ensure_ascii=False),
        'environment_instance_choices: ' + json.dumps(instance_choices(store, task_id), ensure_ascii=False),
        'environment_delegation_policy: For an observed service instance, propose '
        'environment_responsibilities with one source_work_order_id (work_order_index=-1), or one new '
        'environment proposal work_order_index (source_work_order_id=""). instance_evidence_ref must '
        'be a host_observation_id from environment_instance_choices; future gaps use this exact reference as '
        'target_instance_ref. Do not guess an instance from a path or name. Freeze a complete, bounded '
        'follow-up goal and acceptance for the allowed condition_kinds, including investigation, '
        'per-gap repaired/no_change/unresolved evidence and the unchanged full original role outputs. '
        'The host supplies exact consumer/request/gap identities as inputs, never writes new goals. '
        'change_actions are optional exact tool/arguments_json/kind actions already within task scope; '
        'instance_evidence_ref, goal, and escalation must be non-empty (unknown actions follow escalation). '
        'A live source retains its frozen contract; '
        'new obligations become a separate successor. revokes is empty or the current binding ID. '
        'Unsupported instance topologies remain on the ordinary Lead routing path.')
