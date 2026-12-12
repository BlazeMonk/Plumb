"""Deterministic delivery-repair source checks before independent review.

A delivery repair proves that its staged artifact set matches the host-fixed source set.
Path-set equality and all outside-scope byte equality are host-owned facts; independent
reviewers only judge the content of changes that the host explicitly admitted to the
repair scope.
"""


REPAIR_SOURCE_SCHEMA = 'delivery-repair-source/v1'
BYTE_IDENTICAL_MODE = 'byte-identical'
BOUNDED_REPAIR_MODE = 'bounded-repair'


def delivery_repair_source_checks(work, artifacts, evidence, task_id):
    """Return one deterministic check per source consistency condition."""
    config = work.artifact_contract.get('delivery_repair_source')
    if not isinstance(config, dict) or config.get('schema') != REPAIR_SOURCE_SCHEMA:
        return (_problem(
            'source.contract',
            f'The delivery-repair source contract is not {REPAIR_SOURCE_SCHEMA}.'),)
    expected = _expected_artifacts(config)
    allowed_changes = _allowed_changes(config, expected)
    if expected is None or allowed_changes is None:
        return (_problem(
            'source.contract',
            'The delivery-repair source contract has no valid artifact snapshot, mode, or '
            'allowed_artifact_changes.'),)

    submitted = _submitted_artifacts(artifacts)
    expected_paths = {row['relative_path'] for row in expected}
    submitted_paths = set(submitted)
    missing = sorted(expected_paths - submitted_paths)
    added = sorted(submitted_paths - expected_paths)
    path_reason = ''
    if missing:
        path_reason += f'missing paths: {missing!r}. '
    if added:
        path_reason += f'invented paths: {added!r}. '
    duplicates = _duplicate_names(artifacts)
    if duplicates:
        path_reason += f'duplicate paths: {sorted(duplicates)!r}.'

    checks = [_check(
        'source.path_set',
        not path_reason,
        path_reason.rstrip() or 'Submitted paths exactly match the source snapshot.')]

    for row in expected:
        name = row['relative_path']
        current = submitted.get(name)
        if current is None:
            item_id = ('source.declared_change:' if name in allowed_changes
                       else 'source.byte_equality:') + name
            checks.append(_check(item_id, False, 'Submitted artifact is missing.'))
            continue
        if name in allowed_changes:
            checks.append(_check(
                'source.declared_change:' + name,
                True,
                'The difference belongs to the declared repair scope; independent r3 review '
                'must still validate the repaired content.'))
            continue
        try:
            source_bytes = evidence.read_bytes(task_id, row['source_artifact_ref'])
            submitted_bytes = evidence.read_bytes(task_id, current['artifact_ref'])
            equal = source_bytes == submitted_bytes
            reason = ('Submitted bytes exactly match the frozen source snapshot.' if equal
                      else 'Submitted bytes differ from the frozen source snapshot.')
        except (OSError, ValueError) as error:
            equal = False
            reason = f'Host comparison failed for {name!r}: {error}'
        checks.append(_check('source.byte_equality:' + name, equal, reason))

    return tuple(checks)


def _expected_artifacts(config):
    rows = config.get('artifacts')
    if not isinstance(rows, list):
        return None
    expected = []
    for row in rows:
        if not isinstance(row, dict):
            return None
        name = row.get('relative_path')
        reference = row.get('source_artifact_ref')
        if not isinstance(name, str) or not name.strip() \
                or not isinstance(reference, str) or not reference:
            return None
        expected.append({
            'relative_path': name,
            'source_artifact_ref': reference,
        })
    return expected or None


def _allowed_changes(config, expected):
    mode = config.get('mode')
    if mode not in (BYTE_IDENTICAL_MODE, BOUNDED_REPAIR_MODE):
        return None
    rows = config.get('allowed_artifact_changes', [])
    if not isinstance(rows, list) or any(
            not isinstance(value, str) or not value.strip() for value in rows):
        return None
    if len(rows) != len(set(rows)):
        return None
    allowed = set(rows)
    if expected is None:
        return None
    if not allowed.issubset({row['relative_path'] for row in expected}):
        return None
    if mode == BYTE_IDENTICAL_MODE and allowed:
        return None
    return allowed


def _submitted_artifacts(artifacts):
    rows = {}
    for row in artifacts:
        if not isinstance(row, dict):
            continue
        name = row.get('relative_path')
        if isinstance(name, str) and name.strip() and name not in rows:
            rows[name] = row
    return rows


def _duplicate_names(artifacts):
    names = [row.get('relative_path') for row in artifacts
             if isinstance(row, dict) and isinstance(row.get('relative_path'), str)]
    return {name for name in names if names.count(name) > 1}


def _problem(item_id, reason):
    return {
        'gate_id': 'delivery-repair-source',
        'item_id': item_id,
        'verdict': 'unmet',
        'reason': reason,
        'check_kind': 'schema',
        'semantic_review_required': False,
    }


def _check(item_id, passed, reason):
    return {
        'gate_id': 'delivery-repair-source',
        'item_id': item_id,
        'verdict': 'met' if passed else 'unmet',
        'reason': reason,
        'check_kind': 'schema',
        'semantic_review_required': False,
    }
