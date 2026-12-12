"""Validate preparation inputs once, against this task's original host observations."""

import json
from pathlib import PurePosixPath

from plumb.contracts.lab import LabAuthorization
from plumb.contracts.prerequisite import COLLECTION, DIAGNOSTICS, PHASE, validate_request
from plumb.contracts.deployment_policy import lead_managed, policy_for
from plumb.contracts.preparation_evidence import PreparationEvidenceError
from plumb.kernel.artifact_validation import artifact_content_problem
from plumb.kernel import statuses
from plumb.kernel.execution import execution_block_reason
from plumb.kernel.review_scope import assigned_evidence_review
from plumb.kernel.work_dependencies import accepted_dependency
from plumb.persistence.environment_state import host_observations
from plumb.workflow.prerequisites import current, source_revision

SOURCE_IDENTITY_FIELDS = ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns')


def admit(store, evidence, task_id, work, spec):
    if reason := execution_block_reason(store, task_id):
        raise ValueError(reason)
    adaptive = lead_managed({'deployment_policy': policy_for(store, task_id)})
    if (work.task_id != task_id or work.operation not in ('read', 'research')
            or assigned_evidence_review(store, work)
            or work.research_stage == PHASE):
        raise ValueError('This role cannot request remote prerequisites or expand its assigned actions.')
    row = store._repo.load('lab_authorizations', task_id)
    if row is None:
        raise ValueError('Prerequisites require an authorized dedicated node.')
    grant = LabAuthorization.from_dict(row[0])
    if not grant.allow_setup:
        raise ValueError('unauthorized: fixed diagnostics write bounded private receipts and require setup authorization.')
    normalized = validate_request(spec, work)
    observations = host_observations(store, task_id)
    derived = derived_sources(store, task_id)
    _require_sources(evidence, task_id, normalized['source_refs'], observations, derived)
    historical_diagnostic = adaptive and normalized['action_kind'] in DIAGNOSTICS
    if not historical_diagnostic and any(
            ref in observations and observations[ref].get('environment_generation', -1) < source_revision(store, task_id)
            for ref in normalized['source_refs']):
        raise ValueError('Prerequisite inputs are stale; observe the changed source first.')
    parameters, kind = normalized['parameters'], normalized['action_kind']
    if kind not in DIAGNOSTICS:
        selected = [derived[ref] for ref in normalized['source_refs'] if ref in derived]
        exact = [observations[ref] for ref in normalized['source_refs'] if ref in observations]
        if is_session_handoff(parameters['path'], grant):
            # Even if an unexpected derived row names this path, a task-local extractor
            # archive or v2 materialized tree may only be consumed through its accepted handoff contract.
            handoff_root = require_accepted_extract_handoff(
                store, evidence, work, grant, parameters['path'], exact)
            normalized['authorized_task_source'] = True
            if handoff_root:
                normalized['authorized_handoff_root'] = handoff_root
        if not any(parameters['path'] == item['path'] for item in selected):
            validate_source(parameters['path'], grant, exact,
                            authorized_handoff_root=normalized.get('authorized_handoff_root'))
        if identity := observed_material_identity(parameters['path'], exact):
            normalized['source_identity'] = identity
    return normalized, grant


def _require_sources(evidence, task_id, refs, observations, derived):
    missing = [ref for ref in refs if ref not in observations and ref not in derived
               or not evidence.exists(task_id, ref)]
    if missing:
        raise PreparationEvidenceError(
            'Prerequisites must cite successful original host observations from this task.',
            code='prerequisite_source_missing', action='observe_remote_source', invalid_refs=missing,
            message='引用本任务成功的 host_observation_id 或当前有效的派生材料证据；失败回执、其他任务或虚构 ID 不适用。')
    invalid = [ref for ref in refs if ref in observations and observations[ref]['name'] not in
               ('plumb_lab_read', 'plumb_lab_material', 'plumb_lab_inspect', 'plumb_docs_read')]
    if invalid:
        raise PreparationEvidenceError(
            'Session reads and model checkpoints do not establish remote preparation inputs.',
            code='prerequisite_source_type', action='observe_remote_source', invalid_refs=invalid,
            message='会话方法文档只说明如何工作；source_refs 需实际 lab_read/material/inspect '
                    '或 docs_read 的宿主回执。先观察请求所指的远程材料，不要换造引用 ID。')


def derived_sources(store, task_id):
    return {fact['evidence_id']: fact for _, row, _ in store._repo.list_collection(COLLECTION, task_id=task_id)
            if row['status'] == 'satisfied' and current(store, row)
            for fact in row['capabilities'] if fact.get('derived') and fact.get('evidence_id')}


def validate_source(path, grant, observations, *, authorized_handoff_root=None):
    roots = authorized_roots(grant)
    task_local_handoff = is_session_handoff(path, grant)
    if (not task_local_handoff
            and not any(PurePosixPath(path).is_relative_to(root) for root in roots)):
        raise ValueError('Preparation source is outside the authorized target roots.')
    exact = exact_observed_paths(observations)
    if task_local_handoff:
        if authorized_handoff_root:
            if not _v2_handoff_path_observed(path, authorized_handoff_root, observations):
                raise ValueError('Task-local handoff material must be observed under the accepted extracted_root_abs.')
            return
        # Directory-listing entries do not authorize a legacy v1 task-local archive handoff.
        # The archive itself must have been directly observed by this task.
        if path not in exact:
            raise ValueError('Task-local handoff material must be an exact observed path.')
    elif path not in observed_paths(observations):
        raise ValueError('Preparation source must be an exact observed path, not a guessed filename.')


def _v2_handoff_path_observed(path, tree_root, observations):
    discovered = observed_paths(observations)
    if path in discovered or tree_root in discovered:
        return True
    target = PurePosixPath(path)
    root = PurePosixPath(tree_root)
    if not (target == root or target.is_relative_to(root)):
        return False
    for obs_path in discovered:
        candidate = PurePosixPath(obs_path)
        if candidate == target or (candidate.is_relative_to(root) and target.is_relative_to(candidate)):
            return True
    return False


def observed_paths(observations):
    discovered = set()
    for row in observations:
        base = row['arguments'].get('path')
        if not base:
            continue
        discovered.add(base)
        for entry in row['result'].get('inspection', {}).get('entries', []):
            name = entry.get('name')
            if name:
                discovered.add(str(PurePosixPath(base) / name))
    return discovered


def exact_observed_paths(observations):
    return {row['arguments']['path'] for row in observations if row['arguments'].get('path')}


def observed_material_identity(path, observations):
    for row in observations:
        if row['arguments'].get('path') != path:
            continue
        material = row['result'].get('material', {})
        identity = material.get('source_identity')
        if (isinstance(identity, dict) and all(type(identity.get(key)) is int
                                                for key in SOURCE_IDENTITY_FIELDS)
                and material.get('bytes') == identity['st_size']):
            return {key: identity[key] for key in SOURCE_IDENTITY_FIELDS}
    return None


def require_accepted_extract_handoff(store, evidence, work, grant, path, observations):
    candidates = []
    # A consumer may reach an accepted extraction archive or v2 materialized tree through material
    # inputs even when the Lead dispatched it before the extractor work order was created.
    for stored in store.list_work_orders(work.task_id):
        source = stored.record
        if source.work_order_id == work.work_order_id or source.expert_id != 'extractor':
            continue
        delivery = accepted_dependency(store, work.task_id, source.work_order_id,
                                        consumer_acceptance_scope=work.acceptance_scope)
        if delivery is None:
            continue
        candidates.append((source, delivery))

    if v2_root := _matching_accepted_v2_tree_handoff(store, evidence, work, grant, path, candidates):
        if not _v2_handoff_path_observed(path, v2_root, observations):
            raise ValueError('Task-local handoff material must be observed under the accepted extracted_root_abs.')
        return v2_root

    identity = observed_material_identity(path, observations)
    if identity is None:
        raise ValueError('Task-local handoff requires a successful indexed material observation with file identity.')
    if not _matching_accepted_handoff(store, evidence, work, grant, path,
                                      identity['st_size'], candidates):
        raise ValueError('Task-local handoff has no matching accepted extraction_location receipt.')
    return None


def _matching_accepted_v2_tree_handoff(store, evidence, work, grant, path, candidates):
    target = PurePosixPath(path)
    for source, delivery in candidates:
        for artifact in delivery.get('artifacts', []):
            if artifact.get('relative_path') != 'extraction_location.json':
                continue
            artifact_ref = artifact.get('artifact_ref')
            if not artifact_ref or not evidence.exists(work.task_id, artifact_ref):
                continue
            content = evidence.read_bytes(work.task_id, artifact_ref)
            document = json.loads(content.decode('utf-8'))
            if problem := artifact_content_problem('extraction_location.json', json.dumps(document), {}):
                raise ValueError('Accepted extraction_location receipt is malformed: ' + problem)
            tree_root = document.get('extracted_root_abs')
            if not isinstance(tree_root, str) or not tree_root.strip():
                continue
            tree_root = tree_root.strip()
            root_pos = PurePosixPath(tree_root)
            if not (target == root_pos or target.is_relative_to(root_pos)):
                continue
            if (document.get('reuse_of_delivery_id')
                    and not _declared_v2_tree_is_authorized(store, evidence, source, tree_root, document)):
                continue
            if _archive_session_is_authorized(store, source, grant, tree_root):
                return tree_root
    return None


def _declared_v2_tree_is_authorized(store, evidence, source, tree_root, document):
    reuse = document.get('reuse_of_delivery_id')
    if not isinstance(reuse, str) or not reuse.strip():
        return False
    ancestor_ids = _replacement_ancestry(store, source)
    historical = None
    for ancestor_id in sorted(ancestor_ids):
        historical = next((row for row in store.list_deliveries_for_work_order(ancestor_id)
                           if row.get('delivery_id') == reuse
                           and row.get('disposition') == 'accepted'), None)
        if historical is not None:
            break
    if historical is None:
        return False
    for artifact in historical.get('artifacts', []):
        if artifact.get('relative_path') != 'extraction_location.json':
            continue
        if not artifact.get('artifact_ref') or not evidence.exists(source.task_id, artifact['artifact_ref']):
            continue
        historical_document = json.loads(evidence.read_bytes(
            source.task_id, artifact['artifact_ref']).decode('utf-8'))
        if historical_document.get('extracted_root_abs') == tree_root:
            return True
    return False


def _matching_accepted_handoff(store, evidence, work, grant, path, archive_bytes, candidates):
    # Pointer, declared producer and accepted lineage must describe the same bytes.  A repaired
    # delivery may point at a mapped current-output archive or explicitly reuse a historical
    # archive; it may not quietly borrow a path from an unrelated session.
    for source, delivery in candidates:
        if not _candidate_names_archive(store, evidence, work, source, delivery, path, archive_bytes):
            continue
        if _archive_session_is_authorized(store, source, grant, path):
            return True
    return False


def _candidate_names_archive(store, evidence, work, source, delivery, path, archive_bytes):
    for artifact in delivery.get('artifacts', []):
        if artifact.get('relative_path') != 'extraction_location.json':
            continue
        artifact_ref = artifact.get('artifact_ref')
        if not artifact_ref or not evidence.exists(work.task_id, artifact_ref):
            continue
        content = evidence.read_bytes(work.task_id, artifact_ref)
        document = json.loads(content.decode('utf-8'))
        if problem := artifact_content_problem('extraction_location.json', json.dumps(document), {}):
            raise ValueError('Accepted extraction_location receipt is malformed: ' + problem)
        if 'archive_path' not in document:
            continue
        if (document.get('reuse_of_delivery_id')
                and not _declared_archive_is_authorized(store, evidence, source, path, document)):
            continue
        if document.get('archive_path') == path and document.get('archive_bytes') == archive_bytes:
            return True
    return False


def _declared_archive_is_authorized(store, evidence, source, path, document):
    """Require explicit, connected lineage when an archive bytes file is reused.

    Path fragments never establish identity.  A historical path is admissible only when the
    accepted pointer declares its actual producer and accepted source delivery.  The new
    accepted delivery still bears the completeness/exclusion review; reuse never inherits the
    prior acceptance as a shortcut for this delivery's conclusions.
    """
    producer = document.get('producer_session_id')
    reuse = document.get('reuse_of_delivery_id')
    receipt = document.get('archive_receipt_ref')
    if not isinstance(receipt, str) or not receipt.strip():
        return False
    if not isinstance(producer, str) or not producer.strip():
        return False
    if not isinstance(reuse, str) or not reuse.strip():
        return False
    if receipt not in document.get('evidence_refs', ()):
        return False
    ancestor_ids = _replacement_ancestry(store, source)
    historical = None
    for ancestor_id in sorted(ancestor_ids):
        historical = next((row for row in store.list_deliveries_for_work_order(ancestor_id)
                            if row.get('delivery_id') == reuse
                            and row.get('disposition') == 'accepted'), None)
        if historical is not None:
            break
    if historical is None:
        return False
    for artifact in historical.get('artifacts', []):
        if artifact.get('relative_path') != 'extraction_location.json':
            continue
        if not artifact.get('artifact_ref') or not evidence.exists(source.task_id, artifact['artifact_ref']):
            continue
        historical_document = json.loads(evidence.read_bytes(
            source.task_id, artifact['artifact_ref']).decode('utf-8'))
        if (historical_document.get('archive_path') == path
                and historical_document.get('archive_bytes') == document.get('archive_bytes')):
            return True
    return False


def _archive_session_is_authorized(store, source, grant, path):
    session_id = session_id_for_handoff(path, grant)
    stored = store.load_session(session_id)
    if stored is None:
        return False
    session = stored.record
    # A format-repair session is a submission repair, not an author session. It cannot
    # become an extraction material owner even when it references the same work order.
    if (session.task_id != source.task_id or session.repair_of_session_id
            or session.role != 'expert' or session.status not in (statuses.SESSION_FINISHED, statuses.SESSION_BLOCKED)):
        return False
    loaded = store.load_work_order(session.work_order_id)
    if (loaded is None or loaded.record.task_id != source.task_id
            or loaded.record.expert_id != 'extractor'):
        return False
    return loaded.record.work_order_id in _replacement_ancestry(store, source)


def _replacement_ancestry(store, work):
    rows, identifier = [work], work.replacement_of
    while identifier and identifier not in {item.work_order_id for item in rows}:
        loaded = store.load_work_order(identifier)
        if loaded is None or loaded.record.task_id != work.task_id:
            break
        rows.append(loaded.record)
        identifier = loaded.record.replacement_of
    return {item.work_order_id for item in rows}


def session_id_for_handoff(path, grant):
    value, root = PurePosixPath(path), PurePosixPath(grant.workdir)
    if not value.is_relative_to(root):
        return ''
    relative = value.relative_to(root).parts
    return relative[1] if len(relative) >= 3 and relative[0] == 'sessions' else ''


def is_session_handoff(path, grant):
    # Extractor places handoff material only in its own session output directory. Do not
    # authorize the task work directory, another session, or any broader host directory.
    value, root = PurePosixPath(path), PurePosixPath(grant.workdir)
    if not value.is_relative_to(root):
        return False
    relative = value.relative_to(root).parts
    return (len(relative) >= 3 and relative[0] == 'sessions'
            and relative[1] not in ('', '.', '..') and relative[2] == 'out')


def authorized_roots(grant):
    """Return the narrowest target scope available for this dedicated node.

    Explicit task paths are strongest. Product dirs are the legacy product surface. When a
    debug/preparation task has no explicit path scope, the dedicated node's remote root --
    not the host filesystem root -- is the safe fallback. This keeps admin-installed fixed
    tools outside the target-supplied-file test while still leaving unrelated host paths
    outside the preparation source root.
    """
    roots = tuple(str(path) for path in (grant.node.get('product_dir'),
                                          grant.node.get('remote_root')) if path)
    return grant.remote_paths or roots or ('/',)

def source_scope(spec):
    parameters = spec['parameters']
    return [parameters['path']] if 'path' in parameters else parameters.get('paths', [])


def source_root(grant, spec, observations=None, *, task_source_authorized=False):
    path = spec['parameters'].get('path')
    roots = authorized_roots(grant)
    generated = str(PurePosixPath(grant.workdir) / 'prerequisites')
    if path and PurePosixPath(path).is_relative_to(generated):
        return generated
    if path and is_session_handoff(path, grant):
        if task_source_authorized and spec.get('authorized_handoff_root'):
            return spec['authorized_handoff_root']
        # A preparation has already admitted this exact observed archive. Treat only that
        # file as its own root, so a request cannot read an adjacent session artifact.
        if (task_source_authorized and observations is not None
                and path in exact_observed_paths(observations)):
            return path
    return next((root for root in roots if path and PurePosixPath(path).is_relative_to(root)), roots[0])
