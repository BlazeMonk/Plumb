"""Reuse completed node metadata within one task authorization and material generation."""

import json
from pathlib import Path, PurePosixPath
import shlex
import time

from plumb.service.lab import DEFAULT_LAB_EXECUTION_TIMEOUT_SECONDS
from plumb.service.lab_path_errors import path_error_details
from plumb.workflow.prerequisites import source_revision

COLLECTION = 'material_indexes'


def inspect_indexed(lab, grant, node, path, member, offset, index_id, *, scan_profile,
                     query=None, auto=False, read_member=False,
                     cancelled, on_output, context):
    generation = source_revision(lab.store, grant.task_id)
    key, index_path = resolve_index(lab, grant, path, index_id, generation)
    existing = _load_index_record(lab.store, key) if index_id is None else None
    reused = existing is not None
    result, body = _execute_index_request(
        lab, grant, node, path, member, offset, key, index_path,
        create=(index_id is None and not reused),
        scan_profile=scan_profile, query=query, auto=auto, read_member=read_member,
        cancelled=cancelled, on_output=on_output, context=context,
    )
    if (reused and index_id is None and body is not None and body.get('status') != 'succeeded'
            and ('Archive source changed' in (body.get('error') or '')
                 or body.get('blocker_code') == 'archive_index_unavailable')):
        _mark_index_stale(lab.store, key)
        key = lab.ids.mint('material-index')
        index_path = _index_path_for(grant, key)
        reused = False
        result, body = _execute_index_request(
            lab, grant, node, path, member, offset, key, index_path,
            create=True, scan_profile=scan_profile, query=query, auto=auto, read_member=read_member,
            cancelled=cancelled, on_output=on_output, context=context,
        )
    if body is None:
        if (auto and result.get('cleanup_confirmed') is True
                and result.get('status') != 'cancelled'):
            return None
        return result
    if auto and body.get('status') == 'unsupported_format':
        return None
    ephemeral = bool(body.pop('ephemeral_index', False))
    error_errno = body.pop('error_errno', None)
    result = {**result, **body}
    if error_errno is not None and result.get('status') == 'failed':
        result.update(path_error_details('material', {'path': path},
                                         OSError(error_errno, result.get('error') or '')))
    selection_failure = body.get('status') == 'failed' and body.get('code') in ('member_not_found', 'member_ambiguous')
    if body['status'] != 'succeeded' and not selection_failure:
        return result
    if selection_failure:
        result['exit_code'] = None
    with lab.store.transaction() as store:
        if lab._cancelled(grant.task_id, cancelled)() or source_revision(store, grant.task_id) != generation:
            material = {**body['material'], 'inspection_complete': False, 'inspection_status': 'superseded'}
            return {**result, 'status': 'failed', 'material': material,
                    'stdout': json.dumps(material, ensure_ascii=False),
                    'error': 'Task cancellation or material change superseded this index result.'}
        if index_id is None and not ephemeral and body.get('material', {}).get('inspection_complete') is True:
            now = time.time()
            record = {
                'task_id': grant.task_id,
                'path': path,
                'owner': grant.owner,
                'material_generation': generation,
                'index_path': index_path,
                'status': 'ready',
                'source_identity': body.get('material', {}).get('source_identity'),
                'scan_profile': scan_profile,
                'updated_at': now,
            }
            prior = store._repo.load(COLLECTION, key)
            if prior is None:
                store._repo.save(COLLECTION, key, {**record, 'created_at': now}, 0)
            else:
                store._repo.save(COLLECTION, key, {**prior[0], **record}, prior[1])
    if not ephemeral and (index_id is not None or body.get('material', {}).get('inspection_complete') is True):
        result['material']['index_id'] = key
    result['stdout'] = json.dumps(result['material'], ensure_ascii=False)
    return result


def _execute_index_request(lab, grant, node, path, member, offset, _key, index_path, *,
                           create, scan_profile, query=None, auto=False, read_member=False,
                           cancelled, on_output, context):
    request = {'path': path, 'member': member, 'offset': offset, 'create': create,
               'workspace_root': grant.workdir, 'index_path': index_path,
               'scan_profile': scan_profile}
    if query is not None:
        request['query'] = query
    if auto:
        request['auto'] = True
    if read_member:
        request['read_member'] = True
    script = Path(__file__).parents[1] / 'adapters' / 'archive_index_runner.py'
    command = shlex.join([node.python, '-c', script.read_text(), json.dumps(request)])
    result = lab._perform(grant, node, 'material_index', request,
        lambda transport, operation: transport.run(command, '/',
            receipt_path=lab._receipt_path(grant, context, operation),
            cancelled=lab._cancelled(grant.task_id, cancelled), on_output=on_output,
            execution_timeout_s=DEFAULT_LAB_EXECUTION_TIMEOUT_SECONDS),
        cancelled=cancelled, on_output=on_output, context=context)
    if result['status'] != 'succeeded' or not result.get('cleanup_confirmed'):
        return result, None
    try:
        body = json.loads(result['stdout'])
    except (ValueError, KeyError):
        return {**result, 'status': 'failed',
                'error': 'Archive index did not return a complete JSON receipt.'}, None
    return result, body


def resolve_index(lab, grant, path, index_id, generation, *, source_identity=None):
    if index_id is None:
        reused = _reusable_index(lab.store, grant, path, generation, source_identity=source_identity)
        if reused is not None:
            return reused
        key = lab.ids.mint('material-index')
        return key, _index_path_for(grant, key)
    if not isinstance(index_id, str):
        raise ValueError('index_id must identify a completed archive index.')
    loaded = lab.store._repo.load(COLLECTION, index_id)
    if not loaded:
        raise ValueError('Unknown archive index; use indexed=true without index_id to create one.')
    row = loaded[0]
    if not _index_row_valid(lab.store, grant, path, generation, row,
                            source_identity=source_identity, explicit=True):
        raise ValueError('Archive index source or task generation changed; create a fresh index.')
    return index_id, row['index_path']


def _index_path_for(grant, key):
    return str(PurePosixPath(grant.workdir) / 'material-indexes' / (key + '.sqlite'))


def _load_index_record(store, key):
    repo = getattr(store, '_repo', None)
    return repo.load(COLLECTION, key) if repo is not None else None


def _mark_index_stale(store, key):
    repo = getattr(store, '_repo', None)
    if repo is None:
        return
    with store.transaction() as tx:
        prior = tx._repo.load(COLLECTION, key)
        if prior is not None:
            tx._repo.save(COLLECTION, key, {**prior[0], 'status': 'stale'}, prior[1])


def _reusable_index(store, grant, path, generation, *, source_identity=None):
    repo = getattr(store, '_repo', None)
    if repo is None:
        return None
    rows = repo.list_collection(COLLECTION, task_id=grant.task_id)
    if not rows:
        return None
    ordered = sorted(
        rows,
        key=lambda item: (
            item[1].get('updated_at', item[1].get('created_at', 0)),
            _numeric_suffix(item[0]),
            item[0],
        ),
        reverse=True,
    )
    for item_key, row, _revision in ordered:
        if _index_row_valid(store, grant, path, generation, row,
                            source_identity=source_identity, explicit=False):
            return item_key, row['index_path']
    return None


def _index_row_valid(store, grant, path, generation, row, *, source_identity=None, explicit=False):
    row_path = row.get('path') or row.get('remote_path')
    if (row.get('task_id') != grant.task_id or row_path != path
            or row.get('owner', getattr(grant, 'owner', None)) != getattr(grant, 'owner', None)):
        return False
    if row.get('status', 'ready') != 'ready' or row.get('invalidated'):
        return False
    if not row.get('index_path'):
        return False
    row_identity = row.get('source_identity')
    if source_identity is not None:
        return row_identity == source_identity
    observed_identity = _latest_observed_source_identity(store, grant.task_id, path)
    if observed_identity is not None and row_identity is not None:
        return row_identity == observed_identity
    if explicit:
        return row.get('material_generation') == generation
    return row.get('material_generation', generation) == generation


def _latest_observed_source_identity(store, task_id, path):
    repo = getattr(store, '_repo', None)
    if repo is None:
        return None
    calls = repo.list_collection('host_tool_calls', task_id=task_id)
    latest_at = -1.0
    latest_identity = None
    for item_key, call, _revision in calls:
        if call.get('status') != 'finished':
            continue
        if (call.get('arguments') or {}).get('path') != path:
            continue
        result = call.get('result') or {}
        if result.get('status') not in ('succeeded', 'failed'):
            continue
        identity = (result.get('material') or {}).get('source_identity')
        if not isinstance(identity, dict):
            continue
        stamp = float(call.get('observed_at') or call.get('recorded_at') or _numeric_suffix(item_key))
        if stamp >= latest_at:
            latest_at = stamp
            latest_identity = identity
    return latest_identity


def _numeric_suffix(identifier):
    _, separator, suffix = str(identifier).rpartition('-')
    return int(suffix) if separator and suffix.isdigit() else 0
