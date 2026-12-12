"""Exact document identities and actions for the Session's frozen readable resources."""

import json


def read_action(path, *, pointer=''):
    arguments = {'path': path}
    if pointer:
        arguments['pointer'] = pointer
    return {'tool': 'plumb_session_read', 'arguments': arguments}


def knowledge_documents(root):
    manifest = root / 'MANIFEST.json'
    if not manifest.is_file():
        return []
    body = json.loads(manifest.read_text(encoding='utf-8'))
    if not body.get('docs'):
        return []
    own = 'experts/' + body['expert_id'] + '/'
    rows = []
    # Manifest IDs name documents; they are neither filesystem paths nor integrity checks.
    for identifier in body.get('docs', {}):
        if identifier.startswith('common/'):
            path = identifier + '.md'
        elif identifier.startswith(own):
            path = 'docs/' + identifier.removeprefix(own) + '.md'
        else:
            continue
        rows.append({'doc_id': identifier, 'path': path, 'resource_type': 'knowledge_document',
                     'read_action': read_action(path)})
    return rows


def snapshot_files(root, prefix):
    index = root / prefix / '_index.json'
    return json.loads(index.read_text(encoding='utf-8')) if index.is_file() else []
