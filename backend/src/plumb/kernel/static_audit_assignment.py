"""Keep an explicitly assigned audit subset within the frozen accepted denominator."""

from plumb.kernel.static_audit_shared import _BASELINE_JOIN, _problem


def normalized_assigned_baseline_identities(assignment):
    if assignment in (None, (), []):
        return []
    if not isinstance(assignment, (list, tuple)):
        raise ValueError('assigned_baseline_identities must be an array of {key, identifier}.')
    normalized, seen = [], set()
    for value in assignment:
        key, identifier = _assigned_identity(value)
        identity = _BASELINE_JOIN.format(key=key, identifier=identifier)
        if identity in seen:
            raise ValueError(f'assigned baseline identity {identity!r} is repeated.')
        seen.add(identity)
        normalized.append({'key': key, 'identifier': identifier})
    return normalized


def _assigned_identity(value):
    if isinstance(value, dict):
        key, identifier = value.get('key'), value.get('identifier')
    elif isinstance(value, str) and '|' in value:
        key, _, identifier = value.partition('|')
    else:
        raise ValueError('Each assigned baseline must be {key, identifier} or a joined key|identifier.')
    if (not isinstance(key, str) or not key.strip()
            or not isinstance(identifier, str) or not identifier.strip()):
        raise ValueError('An assigned baseline key and identifier must both be nonempty strings.')
    return key.strip(), identifier.strip()


def apply_assigned_baseline(baseline, assigned):
    if assigned in (None, (), []):
        return []
    try:
        normalized = normalized_assigned_baseline_identities(assigned)
    except ValueError as error:
        return [_problem('input.assigned_baseline_schema', 'artifact_contract/static_audit',
                         '/assigned_baseline_identities', str(error), 'input')]
    selected, problems = {}, []
    for item in normalized:
        identity = _BASELINE_JOIN.format(**item)
        if identity in baseline:
            selected[identity] = baseline[identity]
        else:
            problems.append(_problem('input.assigned_baseline_missing', 'artifact_contract/static_audit',
                '/assigned_baseline_identities',
                f'Assigned baseline identity is absent from the frozen materials: {identity!r}.',
                'input', identity=identity))
    baseline.clear()
    baseline.update(selected)
    return problems
