"""Immutable author submissions; staging never releases a research result."""

import hashlib
import tempfile
from pathlib import Path

from plumb.kernel import statuses
from plumb.kernel.execution import execution_block_reason
from plumb.kernel.artifacts import _submission
from plumb.kernel.artifact_receipts import stored_digest
from plumb.kernel.artifact_validation import artifact_content_diagnostic, artifact_content_problem
from plumb.kernel.delivery_identity import normalize_reference_id
from plumb.contracts.tool_errors import ArtifactValidationError, ToolArgumentError
from plumb.contracts.artifact_source import (
    MAX_ARTIFACT_BATCH_FILES, batch_source_schema, default_media_type,
    source_schema, validate_batch_source, validate_source)

STAGING = 'artifact_staging'
BATCHES = 'artifact_batches'


def artifact_submit_spec():
    return {'type': 'function', 'name': 'plumb_artifact_submit', 'description':
        'Artifact submission v4: stage one own simulation artifact using exactly one of content or source. '
        'Use source for an existing UTF-8 file on the authorized lab node (up to 64 MiB); the host '
        'receives and verifies its bytes without sending the document through model context. '
        'source_ref is this session ID or an earlier author session of this work/replaced work; '
        'All source-specific keys (kind,path,source_ref,expected_bytes,expected_sha256) '
        'must remain inside the nested source object; never flatten them into this tool top-level. '
        'A source-only call is invalid: file-backed submission must still explicitly supply top-level '
        'relative_path, media_type and evidence_refs alongside the nested source. '
        'source.path is relative to its remote session directory and starts with out/. '
        'Binary files and directories are not supported by this text delivery contract. Use it only '
        'for author-owned reports and compact location/index pointers; never use it to move extracted '
        'target-service code trees or archives. '
        'For inline submission content is the complete UTF-8 '
        'document text. For JSON media, content must be a valid JSON document, encoded once as this '
        'tool string argument (not a JSON string containing a second encoded document). '
        'JSON scalars are allowed when the intended document is a scalar; text such as null stays literal. '
        'Returns artifact_ref and path_versions for the final Delivery artifact_refs. '
        'path_versions lists immutable staged choices for this submitted path in this logical delivery. '
        'Select exactly one artifact_ref per published relative_path; a new revision does not replace an old ref. '
        'Staging is not acceptance or original research evidence. Use a new call for a new revision.',
        'inputSchema': {'type': 'object', 'additionalProperties': False,
            'required': ['relative_path', 'media_type', 'evidence_refs'],
            'oneOf': [{'type': 'object', 'properties': {}, 'required': ['content']},
                      {'type': 'object', 'properties': {}, 'required': ['source']}],
            'properties': {
                'relative_path': {'type': 'string', 'description': 'Published artifact identity; required for both inline and source-backed calls.'},
                'media_type': {'type': 'string', 'description': 'Artifact MIME type; required for both inline and source-backed calls.'},
                'content': {'type': 'string', 'description': 'Complete document text; JSON media is '
                           'strictly parsed. No content_kind, json_value, text or null placeholders.'},
                'source': source_schema(),
                'evidence_refs': {'type': 'array', 'items': {'type': 'string'},
                    'description': 'Current-session observation IDs; required for both inline and source-backed calls.'}}}}


def artifact_batch_submit_spec():
    return {'type': 'function', 'name': 'plumb_artifact_submit_batch', 'description':
        'Batch artifact submission: stage many own file-backed artifacts from one JSON plan. '
        'source points to out/artifact_batch_plan.json on this authoritative author session; '
        'the plan contains {version:1,items:[{kind:"file",path:"out/<file>",relative_path:"..."}]}. '
        'The host reads the plan, opens one authorized SFTP transfer stream for all listed files, '
        'computes and records each actual byte count and SHA-256, and returns one artifact_ref per file. '
        'Use this for two or more artifacts (for example analyzer reports plus a complete backend tree); '
        'it supports both UTF-8 text and original binary bytes such as JAR, TAR, ZIP and shared libraries. '
        'Do not paste file content, base64 text, per-file hashes or directory roots in model context. '
        'Every listed file must be a regular file below the referenced author session out/ directory. '
        'All files become visible as staged outputs only after the whole batch is received and validated. '
        'path_versions lists prior and new refs only for the paths in this batch. Before final Delivery, '
        'select exactly one artifact_ref per relative_path across your final inventory; never include both revisions. '
        'Use the selected relative_paths in exit_gate_coverage artifact_paths. Receipt IDs are opaque and '
        'must be copied exactly from the tool response; never predict, extrapolate, or fill numeric ranges. '
        'Staging is still not acceptance.',
        'inputSchema': {'type': 'object', 'additionalProperties': False,
            'required': ['source', 'evidence_refs'],
            'properties': {
                'source': batch_source_schema(),
                'evidence_refs': {'type': 'array', 'items': {'type': 'string'},
                    'description': 'Current-session original observation IDs attached to every batch file.'}}}}


def logical_identity(session):
    return session.logical_delivery_id or session.repair_of_session_id or session.session_id


def staged_path_versions(store, session, paths):
    versions = {path: [] for path in paths}
    for _, row, _ in store._repo.list_collection(
            STAGING, task_id=session.task_id, work_order_id=session.work_order_id):
        path = row['submission']['relative_path']
        if (path in versions and row['status'] == 'staged'
                and row['work_order_id'] == session.work_order_id
                and row['logical_delivery_id'] == logical_identity(session)):
            versions[path].append(row['artifact_ref'])
    return [{'relative_path': path, 'artifact_refs': sorted(refs)}
            for path, refs in sorted(versions.items())]


def staged_delivery_inventory(store, session):
    """Return opaque stage metadata only; never project staged bytes into prompts."""
    inventory = []
    identity = logical_identity(session)
    for _, row, _ in store._repo.list_collection(
            STAGING, task_id=session.task_id, work_order_id=session.work_order_id):
        if (row.get('status') != 'staged'
                or row.get('work_order_id') != session.work_order_id
                or row.get('logical_delivery_id') != identity):
            continue
        submission = row.get('submission') or {}
        content = submission.get('content')
        source = row.get('source_request') or {}
        source = source.get('source', source)
        inventory.append({
            'artifact_ref': row['artifact_ref'],
            'relative_path': submission.get('relative_path'),
            'media_type': submission.get('media_type'),
            'evidence_refs': list(submission.get('evidence_refs', ())),
            'bytes': submission.get('bytes',
                                    len(content.encode()) if isinstance(content, str) else None),
            'sha256': submission.get('sha256') or source.get('expected_sha256'),
            'session_id': row.get('session_id'),
            'logical_delivery_id': row.get('logical_delivery_id'),
        })
    return inventory


def normalize_submit_args(args, *, evidence=None, task_id=None):
    """Normalize only lossless provider argument drift.

    Authors remain responsible for citing real current-session observations. Some
    provider retries drop this field after a long artifact sequence. The only
    lossless recovery is an empty citation; the host never infers or fabricates
    a source session, lab receipt or observation.

    Some providers append read-only location metadata as top-level
    ``absolute_path``/``workspace`` fields. They do not identify the artifact,
    control reception, or participate in evidence validation, so dropping them
    is lossless. All other unknown keys continue to fail schema validation.

    Tokenizer-inserted whitespace inside safe evidence IDs is collapsed losslessly
    (verified against ``evidence`` when supplied); nonexistent IDs are never invented.
    """
    if not isinstance(args, dict):
        return args
    args = {key: value for key, value in args.items() if key not in ('absolute_path', 'workspace')}
    if isinstance(args.get('evidence_refs'), list):
        args['evidence_refs'] = [
            normalize_reference_id(ref, evidence=evidence, task_id=task_id)
            if isinstance(ref, str) else ref
            for ref in args['evidence_refs']
        ]
    if 'evidence_refs' in args or ('source' in args) == ('content' in args):
        return args
    return {**args, 'evidence_refs': []}


def _submission_metadata(envelope, data, *, binary=False):
    meta = {
        'relative_path': envelope['relative_path'],
        'media_type': envelope['media_type'],
        'evidence_refs': list(envelope['evidence_refs']),
        'bytes': len(data),
        'sha256': hashlib.sha256(data).hexdigest(),
    }
    if binary:
        meta['binary'] = True
    return meta


def _comparable_submission(submission):
    if 'bytes' in submission and 'sha256' in submission:
        meta = {key: submission[key] for key in (
            'relative_path', 'media_type', 'evidence_refs', 'bytes', 'sha256')}
        if submission.get('binary'):
            meta['binary'] = True
        return meta
    raw = submission['content'].encode('utf-8') if isinstance(submission.get('content'), str) else b''
    return _submission_metadata(submission, raw, binary=bool(submission.get('binary')))


def _intent_spool_path(evidence, task_id, artifact_ref):
    return evidence.root / task_id / f'.{artifact_ref}.intent'


def _write_intent_spool(evidence, task_id, artifact_ref, data):
    path = _intent_spool_path(evidence, task_id, artifact_ref)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.intent.tmp')
    tmp.write_bytes(data)
    tmp.replace(path)


def stage_artifact(store, evidence, ids, session, args, call_id, *, resolve_source=None):
    from plumb.contracts.tool_arguments import validate_arguments

    args = normalize_submit_args(args, evidence=evidence, task_id=session.task_id)
    validate_arguments(artifact_submit_spec()['inputSchema'], args)
    if ('source' in args) == ('content' in args):
        raise ToolArgumentError('Submit exactly one of content or source.', field='$',
                                expected='content XOR source')
    if not isinstance(call_id, str) or not call_id:
        raise ValueError('Artifact submission requires a call ID.')
    key = session.session_id + '/' + call_id
    source = validate_source(args['source']) if 'source' in args else None
    with store.transaction() as transaction:
        _authorize(transaction, session)
        prior = transaction._repo.load(STAGING, key)
    submission, content_text, data = _prepare_single_submission(
        evidence, session, args, source, prior, resolve_source)
    if prior and prior[0].get('status') == 'staged' and data is None:
        receipt = prior[0]
        blocked = _finish_staging(store, evidence, session, key, receipt)
    else:
        try:
            receipt = _stage_intent(store, evidence, ids, session, args, source, call_id, key,
                                    submission, content_text, data)
        except ArtifactValidationError as error:
            return error.result()
        # A crash after the append can only repeat the same bytes, never a research operation.
        evidence.put(session.task_id, receipt['artifact_ref'], data,
                     kind='staged_expert_artifact')
        blocked = _finish_staging(store, evidence, session, key, receipt)
    diagnostics = _staging_receipt_diagnostics(
        store, evidence, session, submission.get('evidence_refs') or (),
    )
    return {'status': 'cancelled' if blocked else 'succeeded', 'staging_status': 'staged',
            'artifact_ref': receipt['artifact_ref'], 'relative_path': submission['relative_path'],
            'media_type': submission['media_type'], 'bytes': submission['bytes'],
            **stored_digest(receipt),
            'path_versions': staged_path_versions(store, session, [submission['relative_path']]),
            'logical_delivery_id': receipt['logical_delivery_id'], 'simulation': True,
            **diagnostics}


def _prepare_single_submission(evidence, session, args, source, prior, resolve_source):
    if not source:
        validated = _submission(args, session.session_id)
        content_text = validated['content']
        data = content_text.encode('utf-8')
        submission = _submission_metadata(validated, data)
        if prior:
            prior_receipt = prior[0]
            if (prior_receipt.get('source_request') is not None
                    or _comparable_submission(prior_receipt['submission']) != submission):
                raise ValueError('Artifact call ID already identifies different content.')
        return submission, content_text, data
    # Replays and crash recovery use the pinned bytes, not a mutable remote file.
    if prior:
        prior_receipt = prior[0]
        if prior_receipt.get('source_request') != args:
            raise ValueError('Artifact call ID already identifies different content.')
        submission = _comparable_submission(prior_receipt['submission'])
        artifact_ref = prior_receipt['artifact_ref']
        if prior_receipt.get('status') == 'staged' and evidence.exists(session.task_id, artifact_ref):
            return submission, None, None
        spool_path = _intent_spool_path(evidence, session.task_id, artifact_ref)
        if evidence.exists(session.task_id, artifact_ref):
            data = evidence.read_bytes(session.task_id, artifact_ref)
        elif spool_path.is_file():
            data = spool_path.read_bytes()
        elif isinstance(prior_receipt['submission'].get('content'), str):
            data = prior_receipt['submission']['content'].encode('utf-8')
        else:
            raise ValueError('Staged intent bytes are unavailable for replay.')
        return submission, data.decode('utf-8'), data
    if resolve_source is None:
        raise ToolArgumentError('File-backed submission needs an authorized lab file receiver.', field='source')
    # A valid placeholder document validates the envelope before any node access;
    # the actual document is checked after reception, never staged as a placeholder.
    _submission({key: value for key, value in args.items() if key != 'source'}
                | {'content': 'null'}, session.session_id)
    data = resolve_source(source)
    if len(data) != source['expected_bytes'] or hashlib.sha256(data).hexdigest() != source['expected_sha256']:
        raise ToolArgumentError('Source bytes or SHA-256 differ from the expected file. '
                                'Recheck the source; no artifact was staged.', field='source')
    try:
        content = data.decode('utf-8')
    except UnicodeDecodeError as error:
        raise ToolArgumentError('File-backed artifacts must be UTF-8 text.', field='source') from error
    validated = _submission({key: value for key, value in args.items() if key != 'source'}
                            | {'content': content}, session.session_id)
    return _submission_metadata(validated, data), content, data


def _stage_intent(store, evidence, ids, session, args, source, call_id, key, submission, content_text, data):
    with store.transaction() as transaction:
        _authorize(transaction, session)
        work = transaction.load_work_order(session.work_order_id).record
        if diagnostic := artifact_content_diagnostic(submission['relative_path'], content_text, work.artifact_contract):
            raise ArtifactValidationError(diagnostic)
        if problem := artifact_content_problem(submission['relative_path'], content_text, work.artifact_contract):
            raise ToolArgumentError(f"Artifact {submission['relative_path']}: {problem}",
                                    field='content', expected='valid document matching the expert file contract')
        previous = transaction._repo.load(STAGING, key)
        if previous:
            receipt, _revision = previous
            if (_comparable_submission(receipt['submission']) != submission
                    or receipt.get('source_request') != (args if source else None)):
                raise ValueError('Artifact call ID already identifies different content.')
        else:
            artifact_ref = ids.mint('staged-artifact')
            _write_intent_spool(evidence, session.task_id, artifact_ref, data)
            receipt = {'task_id': session.task_id, 'work_order_id': session.work_order_id,
                'session_id': session.session_id, 'logical_delivery_id': logical_identity(session),
                'artifact_ref': artifact_ref, 'status': 'intent', 'submission': submission,
                'call_id': call_id, 'simulation': True, 'provenance': 'derived_author_submission',
                **({'source_request': args} if source else {})}
            transaction._repo.save(STAGING, key, receipt, 0)
    return receipt


def _finish_staging(store, evidence, session, key, receipt):
    with store.transaction() as transaction:
        current, revision = transaction._repo.load(STAGING, key)
        if current['status'] == 'intent':
            transaction._repo.save(STAGING, key, {**current, 'status': 'staged'}, revision)
            transaction.append_event('staged-' + receipt['artifact_ref'], {
                'kind': 'artifact_staged', 'task_id': session.task_id, 'session_id': session.session_id,
                'work_order_id': session.work_order_id, 'logical_delivery_id': logical_identity(session),
                'artifact_ref': receipt['artifact_ref'], 'provenance': 'derived_author_submission',
                'simulation': True})
        blocked = execution_block_reason(transaction, session.task_id)
    _intent_spool_path(evidence, session.task_id, receipt['artifact_ref']).unlink(missing_ok=True)
    return blocked


def _validate_evidence_refs(refs):
    if (not isinstance(refs, list) or not all(isinstance(ref, str) for ref in refs)):
        raise ToolArgumentError('Batch evidence_refs must be an array of evidence ids.',
                                field='evidence_refs', expected='array of strings')
    return refs


def stage_artifact_batch(store, evidence, ids, session, args, call_id, prepared):
    """Stage a completely received batch; transfer and text/binary validation precede visibility."""
    from plumb.contracts.tool_arguments import validate_arguments

    args = normalize_submit_args(args, evidence=evidence, task_id=session.task_id)
    validate_arguments(artifact_batch_submit_spec()['inputSchema'], args)
    validate_batch_source(args['source'])
    _validate_evidence_refs(args['evidence_refs'])
    if not isinstance(call_id, str) or not call_id:
        raise ValueError('Batch artifact submission requires a call ID.')
    if not isinstance(prepared, list) or not 1 <= len(prepared) <= MAX_ARTIFACT_BATCH_FILES:
        raise ToolArgumentError('Prepared batch files must be bounded.', field='items',
                                expected=f'1..{MAX_ARTIFACT_BATCH_FILES} files')
    with store.transaction() as transaction:
        _authorize(transaction, session)
        work = transaction.load_work_order(session.work_order_id).record

    receipts, artifacts, total_bytes = [], [], 0
    with tempfile.TemporaryDirectory(prefix='plumb-stage-batch-') as spool:
        validated_items = []
        try:
            for index, item in enumerate(prepared):
                _, source_request, data = _prepare_batch_submission(
                    session, args, item, index, work.artifact_contract)
                spool_path = Path(spool) / f'{index}.blob'
                spool_path.write_bytes(data)
                validated_items.append({
                    'source_request': source_request,
                    'relative_path': item['relative_path'],
                    'media_type': item['media_type'],
                    'kind': item.get('kind', 'file'),
                    'path': item['path'],
                    'spool_path': spool_path,
                    'bytes': len(data),
                    'sha256': hashlib.sha256(data).hexdigest(),
                })
                data = b''
        except ArtifactValidationError as error:
            error.diagnostic['item_index'] = index
            return error.result()

        manifest = _pin_batch_manifest(store, session, args, call_id, validated_items)
        for index, validated in enumerate(validated_items):
            item = {key: validated[key] for key in ('path', 'relative_path', 'media_type')}

            def spool_loader(path=validated['spool_path']):
                return path.read_bytes()

            item['data_loader'] = spool_loader
            try:
                submission, source_request, data = _prepare_batch_submission(
                    session, args, item, index, work.artifact_contract)
            except ArtifactValidationError as error:
                error.diagnostic['item_index'] = index
                return error.result()
            if source_request != validated['source_request']:
                raise ValueError('Prepared batch bytes changed after manifest validation.')
            receipt = _batch_intent(store, ids, session, args, call_id, index, submission, source_request)
            evidence.put(session.task_id, receipt['artifact_ref'], data,
                         kind='staged_expert_artifact')
            data = b''
            receipts.append(receipt)
            artifact = _batch_artifact(receipt, submission)
            artifacts.append(artifact)
            total_bytes += artifact['bytes']

        if len(receipts) != len(validated_items):
            raise ValueError('Batch publication requires every validated file to be staged.')
        blocked = _finish_batch(store, evidence, session, call_id, receipts, validated_items)
    diagnostics = _staging_receipt_diagnostics(
        store, evidence, session, args.get('evidence_refs') or (),
    )
    return {'status': 'cancelled' if blocked else 'succeeded', 'staging_status': 'staged',
            'artifact_refs': [row['artifact_ref'] for row in artifacts], 'artifacts': artifacts,
            'path_versions': staged_path_versions(store, session, [row['relative_path'] for row in artifacts]),
            'count': len(artifacts), 'bytes': total_bytes,
            'logical_delivery_id': logical_identity(session), 'simulation': True,
            **diagnostics}


def _staging_receipt_diagnostics(store, evidence, session, evidence_refs) -> dict:
    """Attach non-breaking advisory diagnostics for missing evidence_refs and remaining required paths."""
    extra = {}
    task_id = getattr(session, 'task_id', None)
    if evidence is not None and task_id and evidence_refs:
        missing = []
        suggestions = {}
        for ref in evidence_refs:
            if not isinstance(ref, str) or not ref:
                continue
            if evidence.exists(task_id, ref):
                continue
            if ref not in missing:
                missing.append(ref)
            candidates = []
            if evidence.exists(task_id, f'{ref}-receipt'):
                candidates.append(f'{ref}-receipt')
            for prefix in ('ev:', 'dl:', 'ar:', 'env:', 'ctl:'):
                if ref.startswith(prefix):
                    stripped = ref[len(prefix):]
                    if stripped and evidence.exists(task_id, stripped):
                        candidates.append(stripped)
            if candidates:
                suggestions[ref] = candidates
        if missing:
            extra['missing_evidence_refs'] = missing
            if suggestions:
                extra['suggested_evidence_refs'] = suggestions
            extra['evidence_warning'] = (
                'One or more staged evidence_refs do not exist in EvidenceStore and will fail '
                'final Delivery validation unless replaced with verified IDs (e.g. lab-*-receipt '
                'or host-observation-*) via re-staging or inline evidence_produced.'
            )
    try:
        loaded_work = store.load_work_order(session.work_order_id) if getattr(session, 'work_order_id', None) else None
        contract = loaded_work.record.artifact_contract if loaded_work is not None else None
        required_paths = [
            path for path in (contract.get('required_paths') or ())
            if isinstance(path, str) and path.strip()
        ] if isinstance(contract, dict) else []
        if required_paths:
            from fnmatch import fnmatchcase

            staged_rows = staged_delivery_inventory(store, session)
            staged_set = {row.get('relative_path') for row in staged_rows
                          if isinstance(row, dict) and isinstance(row.get('relative_path'), str)}
            remaining = [
                pattern for pattern in required_paths
                if not any(fnmatchcase(staged_path, pattern) for staged_path in staged_set)
            ]
            if remaining:
                extra['required_paths_remaining'] = remaining
    except Exception:
        pass
    return extra

def _prepare_batch_submission(session, args, item, index, contract):
    if not isinstance(item, dict):
        raise ToolArgumentError(f'Batch item {index} must be an object.', field=f'items[{index}]')
    relative_path, media_type = item.get('relative_path'), item.get('media_type')
    if callable(item.get('data_loader')):
        data = item['data_loader']()
    elif isinstance(item.get('data'), (bytes, bytearray)):
        data = bytes(item['data'])
    else:
        raise ToolArgumentError(f'Batch item {index} has no host-received bytes.',
                                field=f'items[{index}].data')
    if (not isinstance(relative_path, str) or not isinstance(media_type, str)
            or not isinstance(item.get('path'), str)):
        raise ToolArgumentError(f'Batch item {index} is missing a path, media type or bytes.',
                                field=f'items[{index}]')
    binary = not _is_text_media(media_type)
    source_request = {'kind': 'lab_file', 'source_ref': args['source']['source_ref'],
                      'path': item['path'], 'expected_bytes': len(data),
                      'expected_sha256': hashlib.sha256(data).hexdigest()}
    if binary and relative_path.lower().endswith('.json'):
        raise ToolArgumentError(f"Artifact {relative_path}: JSON artifacts must be UTF-8 text.",
                                field=f'items[{index}].media_type')
    envelope = _submission({'relative_path': relative_path, 'media_type': media_type,
                            'content': 'null', 'evidence_refs': args['evidence_refs']},
                           session.session_id)
    if binary:
        submission = _submission_metadata(envelope, data, binary=True)
    else:
        try:
            text = data.decode('utf-8')
        except UnicodeDecodeError as error:
            raise ToolArgumentError(
                f"Artifact {relative_path}: text media requires complete UTF-8 bytes.",
                field=f'items[{index}].data') from error
        if diagnostic := artifact_content_diagnostic(relative_path, text, contract):
            raise ArtifactValidationError(diagnostic)
        if problem := artifact_content_problem(relative_path, text, contract):
            raise ToolArgumentError(f"Artifact {relative_path}: {problem}",
                                    field=f'items[{index}].data')
        submission = _submission_metadata(envelope, data)
    return submission, source_request, data


def _batch_intent(store, ids, session, args, call_id, index, submission, source_request):
    with store.transaction() as transaction:
        key = _batch_key(session.session_id, call_id, index)
        previous = transaction._repo.load(STAGING, key)
        if previous:
            receipt = previous[0]
            if (receipt.get('source_request') != source_request
                    or _comparable_submission(receipt['submission']) != submission):
                raise ValueError('Batch call ID already identifies different content.')
        else:
            receipt = {'task_id': session.task_id, 'work_order_id': session.work_order_id,
                'session_id': session.session_id, 'logical_delivery_id': logical_identity(session),
                'artifact_ref': ids.mint('staged-artifact'), 'status': 'intent',
                'submission': submission, 'call_id': call_id,
                'batch_call_id': call_id, 'batch_index': index,
                'source_request': source_request, 'batch_source': args['source'],
                'simulation': True, 'provenance': 'derived_author_batch_submission'}
            transaction._repo.save(STAGING, key, receipt, 0)
    return receipt


def _batch_artifact(receipt, submission):
    size = len(submission['content'].encode('utf-8')) if 'content' in submission else submission['bytes']
    return {'artifact_ref': receipt['artifact_ref'],
            'relative_path': submission['relative_path'],
            'media_type': submission['media_type'], 'bytes': size,
            **stored_digest(receipt),
            **({'binary': True} if submission.get('binary') else {})}


def _batch_manifest_key(session_id, call_id):
    return f'{session_id}/batch:{call_id}'


def _batch_manifest(session, args, call_id, validated_items):
    return {
        'task_id': session.task_id,
        'work_order_id': session.work_order_id,
        'session_id': session.session_id,
        'logical_delivery_id': logical_identity(session),
        'call_id': call_id,
        'source': args['source'],
        'evidence_refs': list(args['evidence_refs']),
        'item_count': len(validated_items),
        'items': [{
            'batch_index': index,
            'path': item['path'],
            'relative_path': item['relative_path'],
            'media_type': item['media_type'],
            'kind': item.get('kind', 'file'),
            'source_request': item['source_request'],
            'bytes': item['bytes'],
            'sha256': item['sha256'],
        } for index, item in enumerate(validated_items)],
    }


def _pin_batch_manifest(store, session, args, call_id, validated_items):
    """Pin all received file identities before any item can become visible."""
    manifest = _batch_manifest(session, args, call_id, validated_items)
    with store.transaction() as transaction:
        _authorize(transaction, session)
        key = _batch_manifest_key(session.session_id, call_id)
        previous = transaction._repo.load(BATCHES, key)
        if previous:
            if previous[0] != manifest:
                raise ValueError(
                    'Batch call ID already identifies a different complete batch. '
                    'Use a new call ID for changed source bytes or item metadata.')
            return manifest
        transaction._repo.save(BATCHES, key, manifest, 0)
    return manifest


def _finish_batch(store, evidence, session, call_id, receipts, validated_items):
    if len(receipts) != len(validated_items):
        raise ValueError('Batch publication requires a complete receipt set.')
    # Read artifact bytes and verify SHA-256 digests BEFORE acquiring the DB write lock.
    for index, (receipt, validated) in enumerate(zip(receipts, validated_items)):
        if index != receipt.get('batch_index'):
            raise ValueError('Batch receipt identity does not match a validated batch item.')
        data = evidence.read_bytes(session.task_id, receipt['artifact_ref'])
        if (len(data) != validated['bytes']
                or hashlib.sha256(data).hexdigest() != validated['sha256']):
            raise ValueError('Batch evidence bytes do not match the pinned preflight bytes.')
    with store.transaction() as transaction:
        for index, (receipt, validated) in enumerate(zip(receipts, validated_items)):
            current, revision = transaction._repo.load(
                STAGING, _batch_key(session.session_id, call_id, index))
            if (index != receipt.get('batch_index')
                    or current['artifact_ref'] != receipt['artifact_ref']
                    or current['session_id'] != session.session_id
                    or current['work_order_id'] != session.work_order_id
                    or current['logical_delivery_id'] != logical_identity(session)
                    or current['source_request'] != validated['source_request']):
                raise ValueError('Batch receipt identity does not match a validated batch item.')
            if current['status'] == 'staged':
                continue
            if current['status'] != 'intent':
                raise ValueError('Batch staging row has an invalid state.')
            transaction._repo.save(STAGING, _batch_key(session.session_id, call_id, index),
                                   {**current, 'status': 'staged'}, revision)
            transaction.append_event('staged-' + receipt['artifact_ref'], {
                'kind': 'artifact_staged', 'task_id': session.task_id,
                'session_id': session.session_id, 'work_order_id': session.work_order_id,
                'logical_delivery_id': logical_identity(session),
                'artifact_ref': receipt['artifact_ref'], 'batch_call_id': call_id,
                'batch_index': index,
                'provenance': 'derived_author_batch_submission', 'simulation': True})
        blocked = execution_block_reason(transaction, session.task_id)
    return blocked


def batch_replay(store, evidence, session, args, call_id, item_count, *, plan_items=None):
    """Return an already completed batch without reopening remote files."""
    from plumb.contracts.tool_arguments import validate_arguments
    args = normalize_submit_args(args, evidence=evidence, task_id=session.task_id)
    validate_arguments(artifact_batch_submit_spec()['inputSchema'], args)
    validate_batch_source(args['source'])
    _validate_evidence_refs(args['evidence_refs'])
    rows = [row for _, row, _ in store._repo.list_collection(STAGING, task_id=session.task_id)
            if row.get('batch_call_id') == call_id and row.get('session_id') == session.session_id]
    if len(rows) != item_count:
        return None
    expected_manifest = store._repo.load(BATCHES, _batch_manifest_key(session.session_id, call_id))
    if expected_manifest is None:
        return None
    manifest = expected_manifest[0]
    if (manifest.get('item_count') != item_count
            or manifest.get('source') != args['source']
            or manifest.get('evidence_refs') != args['evidence_refs']):
        return None
    rows.sort(key=lambda item: item.get('batch_index', 0))
    if [row.get('batch_index') for row in rows] != list(range(item_count)):
        return None
    replay_items = [{'path': manifest_item['path'],
                     'relative_path': manifest_item['relative_path'],
                     'media_type': manifest_item['media_type'],
                     'kind': manifest_item['kind']}
                    for manifest_item in manifest['items']]
    if plan_items is None or len(plan_items) != item_count:
        return None
    for declared, pinned in zip(plan_items, replay_items):
        if any(declared.get(field) != pinned[field]
               for field in ('path', 'relative_path', 'media_type', 'kind')):
            return None
    artifacts = []
    for row, manifest_item in zip(rows, manifest['items']):
        artifact = _replayed_artifact(evidence, session, row, args, replay_items)
        if artifact is None:
            return None
        data = evidence.read_bytes(session.task_id, row['artifact_ref'])
        expected_bytes = manifest_item['bytes']
        expected_sha256 = manifest_item['sha256']
        if expected_bytes is None or expected_sha256 is None:
            return None
        if len(data) != expected_bytes or hashlib.sha256(data).hexdigest() != expected_sha256:
            return None
        artifacts.append(artifact)
    with store.transaction() as transaction:
        blocked = execution_block_reason(transaction, session.task_id)
    return {'status': 'cancelled' if blocked else 'succeeded', 'staging_status': 'staged',
            'artifact_refs': [row['artifact_ref'] for row in artifacts], 'artifacts': artifacts,
            'path_versions': staged_path_versions(store, session, [row['relative_path'] for row in artifacts]),
            'count': len(artifacts), 'bytes': sum(row['bytes'] for row in artifacts),
            'logical_delivery_id': logical_identity(session), 'replayed': True, 'simulation': True}


def _replayed_artifact(evidence, session, row, args, expected):
    if (row.get('status') != 'staged' or row['session_id'] != session.session_id
            or row['work_order_id'] != session.work_order_id
            or row['logical_delivery_id'] != logical_identity(session)):
        return None
    submission = row['submission']
    if expected:
        index = row.get('batch_index')
        expected_item = expected[index] if index is not None and index < len(expected) else {}
        source_request = row.get('source_request', {})
        if (index is None or not expected_item
                or row.get('batch_source') != args['source']
                or source_request.get('kind') != 'lab_file'
                or source_request.get('source_ref') != args['source'].get('source_ref')
                or source_request.get('path') != expected_item.get('path')
                or submission.get('relative_path') != expected_item.get('relative_path')
                or submission.get('media_type') != expected_item.get('media_type')
                or submission.get('evidence_refs') != args['evidence_refs']):
            return None
    data = evidence.read_bytes(session.task_id, row['artifact_ref'])
    return {'artifact_ref': row['artifact_ref'],
            'relative_path': submission['relative_path'],
            'media_type': submission['media_type'],
            'bytes': len(data), **stored_digest(row),
            **({'binary': True} if submission.get('binary') else {})}


def staged_submissions(store, evidence, session, references):
    if not isinstance(references, (list, tuple)) or not all(isinstance(r, str) for r in references):
        raise ValueError('Delivery artifact_refs must be an array of staging IDs.')
    if len(set(references)) != len(references):
        raise ValueError('Delivery artifact_refs must not repeat a staging ID.')
    rows = {row['artifact_ref']: row for _, row, _ in
            store._repo.list_collection(STAGING, task_id=session.task_id, work_order_id=session.work_order_id)}
    selected = []
    selected_paths = set()
    for reference in references:
        row = rows.get(reference)
        if (not row or row['status'] != 'staged' or row['work_order_id'] != session.work_order_id
                or row['logical_delivery_id'] != logical_identity(session)):
            raise ValueError(f'Artifact {reference} is not staged for this author and logical delivery.')
        submission = row['submission']
        relative_path = submission['relative_path']
        if relative_path in selected_paths:
            # Reject before loading any file bytes on the host.
            raise ValueError('Delivery artifact paths must be unique.')
        selected_paths.add(relative_path)
        selected.append((reference, row, submission))
    output = []
    for reference, row, submission in selected:
        if evidence.exists(session.task_id, reference):
            data = evidence.read_bytes(session.task_id, reference)
        elif isinstance(submission.get('content'), str):
            data = submission['content'].encode('utf-8')
        else:
            data = evidence.read_bytes(session.task_id, reference)
        base = {
            'relative_path': submission['relative_path'],
            'media_type': submission['media_type'],
            'evidence_refs': [
                normalize_reference_id(ref, evidence=evidence, task_id=session.task_id)
                if isinstance(ref, str) else ref
                for ref in submission['evidence_refs']
            ],
        }
        if submission.get('binary'):
            output.append(base | {'content_bytes': data, '_receipt_metadata': stored_digest(row)})
        else:
            output.append(base | {'content': data.decode('utf-8'),
                                  '_receipt_metadata': stored_digest(row)})
    return output


def _batch_key(session_id, call_id, index):
    return f'{session_id}/batch:{call_id}:{index}'


def _is_text_media(media_type):
    media = (media_type or '').split(';', 1)[0].strip().lower()
    return (media == 'application/json' or media.endswith('+json') or media.startswith('text/')
            or media in ('application/xml',))


def _authorize(store, session):
    current = store.load_session(session.session_id).record
    work = store.load_work_order(session.work_order_id).record
    if (execution_block_reason(store, session.task_id) or current.status != statuses.SESSION_RUNNING
            or current.task_id != session.task_id or current.work_order_id != session.work_order_id
            or not can_stage_artifacts(store, work, current)):
        raise ValueError('Artifact staging is outside the current author session.')


def _is_substantive_finalization_session(store, session) -> bool:
    if not getattr(session, 'repair_of_session_id', None):
        return False
    loaded = store._repo.load('delivery_formats', session.logical_delivery_id)
    return bool(loaded and isinstance(loaded[0], dict) and loaded[0].get('mode') == 'substantive_finalization')


def can_stage_artifacts(store, work, session):
    is_substantive = _is_substantive_finalization_session(store, session)
    if (work is None or session.delivery_contract_version < 2 or session.role != 'expert'
            or (session.repair_of_session_id and not is_substantive)
            or work.exit_review_for or work.expert_id == 'conductor'
            or work.research_stage.endswith(':challenge')):
        return False
    return not any(row.get('kind') == 'goal_verification_requested'
                   and row.get('work_order_id') == work.work_order_id
                   for row in store.list_events(work.task_id, kinds=('goal_verification_requested',)))
