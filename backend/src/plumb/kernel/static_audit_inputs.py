"""Read the host-bound material identities used by a static submission."""

import csv
import io

from plumb.kernel.product_material_index import REQUIRED_STATIC_ANALYSIS_BASELINE_TYPES
from plumb.kernel.static_audit_shared import _BASELINE_JOIN, _problem, _semantic_coverage
from plumb.kernel.static_audit_assignment import (
    normalized_assigned_baseline_identities, apply_assigned_baseline,
)


def _read_baseline(config, evidence):
    if not config.get('materials_index_ref') or 'materials_baselines' not in config:
        return {}, [_problem('input.materials_missing', '', '$',
            'The host did not freeze accepted baseline archives for this work order.', 'input')]
    baseline, problems, machine_types = {}, [], set()
    for entry in config['materials_baselines']:
        if _pointer_baseline(config, entry, evidence, baseline, problems):
            machine_types.add(entry['type'])
            continue
        if not entry['artifact_ref']:
            problems.append(_problem('input.baseline_archive_missing', entry['key'], '$',
                'An available baseline has no accepted artifact reference; a live path is not an archive.', 'input'))
            continue
        if not entry['relative_path'].lower().endswith('.csv'):
            problems.append(_problem('input.baseline_format', entry['key'], '$',
                'An available baseline must supply an accepted identity CSV archive.', 'input'))
            continue
        if _baseline_entry(entry, evidence, baseline, problems):
            machine_types.add(entry['type'])
    missing = [kind for kind in REQUIRED_STATIC_ANALYSIS_BASELINE_TYPES if kind not in machine_types]
    if missing:
        problems.append(_problem('input.baseline_empty', '', '$',
            f'No readable accepted identity CSV was bound for: {missing}.', 'input'))
    policy = config.get('coverage_policy', {})
    assigned = config.get('assigned_baseline_identities', ())
    if _semantic_coverage(policy):
        prefix = 'input.method_family' if policy.get('unit') == 'method_family' else 'input.semantic_unit'
        if not assigned:
            problems.append(_problem(f'{prefix}_anchor_missing', 'artifact_contract/static_audit',
                '$', 'Semantic coverage requires one accepted interface_inventory anchor.', 'input'))
        else:
            problems.extend(_method_family_anchor_problems(baseline, assigned, prefix))
    else:
        problems.extend(apply_assigned_baseline(baseline, assigned))
    return baseline, problems


def _pointer_baseline(config, entry, evidence, baseline, problems):
    from plumb.kernel.material_input_contract import PORT_STATIC_BRIDGE
    from plumb.kernel.static_audit_port_bridge import POINTER_REPRESENTATION, read_pointer

    if entry.get('representation') != POINTER_REPRESENTATION:
        return False
    if (config.get('materials_binding') != PORT_STATIC_BRIDGE
            or not _semantic_coverage(config.get('coverage_policy', {}))
            or entry.get('identity_role') != 'provenance_only'):
        problems.append(_problem('input.pointer_not_denominator', entry['key'], '$',
                                 'A pointer anchor cannot replace an interface identity denominator.', 'input'))
        return True
    try:
        document = read_pointer(evidence, entry['source_task_id'], entry['artifact_ref'])
    except (OSError, ValueError, UnicodeError) as error:
        problems.append(_problem('input.provenance_anchor_read', entry['key'], '$', str(error), 'input'))
        return True
    identifier = document['sample_interface_id'].strip()
    identity = _BASELINE_JOIN.format(key=entry['key'], identifier=identifier)
    baseline[identity] = {'key': entry['key'], 'identifier': identifier, 'type': 'interface_inventory',
                         'row': {'interface_id': identifier}, 'identity_role': 'provenance_only'}
    return True


def _method_family_anchor_problems(baseline, assigned, prefix='input.method_family'):
    label = 'Method-family' if prefix == 'input.method_family' else 'Semantic-unit'
    try:
        normalized = normalized_assigned_baseline_identities(assigned)
    except ValueError as error:
        return [_problem(f'{prefix}_anchor_schema', 'artifact_contract/static_audit',
                         '/assigned_baseline_identities', str(error), 'input')]
    if len(normalized) != 1:
        return [_problem(f'{prefix}_anchor_count', 'artifact_contract/static_audit',
                         '/assigned_baseline_identities',
                         f'{label} coverage requires exactly one accepted interface_inventory anchor.',
                         'input')]
    identifier = _BASELINE_JOIN.format(**normalized[0])
    row = baseline.get(identifier)
    if row is None:
        return [_problem(f'{prefix}_anchor_missing', 'artifact_contract/static_audit',
                         '/assigned_baseline_identities',
                         f'{label} provenance anchor is absent from accepted interfaces: {identifier!r}.',
                         'input', identity=identifier)]
    if row.get('type') != 'interface_inventory':
        return [_problem(f'{prefix}_anchor_type', 'artifact_contract/static_audit',
                         '/assigned_baseline_identities',
                         f'{label} provenance anchor must be an accepted interface_inventory identity.',
                         'input', identity=identifier)]
    return []


def _baseline_entry(entry, evidence, baseline, problems):
    path, key = entry['relative_path'], entry['key']
    column = 'interface_id' if entry['type'] == 'interface_inventory' else 'surface_id'
    try:
        text = evidence.read_bytes(entry['source_task_id'], entry['artifact_ref']).decode('utf-8')
        reader = csv.DictReader(io.StringIO(text, newline=''), strict=True)
        if reader.fieldnames is None or column not in reader.fieldnames:
            problems.append(_problem('input.baseline_column', key, '$',
                                     f'{column!r} column is missing from {path!r}.', 'input'))
            return False
        rows = list(reader)
    except (OSError, ValueError, UnicodeError, csv.Error) as error:
        problems.append(_problem('input.baseline_read', key, '$', str(error), 'input'))
        return False
    for number, row in enumerate(rows, 2):
        _baseline_identity(entry, row, column, number, baseline, problems)
    return True


def _baseline_identity(entry, row, column, number, baseline, problems):
    key, value = entry['key'], row.get(column)
    if not isinstance(value, str) or not value.strip():
        problems.append(_problem('input.blank_identity', key, f'line:{number}',
                                 'A baseline CSV row has an empty identity.', 'input'))
        return
    identifier = value.strip()
    identity = _BASELINE_JOIN.format(key=key, identifier=identifier)
    if identity in baseline:
        problems.append(_problem('input.duplicate_identity', key, identity,
                                 'The accepted baseline repeats this identity.', 'input'))
        return
    baseline[identity] = {'key': key, 'identifier': identifier, 'type': entry['type'], 'row': row}
