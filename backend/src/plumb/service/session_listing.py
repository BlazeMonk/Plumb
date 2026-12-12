"""Discover readable files without invoking shell tools or traversing parent directories."""

from pathlib import PurePosixPath

from plumb.service.session_paths import knowledge_documents, resolve_session_path


def directory_reply(root, logical, source, query, offset, limit, allowed_roots, denied_paths):
    rows = list(_entries(root, logical, source, bool(query), allowed_roots, denied_paths))
    documents = {row['path']: row['doc_id'] for row in knowledge_documents(root)}
    for row in rows:
        if row['path'] in documents:
            row['doc_id'] = documents[row['path']]
    if query:
        rows = [row for row in rows if query.casefold() in
                (row['path'] + ' ' + row.get('doc_id', '')).casefold()]
    rows.sort(key=lambda row: row['path'])
    page = rows[offset:offset + limit]
    return {'status': 'succeeded', 'directory': logical, 'entries': page, 'total': len(rows),
            'available_entries': [PurePosixPath(row['path']).name for row in page],
            'next_offset': offset + len(page) if offset + len(page) < len(rows) else None,
            'executed_shell': False}


def _entries(root, logical, source, recursive, allowed, denied):
    pending, visited = [(logical, source)], set()
    while pending:
        parent, directory = pending.pop()
        if directory in visited:
            continue
        visited.add(directory)
        for child in sorted(directory.iterdir()):
            name = str(PurePosixPath(parent) / child.name)
            try:
                name, target = resolve_session_path(root, name, allowed, denied, aliases=False)
            except ValueError:
                continue  # A directory listing must not advertise inaccessible links or secrets.
            kind = 'directory' if target.is_dir() else 'file'
            yield {'path': name, 'kind': kind,
                   'read_action': {'tool': 'plumb_session_read', 'arguments': {'path': name}}}
            if recursive and target.is_dir():
                pending.append((name, target))


def search_text(text, path, query, offset, limit):
    matches = [{'line': index, 'text': line} for index, line in enumerate(text.splitlines(), 1)
               if query.casefold() in line.casefold()]
    page = matches[offset:offset + limit]
    return {'status': 'succeeded', 'path': path, 'matches': page, 'total': len(matches),
            'next_offset': offset + len(page) if offset + len(page) < len(matches) else None,
            'executed_shell': False}
