"""Fixed source processing contract: model words in, host-owned path and action out."""

from pathlib import PurePosixPath
import re

OUTPUT_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\.jsonl$')
SUFFIX = re.compile(r'^\.[A-Za-z0-9][A-Za-z0-9_-]{0,15}$')
MAX_PATTERNS = 32
MAX_PATTERN_BYTES = 1024
MAX_SUFFIXES = 64
MAX_EXCLUDE_DIRS = 64
EXCLUDE_DIR_NAME = re.compile(r'^[A-Za-z0-9_.-]{1,128}$')


def input_schema():
    return {'type': 'object', 'required': ['action', 'source_path'],
            'additionalProperties': False, 'properties': {
                'action': {'type': 'string', 'enum': ['text_search', 'file_inventory']},
                'source_path': {'type': 'string'},
                'patterns': {'type': 'array',
                            'items': {'type': 'string', 'minLength': 1, 'maxLength': 1024},
                            'minItems': 1, 'maxItems': MAX_PATTERNS},
                'include_suffixes': {'type': 'array',
                                     'items': {'type': 'string', 'minLength': 2, 'maxLength': 32},
                                     'maxItems': MAX_SUFFIXES},
                'exclude_dirs': {'type': 'array',
                                 'items': {'type': 'string', 'minLength': 1, 'maxLength': 128},
                                 'maxItems': MAX_EXCLUDE_DIRS},
                'start_after_path': {'type': 'string', 'minLength': 1, 'maxLength': 4096},
                'start_after_line': {'type': 'integer', 'minimum': 0},
                'output_name': {'type': 'string', 'minLength': 1, 'maxLength': 134,
                    'pattern': r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}(?:\.jsonl)?$',
                    'description': 'Optional logical basename. The host adds .jsonl; omit to let the host name it.'},
                'case_insensitive': {'type': 'boolean'},
                'max_matches': {'type': 'integer', 'minimum': 1, 'maximum': 1_000_000},
            }}


def plan(arguments, *, source_roots, output_root, source_paths=None):
    if not isinstance(arguments, dict):
        raise ValueError('Process arguments must be an object.')
    action = arguments.get('action')
    if action not in ('text_search', 'file_inventory'):
        raise ValueError('Process action is not supported.')
    patterns = tuple(arguments.get('patterns', ()) if action == 'text_search' else ())
    include_suffixes = tuple(arguments.get('include_suffixes', ()))
    if action == 'text_search' and not patterns:
        raise ValueError('text_search requires at least one pattern.')
    if len(patterns) > MAX_PATTERNS or len(include_suffixes) > MAX_SUFFIXES:
        raise ValueError('Process request exceeds fixed pattern or suffix limits.')
    for pattern in patterns:
        if not isinstance(pattern, str) or not pattern or len(pattern.encode('utf-8')) > MAX_PATTERN_BYTES:
            raise ValueError('Process pattern is outside the fixed limit.')
        try:
            re.compile(pattern)
        except re.error as error:
            raise ValueError(f'Process pattern is invalid: {error}') from error
    for suffix in include_suffixes:
        if not isinstance(suffix, str) or not SUFFIX.fullmatch(suffix):
            raise ValueError('Process suffix must be a simple file suffix such as .java.')
    exclude_dirs = tuple(arguments.get('exclude_dirs', ()))
    if len(exclude_dirs) > MAX_EXCLUDE_DIRS:
        raise ValueError('Process request exceeds fixed exclude_dirs limit.')
    for dirname in exclude_dirs:
        if not isinstance(dirname, str) or not EXCLUDE_DIR_NAME.fullmatch(dirname) or dirname in ('.', '..'):
            raise ValueError('Process exclude_dirs entries must be simple directory names.')
    start_after_path = arguments.get('start_after_path')
    if start_after_path is not None:
        if (not isinstance(start_after_path, str) or not start_after_path
                or '\x00' in start_after_path or '..' in PurePosixPath(start_after_path).parts):
            raise ValueError('Process start_after_path must be valid POSIX text without traversal.')
    start_after_line = arguments.get('start_after_line')
    if start_after_line is not None:
        if not isinstance(start_after_line, int) or isinstance(start_after_line, bool) or start_after_line < 0:
            raise ValueError('Process start_after_line must be a non-negative integer.')
        if not start_after_path:
            raise ValueError('Process start_after_line requires start_after_path.')
    output_name = arguments.get('output_name')
    if isinstance(output_name, str) and not output_name.endswith('.jsonl'):
        output_name += '.jsonl'
    if not isinstance(output_name, str) or not OUTPUT_NAME.fullmatch(output_name):
        raise ValueError('Process output_name must be a JSONL basename without directories.')
    source_path = _authorized_source(arguments.get('source_path'), source_roots)
    if source_paths is not None:
        exact_paths = tuple(PurePosixPath(str(path)) for path in source_paths)
        if not exact_paths:
            raise ValueError('Process expanded source_paths cannot be empty.')
        for path in exact_paths:
            _authorized_source(str(path), source_roots)
        processing_roots = exact_paths
    else:
        processing_roots = (PurePosixPath(source_path),)
    output_root = str(PurePosixPath(output_root))
    output_path = str(PurePosixPath(output_root) / output_name)
    planned = {'action': action, 'source_path': source_path, 'source_paths': [str(path) for path in processing_roots],
               'patterns': list(patterns), 'include_suffixes': list(include_suffixes),
               'output_root': output_root, 'output_path': output_path,
               'case_insensitive': bool(arguments.get('case_insensitive', True)),
               'max_matches': int(arguments.get('max_matches', 1_000_000))}
    if exclude_dirs:
        planned['exclude_dirs'] = list(exclude_dirs)
    if start_after_path:
        planned['start_after_path'] = start_after_path
    if start_after_line is not None:
        planned['start_after_line'] = start_after_line
    return planned


def _authorized_source(value, roots):
    if not isinstance(value, str) or '\x00' in value:
        raise ValueError('Process source_path must be valid POSIX text.')
    source = PurePosixPath(value)
    if (not source.is_absolute() or '..' in source.parts
            or not any(source == PurePosixPath(root) or source.is_relative_to(PurePosixPath(root))
                       for root in roots if root)):
        raise ValueError('Process source_path is outside this work order direct material roots.')
    return str(source)
