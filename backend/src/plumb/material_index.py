"""Pure validation shared before any kernel or executor imports are possible."""

from pathlib import PurePosixPath

MATERIAL_NOTE_MAX_CHARS = 2048


def materials_index_problem(document):
    """Validate the conductor's compact product-wide accepted-material pointer ledger."""
    if not isinstance(document, dict):
        return 'Materials index must be a JSON object.'
    if (type(document.get('version')) is not int or document['version'] != 1
            or not isinstance(document.get('product_id'), str) or not document['product_id'].strip()):
        return 'Materials index requires version=1 and nonempty product_id.'
    entries = document.get('entries')
    if not isinstance(entries, list) or len(entries) > 200:
        return 'Materials index requires entries as an array of at most 200 rows.'
    keys, paths = set(), set()
    for index, row in enumerate(entries, 1):
        if problem := _entry_problem(row, index):
            return problem
        if row['key'] in keys:
            return f"Duplicate materials key: {row['key']!r}."
        if row['absolute_path'] in paths:
            return f"Duplicate materials absolute_path: {row['absolute_path']!r}."
        keys.add(row['key'])
        paths.add(row['absolute_path'])
    return ''


def _entry_problem(row, index):
    if not isinstance(row, dict):
        return f'Materials entry {index} must be an object.'
    required = {'key', 'name', 'type', 'status', 'absolute_path', 'source', 'evidence_refs'}
    if not required.issubset(row):
        return (f'Materials entry {index} requires key, name, type, status, absolute_path, '
                'source and evidence_refs.')
    for field in ('key', 'name', 'type', 'status', 'absolute_path'):
        if not isinstance(row[field], str) or not row[field].strip():
            return f'Materials entry {index} field {field!r} must be nonempty text.'
    key = row['key']
    if not all(ch.isalnum() or ch in '_.-' for ch in key):
        return f'Materials key {key!r} may contain only letters, digits, dot, hyphen and underscore.'
    path = row['absolute_path']
    posix = PurePosixPath(path)
    if not posix.is_absolute() or '\\' in path or '..' in posix.parts:
        return f'Materials entry {key!r} absolute_path must be a normalized absolute POSIX path.'
    if row['type'] not in {
        'source_tree', 'extracted_tree', 'architecture', 'attack_surface', 'interface_inventory',
        'runtime_environment', 'sca_inventory', 'credentials', 'access_contract', 'static_baseline',
        'validation_results', 'poc', 'report',
    }:
        return f'Materials entry {key!r} has an unsupported type.'
    if row['status'] not in {'available', 'superseded', 'unavailable'}:
        return f'Materials entry {key!r} has an unsupported status.'
    source = row['source']
    if not isinstance(source, dict) or not source.get('task_id') or not source.get('work_order_id') or not source.get('session_id'):
        return (f'Materials entry {key!r} source must identify task_id, work_order_id/session_id '
                'and optionally delivery_id/artifact_ref.')
    if any(not isinstance(source.get(field, ''), str) for field in
           ('task_id', 'work_order_id', 'session_id', 'delivery_id', 'artifact_ref')):
        return f'Materials entry {key!r} source identifiers must be text.'
    refs = row['evidence_refs']
    if not isinstance(refs, list) or not refs or not all(isinstance(ref, str) and ref.strip()
                                                         for ref in refs):
        return f'Materials entry {key!r} must cite one or more evidence or accepted artifact refs.'
    if not isinstance(row.get('note', ''), str):
        return f'Materials entry {key!r} note must be text.'
    if len(row.get('note', '')) > MATERIAL_NOTE_MAX_CHARS:
        return (f'Materials entry {key!r} note exceeds '
                f'{MATERIAL_NOTE_MAX_CHARS} characters.')
    return ''
