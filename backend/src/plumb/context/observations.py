"""Find task-owned host receipts without repeating SSH or sharing expert conclusions."""

import json
from pathlib import PurePosixPath

from plumb.contracts.environment import environment_for
from plumb.contracts.preparation_evidence import material_observation_current


OBSERVATION_TOOLS = frozenset({
    'plumb_lab_inspect', 'plumb_lab_read', 'plumb_lab_material', 'plumb_lab_observe', 'plumb_docs_read',
    'plumb_prerequisite_execute', 'plumb_prerequisite_request',
    'plumb_lab_run', 'plumb_lab_verify',
})


def observation_records(store, task_id):
    for _, row, _ in store._repo.list_collection('host_tool_calls', task_id=task_id):
        if (row['task_id'] != task_id or row['status'] != 'finished'
                or row['name'] not in OBSERVATION_TOOLS or row.get('reused_from')):
            continue
        result = row['result']
        reference = result.get('host_observation_id')
        if reference is None:
            reference = next(reversed(result.get('evidence_ids', [])), None)
        if reference:
            yield reference, row


def observation_summary(reference, row, state):
    generation = row.get('environment_generation')
    current = bool(state and material_observation_current(row, state))
    return {'evidence_id': reference, 'tool': row['name'], 'arguments': row['arguments'],
            'status': row['result']['status'], 'environment_generation': generation,
            'current_material': current, 'historical_observation': True,
            'local_snapshot_guaranteed': False, 'read_action': observation_read_action(reference)}


def observation_read_action(reference):
    return {'tool': 'plumb_observations', 'arguments': {'evidence_id': reference}}


def query_observations(store, evidence, task_id, *, query='', evidence_id='', offset=0, limit=50, work=None):
    if offset < 0 or limit < 1:
        raise ValueError('Observation pages require offset >= 0 and limit >= 1.')
    state = environment_for(store, task_id)
    found = []
    for reference, row in observation_records(store, task_id):
        summary = observation_summary(reference, row, state)
        if evidence_id:
            if reference == evidence_id:
                return {'status': 'succeeded', 'observation': summary,
                        'source_host_observation_id': reference,
                        'original': json.loads(evidence.read_bytes(task_id, reference)),
                        'guidance': 'Cite source_host_observation_id for the retrieved observation. '
                                    'This retrieval does not reread the remote file or refresh its generation.',
                        'executed_remote': False}
            continue
        matches = _matching_entries(row, query) if query else []
        if query and not matches and query.casefold() not in _search_text(row):
            continue
        found.append({**summary, **({'matching_entries': matches} if matches else {})})
    if evidence_id:
        from plumb.context.prepared_observations import read_prepared_result

        if prepared := read_prepared_result(store, evidence, task_id, work, evidence_id):
            return prepared
        raise ValueError('No readable host observation with this ID belongs to this task.')
    page = found[offset:offset + limit]
    return {'status': 'succeeded', 'observations': page, 'total': len(found),
            'next_offset': offset + len(page) if offset + len(page) < len(found) else None,
            'executed_remote': False,
            'guidance': 'Execute the returned read_action to read the original before citing it. '
                        'Do not construct context/originals paths: live receipts may postdate this Session snapshot. '
                        'Use exact discovered paths and members; current_material is not live service readiness.'}


def _search_text(row):
    arguments = row['arguments']
    return ' '.join([row['name'], *(str(arguments.get(key) or '')
                                  for key in ('path', 'member', 'object_id', 'url', 'command', 'spec', 'stage'))]).casefold()


def _matching_entries(row, query):
    result, matches = row['result'], []
    inspection = result.get('inspection', {})
    for entry in inspection.get('entries', []):
        if query.casefold() in entry['name'].casefold():
            path = str(PurePosixPath(inspection['path']) / entry['name'])
            matches.append({'path': path, 'bytes': entry['bytes'], 'mode': entry['mode'],
                            'resource_type': 'remote_entry',
                            'read_action': {'tool': 'plumb_lab_inspect', 'arguments': {'path': path}}})
    material = result.get('material', {})
    for entry in material.get('entries', []):
        if query.casefold() in entry['name'].casefold():
            matches.append({'path': material['path'], 'member': entry['name'],
                            'kind': entry['kind'], 'bytes': entry['bytes'],
                            'resource_type': 'archive_member',
                            'read_action': {'tool': 'plumb_lab_material', 'arguments': {
                                'path': material['path'], 'member': entry['name']}}})
    return matches
