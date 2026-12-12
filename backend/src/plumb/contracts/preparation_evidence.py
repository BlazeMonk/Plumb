"""Actionable preparation failures preserve the original evidence admission rules."""

from plumb.contracts.lab import remote_path


class PreparationEvidenceError(ValueError):
    def __init__(self, error, *, code, action, message, generation=None, invalid_refs=(),
                 missing_paths=(), matching_current_refs=None, stale_refs=()):
        super().__init__(error)
        self.validation = {
            'code': code, 'action': action, 'message': message,
            'environment_generation': generation, 'invalid_refs': list(invalid_refs),
            'missing_paths': list(missing_paths),
            'matching_current_refs': matching_current_refs or {}, 'stale_refs': list(stale_refs),
        }


def material_observation_current(row, state):
    observed = row.get('environment_generation')
    return (observed is not None
            and state.get('material_generation', state['generation']) <= observed <= state['generation'])


def readable_evidence_gap(paths, submitted_refs, calls, generation, *, material_generation=None):
    """Only admitted same-task successful calls are supplied; suggestions do not admit them."""
    current, stale = {}, []
    state = {'generation': generation, 'material_generation': generation if material_generation is None
             else material_generation}
    for ref, row in calls.items():
        if row['name'] != 'plumb_lab_read' or not isinstance(row['result'].get('document', {}).get('text'), str):
            continue
        path = remote_path(row['arguments']['path'])
        if path not in paths:
            continue
        if material_observation_current(row, state):
            current.setdefault(path, []).append(ref)
        else:
            stale.append({'host_observation_id': ref, 'path': path,
                          'environment_generation': row.get('environment_generation')})
    missing = [path for path in paths if not set(current.get(path, ())).intersection(submitted_refs)]
    if not missing:
        return None
    matches = {path: current[path] for path in missing if path in current}
    reusable = len(matches) == len(missing)
    message = ('所缺路径已经成功读取；补入 matching_current_refs 中的当前回执即可，无需重读。' if reusable else
               '先复用 matching_current_refs 中的当前回执；仅对没有当前回执的路径补读，再提交引用。')
    return PreparationEvidenceError(
        'Every readable_paths file needs a submitted successful plumb_lab_read observation from the current generation.',
        code='material_read_evidence_missing', action='repair_references' if reusable else 'read_current_paths',
        message=message, generation=generation, missing_paths=missing, matching_current_refs=matches,
        stale_refs=[row for row in stale if row['path'] in missing])
