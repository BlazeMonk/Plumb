"""Invoke only the checker text already frozen into this work order's contract."""

import types

from plumb.kernel.static_audit_shared import _checker_relative_path, _is_list, _problem


def _expert_problems(work, config, state, documents=None):
    source = config.get('local_checker_source')
    if not isinstance(source, str):
        # Do not fill an old contract's missing source from the currently installed supply.
        return [_problem('checker.source', _checker_relative_path(work.expert_id), '$',
                         'The work order has no frozen expert checker text.', 'runtime')]
    module = types.ModuleType(f'plumb_static_audit_{work.expert_id}')
    try:
        exec(compile(source.encode('utf-8'), _checker_relative_path(work.expert_id), 'exec',
                     flags=0, dont_inherit=True), module.__dict__)
        raw = module.check(_checker_input(work, state, documents, config))
    except Exception as error:
        # Exported checker code is a supply boundary. Its failure is an explicit unmet
        # gate with the original error, never a successful or silently skipped check.
        return [_problem('checker.error', _checker_relative_path(work.expert_id), '$',
                         f'{type(error).__name__}: {error}', 'runtime')]
    return _checker_problems(raw, work.expert_id)


def _checker_input(work, state, documents=None, config=None):
    return {'expert_id': work.expert_id, 'rows': [row.values for row in state.matrix],
            'traces': list(state.traces.values()), 'groups': list(state.groups.values()),
            'gaps': list(state.gaps.values()), 'points': state.points, 'report': state.report or {},
            'baseline': state.baseline, 'counts': state.counts, 'documents': documents or {},
            'coverage_policy': (config or {}).get('coverage_policy', {})}


def _checker_problems(raw, expert_id):
    path = _checker_relative_path(expert_id)
    if not _is_list(raw):
        return [_problem('checker.result', path, '$',
                         'The expert checker must return an array of problems.', 'runtime')]
    problems = []
    for item in raw:
        if not isinstance(item, dict) or not isinstance(item.get('message'), str) or not item['message']:
            problems.append(_problem('checker.item', path, '$', f'Invalid checker result item: {item!r}', 'runtime'))
            continue
        problems.append(_problem(item.get('code', 'expert.constraint'), item.get('artifact', path),
                                 item.get('pointer', '$'), item['message'], item.get('repair_kind', 'content')))
    return problems
