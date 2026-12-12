"""Explicit upstream work releases only accepted submissions, never unfinished drafts."""

from dataclasses import replace

from plumb.contracts.prerequisite import COLLECTION as PREREQUISITES
from plumb.kernel import statuses

FORBIDDEN_ANALYSIS = frozenset({'read_source_expert_narrative_body', 'read_prior_review_body'})


def proposal_dependency_problem(store, task_id, proposal, *, immutable_inputs=False):
    if not proposal.depends_on:
        return ''
    if immutable_inputs:
        return 'Fixed artifact research cannot expand its assigned inputs through depends_on.'
    return dependency_problem(store, task_id, proposal.work_order_id, proposal.depends_on)


def dependency_problem(store, task_id, work_order_id, depends_on):
    if not depends_on:
        return ''
    if len(set(depends_on)) != len(depends_on):
        return 'depends_on must contain distinct upstream work_order_id values.'
    preparation = _preparation_edges(store, task_id)
    for identifier in depends_on:
        if identifier == work_order_id:
            return 'A work order cannot depend on itself.'
        source = store.load_work_order(identifier)
        if source is None or source.record.task_id != task_id:
            return 'depends_on must identify already existing work in this Task.'
        if source.record.exit_review_for:
            return 'Depend on the original research work, not its internal audit work order.'
        if _reaches(store, identifier, work_order_id, preparation):
            return 'Material dependencies cannot form a cycle between work orders.'
    return ''


def _preparation_edges(store, task_id):
    edges = {}
    for _, row, _ in store._repo.list_collection(PREREQUISITES, task_id=task_id):
        if row.get('superseded_by') or not row['producer_work_order_id']:
            continue
        # Even a failed fixed action belongs to its consumer. Its helper cannot
        # hand the same dependency back; terminal status does not mean it is running.
        edges.setdefault(row['consumer_work_order_id'], set()).add(row['producer_work_order_id'])
    return edges


def _reaches(store, start, destination, preparation):
    pending, visited = [start], set()
    while pending:
        identifier = pending.pop()
        if identifier == destination:
            return True
        if identifier in visited:
            continue
        visited.add(identifier)
        source = store.load_work_order(identifier)
        pending.extend(source.record.depends_on)
        pending.extend(preparation.get(identifier, ()))
    return False


def accepted_dependency(store, task_id, identifier, consumer_acceptance_scope='research'):
    source = store.load_work_order(identifier)
    if source is None or source.record.task_id != task_id or source.record.status != statuses.COMPLETED:
        return None
    deliveries = store.list_deliveries_for_work_order(identifier)
    if not deliveries:
        return None
    latest = deliveries[-1]
    if latest['disposition'] != 'accepted' or latest.get('attempt', source.record.attempts) != source.record.attempts:
        return None
    # A repair is accepted only for its bounded repair target, never as proof that the source
    # research reached its full ordinary-research acceptance.  Repair chains may depend on one
    # another; ordinary research consumers must name an ordinary-research source.
    if consumer_acceptance_scope == 'delivery_repair':
        allowed = ('research', 'delivery_repair')
    else:
        allowed = ('research',)
    if source.record.acceptance_scope not in allowed:
        return None
    return latest


def dependency_block_reason(store, work):
    for identifier in work.depends_on:
        source = store.load_work_order(identifier).record
        delivery = accepted_dependency(store, work.task_id, identifier,
                                         consumer_acceptance_scope=work.acceptance_scope)
        if source.status in (statuses.BLOCKED, statuses.CANCELLED):
            return f'上游工单 {identifier} 已{source.status}，材料依赖未解决，需要 Lead 处理。'
        if delivery is None:
            return '等待上游工单完成独立验收并发布交付：' + identifier
        request = next((row for row in work.material_dependencies if row['work_order_id'] == identifier), None)
        if request and not material_files(delivery, request):
            names = ', '.join(request['artifact_paths']) or '至少一份已接纳制品'
            return f'上游工单 {identifier} 已完成但缺少所需材料：{names}；需要 Lead 处理。'
    return ''


def material_files(delivery, request):
    artifacts = delivery.get('artifacts', [])
    paths = set(request['artifact_paths'])
    if paths and not paths.issubset({row['relative_path'] for row in artifacts}):
        return ()
    return tuple(row for row in artifacts if not paths or row['relative_path'] in paths)


def receives_dependency_inputs(work):
    return not (work.parent_delivery or work.expert_id.startswith('review_')
                or FORBIDDEN_ANALYSIS.intersection(work.expert_forbidden))


def material_requests_allowed(work, store=None):
    from plumb.kernel.review_scope import assigned_evidence_review

    if (work.exit_review_for or not receives_dependency_inputs(work)
            or (work.research_stage and not work.research_stage.startswith('lab:'))):
        return False
    return store is None or not assigned_evidence_review(store, work)


def bind_dependency_inputs(store, work):
    if not work.depends_on:
        return work
    if not receives_dependency_inputs(work):
        return replace(work, dependency_inputs=())
    references = []
    for identifier in work.depends_on:
        delivery = accepted_dependency(store, work.task_id, identifier,
                                       consumer_acceptance_scope=work.acceptance_scope)
        artifacts = delivery.get('artifacts', [])
        request = next((row for row in work.material_dependencies if row['work_order_id'] == identifier), None)
        if request:
            artifacts = material_files(delivery, request)
        references.extend(row['artifact_ref'] for row in artifacts)
        if artifacts:
            references.append(f"{delivery['session_id']}-artifact-manifest")
    return replace(work, dependency_inputs=tuple(dict.fromkeys(references)))


def material_dependency_candidates(store, work):
    if not material_requests_allowed(work, store):
        return ()
    candidates = []
    for stored in store.list_work_orders(work.task_id):
        source = stored.record
        if source.work_order_id == work.work_order_id or source.exit_review_for:
            continue
        delivery = accepted_dependency(store, work.task_id, source.work_order_id,
            consumer_acceptance_scope=work.acceptance_scope)
        candidates.append({'work_order_id': source.work_order_id, 'expert_id': source.expert_id,
            'status': source.status, 'goal': source.goal,
            'declared_artifact_paths': source.artifact_contract.get('required_paths', []),
            'accepted_artifact_paths': [row['relative_path'] for row in delivery.get('artifacts', [])]
                                      if delivery else []})
    return tuple(candidates)
