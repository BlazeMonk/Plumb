"""File-backed submission contracts; bytes travel through the host, never the model."""

import re
from pathlib import PurePosixPath

from plumb.contracts.tool_errors import ToolArgumentError

MAX_ARTIFACT_SOURCE_BYTES = 64 * 1024 * 1024
MAX_ARTIFACT_BATCH_FILES = 16384
MAX_ARTIFACT_BATCH_PLAN_BYTES = 8 * 1024 * 1024


def source_schema():
    return {'type': 'object', 'additionalProperties': False,
            'required': ['kind', 'source_ref', 'path', 'expected_bytes', 'expected_sha256'],
            'properties': {
                'kind': {'type': 'string', 'enum': ['lab_file']},
                'source_ref': {'type': 'string', 'description': 'Persisted source session ID: this '
                               'session or an earlier author attempt of this work/replaced work.'},
                'path': {'type': 'string', 'description': 'Stable path relative to the host-managed remote '
                         'submission root, starting with out/. The author writes under its '
                         'host-managed out-<session_id> alias, but source.path always uses out/. '
                         'A model cannot choose a custom root.'},
                'expected_bytes': {'type': 'integer', 'minimum': 1, 'maximum': MAX_ARTIFACT_SOURCE_BYTES},
                'expected_sha256': {'type': 'string', 'pattern': '^[a-f0-9]{64}$'}}}


def batch_source_schema():
    """A compact pointer to a host-read JSON plan; no file hash is model context."""
    return {'type': 'object', 'additionalProperties': False,
            'required': ['kind', 'source_ref', 'path'],
            'properties': {
                'kind': {'type': 'string', 'enum': ['lab_file']},
                'source_ref': {'type': 'string', 'description': 'The authoritative author session '
                               'whose out/ directory contains both this plan and every listed file.'},
                'path': {'type': 'string', 'description': 'Path to out/artifact_batch_plan.json, relative '
                         'to the host-managed remote submission root. The physical plan is '
                         'written through the out-<session_id> alias, but source.path always '
                         'uses out/. The host reads and pins this plan itself.'}}}


def validate_source(source):
    from plumb.contracts.tool_arguments import validate_arguments

    validate_arguments(source_schema(), source, path='source')
    _validate_remote_path(source['path'])
    _validate_source_ref(source['source_ref'])
    if not 1 <= source['expected_bytes'] <= MAX_ARTIFACT_SOURCE_BYTES:
        raise ToolArgumentError('File submission size must be between 1 byte and 64 MiB.',
                                field='source.expected_bytes')
    if not re.fullmatch(r'[a-f0-9]{64}', source['expected_sha256']):
        raise ToolArgumentError('Expected SHA-256 must be 64 lowercase hexadecimal characters.',
                                field='source.expected_sha256')
    return source


def validate_batch_source(source):
    from plumb.contracts.tool_arguments import validate_arguments

    validate_arguments(batch_source_schema(), source, path='source')
    _validate_remote_path(source['path'])
    _validate_source_ref(source['source_ref'])
    return source


def validate_batch_plan(plan, source_ref):
    """Validate a host-read plan before any item reaches staging or evidence."""
    if not isinstance(plan, dict) or not isinstance(plan.get('version'), int):
        raise ToolArgumentError('Artifact batch plan must be an object with an integer version.',
                                field='plan', expected='{"version":1,"items":[...]}')
    if plan.get('version') != 1:
        raise ToolArgumentError('Unsupported artifact batch plan version.', field='plan.version',
                                expected=1, actual=plan.get('version'))
    items = plan.get('items')
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_ARTIFACT_BATCH_FILES:
        raise ToolArgumentError('Artifact batch plan items must be a nonempty bounded array.',
                                field='plan.items', expected=f'1..{MAX_ARTIFACT_BATCH_FILES} files',
                                actual=len(items) if isinstance(items, list) else type(items).__name__)
    paths, published = set(), set()
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise ToolArgumentError(f'Artifact batch item {index} must be an object.',
                                    field=f'plan.items[{index}]', expected='object')
        allowed = {'kind', 'path', 'relative_path', 'media_type'}
        if set(item) - allowed or not {'kind', 'path', 'relative_path'} <= set(item):
            raise ToolArgumentError(
                f'Artifact batch item {index} must declare kind, path and relative_path.',
                field=f'plan.items[{index}]',
                missing=sorted({'kind', 'path', 'relative_path'} - set(item)),
                extra=sorted(set(item) - allowed))
        if item['kind'] != 'file':
            raise ToolArgumentError(f'Artifact batch item {index} kind must be file.',
                                    field=f'plan.items[{index}].kind', expected='file',
                                    actual=item['kind'])
        _validate_remote_path(item['path'])
        _validate_published_path(item['relative_path'])
        if 'media_type' in item and (not isinstance(item['media_type'], str)
                                     or not item['media_type'].strip()):
            raise ToolArgumentError(f'Artifact batch item {index} media_type must be nonempty text.',
                                    field=f'plan.items[{index}].media_type')
        if item['path'] in paths:
            raise ToolArgumentError(f'Artifact batch plan repeats remote path: {item["path"]}',
                                    field=f'plan.items[{index}].path')
        if item['relative_path'] in published:
            raise ToolArgumentError(
                f'Artifact batch plan repeats published path: {item["relative_path"]}',
                field=f'plan.items[{index}].relative_path')
        paths.add(item['path'])
        published.add(item['relative_path'])
    return {'source_ref': source_ref, 'items': [{'kind': 'file', **item} for item in items]}


def default_media_type(relative_path):
    suffix = PurePosixPath(relative_path).suffix.lower()
    media = {
        '.csv': 'text/csv', '.json': 'application/json', '.md': 'text/markdown',
        '.txt': 'text/plain', '.py': 'text/x-python', '.properties': 'text/plain',
        '.conf': 'text/plain', '.cfg': 'text/plain', '.xml': 'application/xml',
        '.yaml': 'text/yaml', '.yml': 'text/yaml', '.sh': 'text/x-shellscript',
        '.jar': 'application/java-archive', '.war': 'application/java-archive',
        '.zip': 'application/zip', '.tar': 'application/x-tar',
        '.gz': 'application/gzip', '.so': 'application/x-sharedlib',
        '.bin': 'application/octet-stream', '.pdf': 'application/pdf',
        '.png': 'image/png', '.gif': 'image/gif', '.ico': 'image/vnd.microsoft.icon',
    }.get(suffix, 'application/octet-stream')
    return media


def _validate_remote_path(path):
    if (not isinstance(path, str) or not path.startswith('out/') or '\\' in path or '\x00' in path
            or any(part in ('', '.', '..') for part in path.split('/'))
            or PurePosixPath(path).is_absolute()):
        raise ToolArgumentError('Source path must be a regular file below the source session out/.',
                                field='source.path', expected='out/<relative file>')
    return path


def _validate_published_path(path):
    checked = path.removeprefix('out/') if isinstance(path, str) else ''
    parts = PurePosixPath(checked).parts
    # Staging uses PurePosixPath identities; aliases must not pass raw batch uniqueness.
    if (not parts or checked.startswith('/') or '\\' in checked or '\x00' in checked
            or any(part in ('', '.', '..') for part in checked.split('/'))
            or parts[0].startswith(('out-', 'work-'))):
        raise ToolArgumentError('Published artifact path must be relative to the session output directory '
                                'without empty, dot or parent components.',
                                field='relative_path', expected='canonical relative output path')
    return checked


def _validate_source_ref(source_ref):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,100}', source_ref):
        raise ToolArgumentError('Invalid source session ID.', field='source.source_ref')
    return source_ref
