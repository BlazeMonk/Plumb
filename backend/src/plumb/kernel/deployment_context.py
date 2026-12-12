"""Keep deployment handoffs and the author's prior collected files directly readable."""

import json

from plumb.context.observations import observation_read_action, observation_records
from plumb.contracts.environment import environment_for
from plumb.contracts.lab_verify import observation_details, probe_capabilities
from plumb.contracts.session_resources import read_action


def _previous_unaccepted_delivery(store, work):
    """Find the nearest archived unaccepted submission across a replacement chain.

    A replacement resets the public attempt counter.  Provider failures can also leave their
    final attempt without collectable artifacts.  In that case the useful predecessor is the
    most recent older attempt that did collect files, reached through the frozen replacement
    ancestry, so a semantic rework can preserve its candidate/coverage identity.
    """
    current, seen = work, set()
    while current and current.task_id == work.task_id and current.work_order_id not in seen:
        seen.add(current.work_order_id)
        for previous in reversed(store.list_deliveries_for_work_order(current.work_order_id)):
            if (previous['disposition'] == 'accepted'
                    or (current.work_order_id == work.work_order_id
                        and previous.get('attempt', 0) >= work.attempts)
                    or not previous.get('artifacts')):
                continue
            return previous, current.work_order_id
        if not current.replacement_of:
            return None
        stored = store.load_work_order(current.replacement_of)
        current = stored.record if stored and stored.record.task_id == work.task_id else None
    return None


def previous_attempt_artifacts(store, work):
    """Expose the nearest prior files without granting them current staging identity."""
    from plumb.kernel.session_context import shares_history

    found = _previous_unaccepted_delivery(store, work)
    if not found:
        return []
    previous, source_work_order_id = found
    artifacts = previous.get('artifacts', [])
    if not shares_history(work, store):
        return artifacts
    return [_readable_artifact(artifact, 'previous-attempt-artifacts',
                source_delivery_id=previous['delivery_id'], source_attempt=previous.get('attempt', 0),
                source_work_order_id=source_work_order_id,
                disposition=previous['disposition'],
                content_role='previous_submission_not_evidence_or_current_staging')
            for artifact in artifacts]


def _readable_artifact(artifact, folder, **provenance):
    path = f'context/{folder}/{artifact["artifact_ref"]}'
    return {**artifact, **provenance, 'context_path': path, 'read_action': read_action(path)}


def prepare_deployment_context(work, store, evidence, root, records):
    previous = previous_attempt_artifacts(store, work)
    if previous:
        directory = root / 'previous-attempt-artifacts'
        directory.mkdir()
        for artifact in previous:
            (directory / artifact['artifact_ref']).write_bytes(
                evidence.read_bytes(work.task_id, artifact['artifact_ref']))
        _write_json(directory / '_index.json', previous)
    accepted = [_accepted_handoff(row) for row in records
                if row['expert_id'] in ('deployment_engineer', 'predeploy_planner')]
    if not accepted and work.expert_id not in ('deployment_engineer', 'predeploy_planner'):
        return _previous_guidance(previous)
    state = environment_for(store, work.task_id)
    _write_json(root / 'deployment-handoff.json', {
        'task_id': work.task_id, 'context_only': True, 'live_readiness': False,
        'accepted_submissions': accepted, 'previous_attempt_artifacts': previous,
        'probe_capabilities': probe_capabilities(),
        'environment_generation': state['generation'] if state else None,
        'host_observations': _observations(store, work.task_id, state, root)})
    return (_previous_guidance(previous)
            + '\nDeployment handoff index: context/deployment-handoff.json retains complete artifact '
              'references and original host receipt read_action values. Preserve still-applicable '
              'configuration, port classifications and no-op gate records with their provenance. '
              'Accepted files are historical claims, not current readiness or final initializer proof. '
              'Read relevant original completion results and current-instance observations before delivery.\n')


def _previous_guidance(previous):
    if not previous:
        return ''
    return ('\nYour previous collected submission is readable at '
            'context/previous-attempt-artifacts/_index.json. Follow its exact read_action values. '
            'These are prior unaccepted files, not original evidence or current staging IDs; '
            'revise and submit new files through the current artifact transport.\n')


def _accepted_handoff(record):
    return {key: record[key] for key in ('work_order_id', 'delivery_id', 'expert_id', 'attempt')} | {
        'content_role': 'accepted_derived_claims_at_delivery_time',
        'evidence_refs': list(record['evidence_refs']),
        'artifacts': [_readable_artifact(row, 'artifacts') for row in record['artifacts']]}


def _observations(store, task_id, state, root):
    current = state.get('verification') if state else None
    current_refs = (current['evidence_ids'] if current
                    and current['generation'] == state['generation'] else [])
    operations = {identifier: row for identifier, row, _ in
                  store._repo.list_collection('lab_operations', task_id=task_id)}
    rows = []
    for reference, call in observation_records(store, task_id):
        result = call['result']
        operation = operations.get(result.get('operation_id'), {})
        path = f'context/originals/{reference}.json'
        local = (root.parent / path).is_file()
        rows.append({'evidence_id': reference, 'tool': call['name'], 'call_id': call.get('call_id'),
            'operation_id': result.get('operation_id'), 'status': result['status'],
            'exit_code': result.get('exit_code'), 'cleanup_confirmed': result.get('cleanup_confirmed'),
            'operation_created_at': operation.get('created_at'),
            'environment_generation': call.get('environment_generation'),
            'historical_observation': True,
            'current_verification': bool(set(current_refs).intersection(result.get('evidence_ids', []))),
            'readiness': observation_details(result['readiness']) if result.get('readiness') else None,
            'local_snapshot_guaranteed': local,
            'read_action': read_action(path) if local else observation_read_action(reference)})
    return rows


def _write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
