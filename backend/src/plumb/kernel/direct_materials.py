"""Direct original access releases research, never a completed representation or conclusion."""

from pathlib import Path, PurePosixPath

from plumb.contracts.host_tools import grant_for
from plumb.kernel.research_contract import enabled


def target_source(task_id):
    return 'task-target:' + task_id


def direct_problem(store, task_id, requirement, targets):
    if not enabled(store, task_id):
        return 'Direct material requirements need the task-bound research execution contract.'
    if requirement['request_id'] or requirement['source_refs'] != [target_source(task_id)]:
        return (
            f'Direct access must bind this Task target with "request_id": "" and '
            f'"source_refs": [{target_source(task_id)!r}] (a report, preparation result, or invented '
            'request_id is not an original). If no material binding is needed, use material_requirements=[].'
        )
    if requirement['representation'] != 'files':
        return ('Material access=direct requires representation=files: this binding may only claim '
                'authorized original files. To consume an existing host observation, use access=observed '
                'with its current observation source_refs and matching representation. If this proposal '
                "does not really need a material binding, use material_requirements=[].")
    if requirement['coverage']:
        return 'Direct access cannot claim prior reading or complete coverage; keep coverage empty.'
    remote = (grant_for(store, task_id) or {}).get('remote_target')
    if remote:
        roots = [remote['path']] if remote.get('path') else []
        path_type = PurePosixPath
    else:
        roots, path_type = list(targets), Path
    if not roots:
        return ('Direct material scope has no bound original target. Remote files require an explicit '
                'task remote_target.path; local files require authorized work targets. A node grant '
                'or historical material path cannot supply the missing target.')
    for index, path in enumerate(requirement['source_scope']):
        if not _within(path, roots, path_type):
            return ('Direct material scope must stay within the explicit original target of this work. '
                    f'Allowed roots: {roots!r}; outside source_scope[{index}]: {path!r}.')
    return ''


def _within(value, roots, path_type):
    path = path_type(value)
    if '..' in path.parts:
        return False
    if path_type is Path:
        path = path.resolve()
        roots = [Path(root).resolve() for root in roots]
    return any(path == path_type(root) or path.is_relative_to(path_type(root)) for root in roots)


def replacement_dependencies_problem(store, source, proposal):
    removed = set(source.depends_on) - set(proposal.depends_on)
    mapped = {row.get('replaces_dependency'): row for row in proposal.material_requirements
              if row.get('replaces_dependency')}
    if not removed and not mapped:
        return ''
    if not enabled(store, source.task_id) or set(mapped) != removed:
        return 'Removing an upstream requires one exact direct-material replacement for every removed dependency.'
    if len(mapped) != sum(bool(row.get('replaces_dependency')) for row in proposal.material_requirements):
        return 'Each removed dependency needs exactly one material replacement.'
    if source.exit_review_for or source.parent_delivery or source.expert_id.startswith(('review_', 'vuln_')):
        return 'An audit or vulnerability baseline dependency cannot be replaced by direct file access.'
    declared = {row['work_order_id'] for row in source.material_dependencies}
    if removed & declared:
        return 'An accepted-artifact dependency reported by the consumer cannot be replaced by raw access.'
    for identifier, requirement in mapped.items():
        upstream = store.load_work_order(identifier).record
        if upstream.expert_id not in ('deployment_engineer', 'env_doctor', 'predeploy_planner'):
            return 'Only environment-work waits may be replaced by original-material research.'
        if (requirement.get('access') != 'direct'
                or set(requirement['criterion_ids']) != set(source.acceptance)):
            return 'A direct replacement must preserve every original research criterion.'
        if problem := direct_problem(store, source.task_id, requirement, proposal.targets):
            return problem
    return ''


def replaceable_unstarted(store, source, proposal):
    return (enabled(store, source.task_id) and source.status in ('pending', 'waiting')
            and source.attempts == 0 and not source.exit_review_for and not source.parent_delivery
            and bool(set(source.depends_on) - set(proposal.depends_on))
            and source.waiting_for in ('', 'dependency')
            and not replacement_dependencies_problem(store, source, proposal))
