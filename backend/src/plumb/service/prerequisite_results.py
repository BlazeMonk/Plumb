"""Publish only fixed-operation facts and immutable derived bytes, never a research verdict."""

import json
from pathlib import PurePosixPath

from plumb.contracts.prerequisite import DIAGNOSTICS, REPRESENTATIONS


def capture_result(evidence, request, result):
    if not result.get('cleanup_confirmed'):
        return {'status': 'cleanup_pending', 'blocker_code': 'cleanup_pending',
                'resume_condition': '核实原操作结果及进程清理；不得重放未知操作。'}
    if _is_local_dependency_failure(result):
        return {'status': 'blocked', 'blocker_code': 'runtime_dependency_missing',
                'cleanup_confirmed': True, 'target_submitted': False,
                'submission_stage': 'local_dependency_check', 'error_code': 'runtime_dependency_missing',
                'missing_dependency': result['missing_dependency'],
                'result_refs': result.get('evidence_ids', []),
                'resume_condition': ('缺失本地可选依赖 '
                                     f"{result['missing_dependency']}；依赖可用后保持原请求身份并显式替换请求。"
                                     '禁止猜原远程结果。')}
    body = result.get('preparation')
    if result.get('status') != 'succeeded' or not isinstance(body, dict):
        code = 'preparation_failed' if result.get('exit_code') is not None else 'operation_result_unknown'
        return {'status': 'blocked', 'blocker_code': result.get('blocker_code') or code,
                'resume_condition': result.get('error') or '取得原固定操作的完整结构化结果后显式重建请求。'}
    if body.get('action_kind') != request['action_kind']:
        return {'status': 'blocked', 'blocker_code': 'operation_result_mismatch',
                'resume_condition': '核对原操作回执；不能采用其他动作的输出。'}
    identifier = request['shared_operation_id'] + '-prerequisite'
    receipt = {'request_id': request['request_id'], 'source_refs': request['source_refs'],
               'source_scope': request['source_scope'], 'result': body,
               'lab_receipt_refs': result.get('evidence_ids', []), 'research_accepted': False}
    if evidence.exists(request['task_id'], identifier):
        original = json.loads(evidence.read_bytes(request['task_id'], identifier))
        if original['result'] != body:
            raise ValueError('Original fixed-operation result changed; preserve it and inspect the node.')
    else:
        evidence.put(request['task_id'], identifier, json.dumps(receipt, ensure_ascii=False).encode(),
                     kind='prerequisite_receipt')
    if body.get('status') != 'succeeded':
        return {'status': 'blocked', 'blocker_code': body.get('blocker_code', 'preparation_failed'),
                'result_refs': [identifier], 'resume_condition': body.get('error', '修复已记录的前置失败。')}
    try:
        refs, capabilities = _materials(evidence, request, body)
    except ValueError as error:
        return {'status': 'blocked', 'blocker_code': 'output_unreadable', 'result_refs': [identifier],
                'resume_condition': str(error)}
    settled = {'status': 'satisfied', 'blocker_code': '', 'result_refs': [identifier, *refs],
               'node_instance_id': body.get('node_instance_id'),
               'capabilities': capabilities, 'output_material_generation': request['input_material_generation'],
               'resume_condition': '阶段事实已取得；继续原分析及完整准出。'}
    if not isinstance(request.get('source_identity'), dict):
        body_identity = body.get('source_identity')
        if (isinstance(body_identity, dict)
                and all(type(body_identity.get(key)) is int
                        for key in ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns'))):
            settled['source_identity'] = {
                key: body_identity[key]
                for key in ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns')
            }
    return settled


def _is_local_dependency_failure(result):
    return (result.get('error_code') == 'runtime_dependency_missing'
            and result.get('target_submitted') is False
            and result.get('submission_stage') == 'local_dependency_check'
            and isinstance(result.get('missing_dependency'), str)
            and bool(result['missing_dependency']))


def _materials(evidence, request, body):
    representation = REPRESENTATIONS.get(request['action_kind'], 'observation')
    # cfr_batch returns compact JSON tool evidence plus decompiled directory trees.
    # The bounded receipt files are not themselves source text; source capability is
    # emitted below for each real completed output root recorded in the manifest.
    if request['action_kind'] == 'cfr_batch':
        representation = 'files'
    if request['action_kind'] in DIAGNOSTICS:
        return [], [{'source_scope': scope, 'representation': representation,
                     'coverage': request['source_scope'], 'point_in_time': True}
                    for scope in request['source_scope'] or ['/']]
    files = body.get('files', [])
    if not files:
        raise ValueError('Successful material operation has no actual output files.')
    refs, capabilities = [], []
    for index, item in enumerate(files):
        text = item.get('text')
        readable = isinstance(text, str) and '\x00' not in text
        if not readable and representation != 'files':
            continue
        identifier = f"{request['shared_operation_id']}-derived-{index + 1}"
        payload = text.encode('utf-8') if readable else _remote_reference(item, request)
        evidence.put(request['task_id'], identifier, payload, kind='derived_material')
        refs.append(identifier)
        coverage = [item.get('source_member') or item['name']]
        if len(files) == 1:
            coverage = list(dict.fromkeys([*coverage, *body.get('coverage', [])]))
        capabilities.append({'source_scope': request['source_scope'][0], 'representation': representation,
                             'coverage': coverage,
                             'path': item['path'], 'evidence_id': identifier, 'readable_text': readable,
                             'derived': True, 'complete_file': True, 'semantic_equivalence_verified': False})
        if representation == 'files' and readable and PurePosixPath(item['name']).suffix in ('.java', '.py', '.js', '.ts', '.c', '.h'):
            capabilities.append({**capabilities[-1], 'representation': 'source_text'})
    if request['action_kind'] == 'cfr_batch':
        source_caps, source_refs = cfr_batch_source_capabilities(
            evidence, request, files, refs)
        capabilities.extend(source_caps)
        refs.extend(source_refs)
    if not refs:
        raise ValueError('Fixed conversion produced no usable file; requested capability remains missing.')
    return refs, capabilities


def cfr_batch_source_capabilities(evidence, request, files, manifest_evidence_ids):
    """Publish one independently addressable capability per real CFR output tree.

    The JSON manifest is tool metadata, never a source file. A directory fact keeps
    ``complete_file`` false because it is not a single claimed file; instead it carries
    a separate directory-output contract. Sharded roots are partial source scopes, and
    their coverage names only that shard. Such a shard cannot satisfy an entire parent
    carrier requirement.
    """
    pairs = list(zip(files, manifest_evidence_ids))
    manifest_pair = next(((item, ref) for item, ref in pairs
                          if isinstance(item.get('text'), str)
                          and item.get('name') == 'cfr_batch_manifest.json'), None)
    if not manifest_pair:
        return [], []
    item, manifest_ref = manifest_pair
    try:
        manifest = json.loads(item['text'])
    except ValueError:
        return [], []
    if not isinstance(manifest, dict):
        return [], []

    facts, refs = [], []
    emitted = 0
    for row in manifest.get('rows', []):
        if not isinstance(row, dict):
            continue
        parent = row.get('member') if isinstance(row.get('member'), str) else ''
        for shard in row.get('shards') or []:
            if (not isinstance(shard, dict) or shard.get('status') != 'completed'
                    or type(shard.get('java_files')) is not int or shard['java_files'] <= 0):
                continue
            root = shard.get('output_root')
            if not isinstance(root, str) or not PurePosixPath(root).is_absolute():
                continue
            emitted += 1
            patch = shard.get('member', '')
            original = shard.get('original_member') or parent
            source_refs = [patch] if patch and patch != parent else ([parent] if parent else [])
            partial = bool(source_refs and source_refs[0] != parent)
            identifier = f"{request['shared_operation_id']}-source-root-{emitted}"
            descriptor = {
                'version': 1, 'derived_directory': True, 'source_scope': root,
                'path': root, 'source_member': parent, 'shard_member': patch,
                'original_member': original, 'java_files': shard['java_files'],
                'manifest_evidence_id': manifest_ref,
                'operation_output_verified': True, 'complete_directory': False,
                'read_action': {'tool': 'plumb_lab_inspect', 'arguments': {'path': root},
                                 'next_action': 'inspect the directory, then plumb_lab_read each concrete source-file path'},
            }
            evidence.put(request['task_id'], identifier,
                         json.dumps(descriptor, ensure_ascii=False).encode(),
                         kind='derived_material')
            refs.append(identifier)
            facts.append({
                'source_scope': root, 'representation': 'source_text',
                'coverage': source_refs, 'path': root, 'evidence_id': identifier,
                'derived': True, 'complete_file': False, 'readable_text': False,
                'content_observed': False,
                'restoration_output_root': True, 'operation_output_verified': True,
                'complete_directory': False, 'partial_source_scope': partial,
                'shard_member': patch, 'source_member': original,
                'semantic_equivalence_verified': False,
            })
    return facts, refs



def _remote_reference(item, request):
    reference = {'derived_binary': True, 'path': item['path'], 'bytes': item['bytes'],
                 'source_refs': request['source_refs'], 'source_member': item['name'],
                 'read_action': {'tool': 'plumb_lab_inspect', 'arguments': {'path': item['path']}}}
    if item.get('storage') == 'remote':
        reference.pop('derived_binary')
        reference.update(storage='remote', content_type='unverified', read_action=item['read_action'])
    return json.dumps(reference).encode()
