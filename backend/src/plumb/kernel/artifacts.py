"""The host collects an expert's files; local model shells remain read-only."""

import json
import os
from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile

from plumb.contracts.tool_errors import ToolArgumentError, value_type
from plumb.kernel.artifact_receipts import stored_digest


def collect_artifacts(output, directory, evidence, *, task_id, session_id, work_order_id, attempt,
                      store=None, session=None):
    """Validate the external file submission once, then publish its immutable receipts."""
    rows = output.get('artifacts', ()) if isinstance(output, dict) else ()
    if not isinstance(rows, (list, tuple)):
        raise ValueError('Delivery artifacts must be an array.')
    normalized = [_submission(row, session_id) for row in rows]
    references = output.get('artifact_refs', ())
    if references:
        if store is None or session is None:
            raise ValueError('Staged artifacts require the current persisted delivery identity.')
        from plumb.kernel.artifact_staging import staged_submissions

        normalized.extend(staged_submissions(store, evidence, session, references))
    paths = [row['relative_path'] for row in normalized]
    if len(paths) != len(set(paths)):
        raise ValueError('Delivery artifact paths must be unique.')
    for row in normalized:
        validate_media(row)
    root = Path(directory) / f'out-{session_id}'
    if root.is_symlink():
        raise ValueError('Session output directory must not be a symlink.')
    root.mkdir(exist_ok=True)
    recorded = _recorded_digests(evidence, task_id, session_id)
    manifest = []
    for index, row in enumerate(normalized, 1):
        path = _output_path(root, row['relative_path'])
        content = row['content'].encode('utf-8') if 'content' in row else row['content_bytes']
        _write_once(path, content)
        reference = f'{session_id}-artifact-{index}'
        evidence.put(task_id, reference, content, kind='expert_artifact')
        manifest.append({'relative_path': row['relative_path'], 'media_type': row['media_type'],
                         'evidence_refs': row['evidence_refs'], 'artifact_ref': reference,
                         'bytes': len(content),
                         **recorded.get(reference, row.get('_receipt_metadata', {})),
                         **({'binary': True} if 'content_bytes' in row else {}), 'simulation': True})
    receipt = {'task_id': task_id, 'session_id': session_id, 'work_order_id': work_order_id,
               'attempt': attempt, 'artifacts': manifest, 'simulation': True}
    evidence.put(task_id, f'{session_id}-artifact-manifest',
                 json.dumps(receipt, ensure_ascii=False, sort_keys=True).encode(), kind='artifact_manifest')
    return tuple(manifest)


def _recorded_digests(evidence, task_id, session_id):
    reference = f'{session_id}-artifact-manifest'
    if not evidence.exists(task_id, reference):
        return {}
    # Settlement may replay a collection written by an older version. Keep its
    # original metadata so the same immutable manifest ID still names the same bytes.
    manifest = json.loads(evidence.read_bytes(task_id, reference))
    return {row['artifact_ref']: stored_digest(row) for row in manifest['artifacts']}


def _submission(row, session_id):
    binary = 'content_bytes' in row
    keys = ({'relative_path', 'media_type', 'content_bytes', 'evidence_refs'} if binary
            else {'relative_path', 'media_type', 'content', 'evidence_refs'})
    if not isinstance(row, dict):
        raise ToolArgumentError('An artifact must be an object.', field='$',
                                expected='object', actual=value_type(row))
    if set(row) != keys:
        raise ToolArgumentError('An artifact must declare relative_path, media_type, content and evidence_refs.',
                                field='$', missing=sorted(keys - set(row)), extra=sorted(set(row) - keys))
    for key in ('relative_path', 'media_type'):
        if not isinstance(row[key], str) or not row[key].strip():
            raise ToolArgumentError(f'Artifact {key} must be nonempty text.', field=key,
                                    expected='nonempty string', actual=value_type(row[key]))
    if not binary:
        if not isinstance(row['content'], str) or not row['content'].strip():
            raise ToolArgumentError('Artifact content must be nonempty text.', field='content',
                                    expected='nonempty string', actual=value_type(row['content']))
    else:
        content = row['content_bytes']
        if not isinstance(content, (bytes, bytearray)) or not content:
            raise ToolArgumentError('Binary artifact content must be nonempty bytes.', field='content_bytes',
                                    expected='bytes', actual=value_type(content))
        row = {**row, 'content_bytes': bytes(content)}
    refs = row['evidence_refs']
    if not isinstance(refs, list) or not all(isinstance(ref, str) for ref in refs):
        raise ToolArgumentError('Artifact evidence_refs must be an array of evidence ids.',
                                field='evidence_refs', expected='array of strings', actual=value_type(refs))
    path = row['relative_path'].removeprefix(f'out-{session_id}/')
    parts = PurePosixPath(path).parts
    if (not parts or path.startswith('/') or '\\' in path or '\x00' in path
            or any(part in ('.', '..') for part in path.split('/'))
            or parts[0].startswith(('out-', 'work-'))):
        raise ToolArgumentError('Artifact paths must be relative to this session output directory.',
                                field='relative_path', expected='relative output path')
    normalized = ({**row, 'relative_path': str(PurePosixPath(path))}
                   if binary else {**row, 'relative_path': str(PurePosixPath(path))})
    validate_media(normalized)
    return normalized


def validate_media(row):
    media = row['media_type'].split(';', 1)[0].strip().lower()
    if PurePosixPath(row['relative_path']).suffix.lower() == '.json' and not (
            media == 'application/json' or media.endswith('+json')):
        raise ToolArgumentError(f"Artifact {row['relative_path']}: JSON file requires JSON media type.",
                                field='media_type', expected='application/json or +json')
    if media != 'application/json' and not media.endswith('+json'):
        return
    if 'content' not in row:
        return
    try:
        json.loads(row['content'], parse_constant=_invalid_constant, object_pairs_hook=_unique_keys)
    except (json.JSONDecodeError, ValueError) as error:
        raise ToolArgumentError(f"Artifact {row['relative_path']}: invalid JSON media: {error}",
                                field='content', expected='valid JSON document') from error


def _invalid_constant(value):
    raise ValueError(f'{value} is not a JSON value.')


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'Duplicate JSON key: {key}')
        result[key] = value
    return result


def _output_path(root, relative):
    path = root / relative
    current = root
    for part in PurePosixPath(relative).parts:
        current = current / part
        if current.is_symlink():
            raise ValueError('Artifact collection cannot follow symlinks.')
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _write_once(path, content):
    with NamedTemporaryFile(dir=path.parent, prefix='.artifact-') as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())
        try:
            os.link(stream.name, path)
        except FileExistsError:
            if path.is_symlink() or path.read_bytes() != content:
                raise ValueError('A collected session artifact cannot be overwritten.') from None
