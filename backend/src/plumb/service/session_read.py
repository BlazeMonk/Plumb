"""Read this attempt's supplied files without depending on a shell JSON interpreter."""

import json
from pathlib import Path

from plumb.service.session_listing import directory_reply, search_text
from plumb.service.session_paths import input_media, resolve_session_path
from plumb.contracts.session_resources import read_action
from plumb.contracts.tool_errors import value_type


class SessionPointerError(ValueError):
    """Keep a failed selection separate from a missing file or a successful read."""

    def __init__(self, key, pointer, resolved_pointer, value):
        super().__init__(f'JSON pointer component {key!r} does not exist in this value.')
        self.pointer, self.resolved_pointer = pointer, resolved_pointer
        self.value_type = value_type(value)
        self.keys = tuple(value) if isinstance(value, dict) else ()
        self.length = len(value) if isinstance(value, list) else None

    def result(self, path):
        navigation = {'pointer': self.resolved_pointer, 'value_type': self.value_type,
                      'read_action': read_action(path, pointer=self.resolved_pointer)}
        if self.value_type == 'object':
            navigation['children'] = [
                {'key': key, 'read_action': read_action(path, pointer=self.resolved_pointer + '/'
                                                       + key.replace('~', '~0').replace('/', '~1'))}
                for key in self.keys]
        if self.length is not None:
            navigation.update(length=self.length,
                              valid_index_range=[0, self.length - 1] if self.length else None)
        return {'status': 'failed', 'code': 'session_json_pointer_missing', 'path': path,
                'pointer': self.pointer, 'error': str(self), 'navigation': navigation,
                'guidance': 'The requested selection failed; navigation describes structure only. '
                            'Use a listed read_action or a valid array index under navigation.pointer. '
                            'Do not repeat the same pointer or infer that the original file is missing.',
                'executed_shell': False}


def read_session_file(session_dir, path, *, pointer='', query='', offset=0, limit=50,
                      reread=False, allowed_read_roots=(), denied_read_paths=()):
    root = Path(session_dir).resolve()
    if offset < 0 or limit < 1:
        raise ValueError('File pages require offset >= 0 and limit >= 1.')
    if pointer and query:
        raise ValueError('Choose a JSON pointer or a text query, not both.')
    logical, source = resolve_session_path(root, path, allowed_read_roots, denied_read_paths)
    if source.is_dir():
        if pointer:
            raise ValueError('JSON pointers apply to files, not directories.')
        return directory_reply(root, logical, source, query, offset, limit,
                               allowed_read_roots, denied_read_paths)
    if not source.is_file():
        return _missing(root, logical, source, allowed_read_roots, denied_read_paths)
    try:
        text = source.read_text(encoding='utf-8')
    except UnicodeDecodeError as error:
        media = input_media(root, logical) or 'application/octet-stream'
        return {'status': 'blocked', 'code': 'binary_not_model_readable', 'path': logical,
                'media_type': media, 'read_action': read_action(logical),
                'execution_scope': 'host', 'bytes': source.stat().st_size,
                'text': '', 'error': 'Binary artifacts are host-stored and are not decoded into model context.',
                'guidance': 'Use the host research/decompiler or SCA path for this input; do not base64, '
                            'transcode or partially read it as text.', 'executed_shell': False}
    if query:
        return search_text(text, logical, query, offset, limit)
    media = input_media(root, logical)
    return _read_value(text, logical, pointer, media)


def _read_value(text, path, pointer, media):
    if Path(path).suffix != '.json':
        if pointer:
            raise ValueError('JSON pointers require a .json file.')
        return {'status': 'succeeded', 'path': path, 'media_type': media or 'text/plain',
                'text': text, 'executed_shell': False}
    value = json.loads(text)
    return {'status': 'succeeded', 'path': path, 'media_type': media or 'application/json', 'pointer': pointer,
            'value': _select(value, pointer), 'executed_shell': False}


def _missing(root, logical, source, allowed, denied):
    parent = str(Path(logical).parent)
    listing = directory_reply(root, parent, source.parent, '', 0, 50, allowed, denied) if source.parent.is_dir() else {}
    return {'status': 'failed', 'code': 'session_file_missing',
            'error': f'Session file {logical!r} does not exist.',
            'available_entries': listing.get('available_entries', []), 'directory': parent,
            'entries': listing.get('entries', []), 'next_offset': listing.get('next_offset'),
            'read_action': read_action(parent if listing else '.'),
            'guidance': 'Use a returned read_action or inputs/_index.json; do not construct paths from evidence IDs. '
                        'Original work contracts are TaskPack fields: use taskpack.json pointers '
                        '/artifact_contract, /exit_gate and /audit, not guessed contracts/ files. '
                        'Live observations use plumb_observations(evidence_id=...) when that tool is available.',
            'executed_shell': False}


def _select(value, pointer):
    if not pointer:
        return value
    if not pointer.startswith('/'):
        raise ValueError('A JSON pointer is empty or starts with /, such as /acceptance/0.')
    resolved = ''
    for encoded in pointer[1:].split('/'):
        key = encoded.replace('~1', '/').replace('~0', '~')
        try:
            value = value[int(key)] if isinstance(value, list) and key.isdecimal() else value[key]
        except (IndexError, KeyError, TypeError):
            raise SessionPointerError(key, pointer, resolved, value) from None
        resolved += '/' + encoded
    return value
