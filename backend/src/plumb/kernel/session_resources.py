"""Describe existing Session files without granting additional input or history access."""

from plumb.contracts.session_resources import knowledge_documents, read_action, snapshot_files


def resource_catalog(directory, must_read):
    documents = knowledge_documents(directory)
    required = set(must_read)
    documents = [{**row, 'required': row['doc_id'] in required} for row in documents]
    inputs = _snapshot_index(directory, 'inputs', len(snapshot_files(directory, 'inputs')),
                             resource_type='assigned_evidence_index')
    original_rows = snapshot_files(directory, 'context/originals')
    originals = _snapshot_index(directory, 'context/originals', len(original_rows))
    indices = []
    for path in ('inputs/_port_manifest.json', 'context/originals/_index.json',
                 'context/lab-observations.json', 'context/task-state.json',
                 'context/deployment-handoff.json', 'context/previous-attempt-artifacts/_index.json'):
        if (directory / path).is_file():
            indices.append({'path': path, 'resource_type': 'index', 'read_action': read_action(path)})
    return {'documents': documents, 'input_index': inputs, 'originals': originals, 'indices': indices,
            'originals_index': originals,
            'taskpack_fields': {field: read_action('taskpack.json', pointer='/' + field)
                                for field in ('capability/must_read', 'acceptance', 'inputs',
                                              'artifact_contract', 'exit_gate', 'audit')},
            'history_available': (directory / 'context').is_dir()}


def _snapshot_index(directory, prefix, entry_count, *, resource_type='historical_evidence_index'):
    path = f'{prefix}/_index.json'
    if not (directory / path).is_file():
        return {'available': False, 'entry_count': 0}
    return {'available': True, 'entry_count': entry_count, 'resource_type': resource_type,
            'path': path, 'read_action': read_action(path)}
