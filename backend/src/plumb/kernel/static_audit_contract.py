"""Freeze exported checker text and append-only baseline references on new author work."""

import csv
import io
import json
from pathlib import Path

from plumb.kernel.records import replace
from plumb.kernel.static_audit_shared import (
    STATIC_AUDIT_SCHEMA, CROSS_CLASS_INTEGRITY_SCHEMA, STATIC_AUDIT_CONTRACT_DOC,
    TOP_LEVEL_ARTIFACTS, MATRIX_COLUMNS, _checker_relative_path, _problem,
    STATIC_AUDIT_CORE_PROFILE,
    STATIC_AUDIT_REVIEW_MODE,
    COVERAGE_UNITS, SEMANTIC_COVERAGE_UNITS, _semantic_coverage,
)


def bind_static_audit_contract(work, store=None, *, checker_source=None, coverage_policy=None):
    if (work.artifact_contract.get('static_audit', {}).get('schema') or checker_source is None
            or work.operation != 'research' or work.exit_review_for or work.parent_delivery
            or not work.expert_id.startswith('vuln_')):
        return work
    from plumb.kernel.static_audit_assignment import normalized_assigned_baseline_identities

    existing = dict(work.artifact_contract)
    required = list(dict.fromkeys([*existing.get('required_paths', ()), *TOP_LEVEL_ARTIFACTS]))
    columns = {**existing.get('csv_columns', {}), 'coverage_matrix.csv': list(MATRIX_COLUMNS)}
    # The caller reads this script from the Task's exported supply. Keep its exact text
    # on the work order so later deliveries never load a newly installed expert version.
    contract = {'schema': STATIC_AUDIT_SCHEMA, 'acceptance_profile': STATIC_AUDIT_CORE_PROFILE,
                'review_mode': STATIC_AUDIT_REVIEW_MODE,
                'materials_binding': 'accepted-archive/v1',
                 'coverage_policy': _validated_coverage_policy(coverage_policy),
                'local_checker_path': _checker_relative_path(work.expert_id),
                'local_checker_source': checker_source, 'contract_doc': STATIC_AUDIT_CONTRACT_DOC,
                'assigned_baseline_identities': normalized_assigned_baseline_identities(
                    existing.get('static_audit', {}).get('assigned_baseline_identities', ()))}
    return replace(work, artifact_contract={**existing, 'required_paths': required,
                                            'csv_columns': columns, 'static_audit': contract})


def _validated_coverage_policy(coverage_policy):
    if coverage_policy is None:
        return {'version': 1, 'unit': 'interface_identity', 'required_sub_item_ids': []}
    if not isinstance(coverage_policy, dict) or set(coverage_policy) != {'version', 'unit', 'required_sub_item_ids'}:
        raise ValueError('coverage_policy must contain exactly version, unit and required_sub_item_ids.')
    if type(coverage_policy.get('version')) is not int or coverage_policy['version'] != 1:
        raise ValueError('coverage_policy version must equal 1.')
    if coverage_policy.get('unit') not in COVERAGE_UNITS:
        raise ValueError(f'coverage_policy unit must be one of: {" | ".join(COVERAGE_UNITS)}.')
    ids = coverage_policy.get('required_sub_item_ids')
    if not isinstance(ids, list) or any(not isinstance(item, str) or not item.strip() for item in ids):
        raise ValueError('coverage_policy required_sub_item_ids must be a list of nonempty strings.')
    if len(ids) != len(set(ids)):
        raise ValueError('coverage_policy required_sub_item_ids must be unique.')
    if coverage_policy['unit'] in SEMANTIC_COVERAGE_UNITS and not ids:
        raise ValueError(f'{coverage_policy["unit"]} coverage requires at least one required_sub_item_id.')
    if coverage_policy['unit'] == 'interface_identity' and ids:
        raise ValueError('interface_identity coverage cannot declare semantic-unit ids.')
    return {'version': 1, 'unit': coverage_policy['unit'], 'required_sub_item_ids': list(ids)}

def bind_cross_class_integrity_snapshot(store, evidence, ids, work):
    config = work.artifact_contract.get('static_audit', {})
    if (not config or config.get('materials_binding', 'accepted-archive/v1') != 'accepted-archive/v1' or work.operation != 'research'
            or work.exit_review_for or work.parent_delivery or not work.expert_id.startswith('vuln_')):
        return work
    work, document = _bind_material_snapshot(store, evidence, ids, work)
    config = work.artifact_contract['static_audit']
    if config.get('cross_class_integrity'):
        return work
    rows = _cross_class_integrity_rows(document)
    # The lightweight catalog contract still freezes accepted material provenance, but it does
    # not add an unrelated obligation to preserve every other static expert's prior result.
    if config.get('review_mode') == STATIC_AUDIT_REVIEW_MODE:
        return work
    if not rows:
        return work
    snapshot_id = ids.mint('static-integrity-snapshot')
    manifest = {'schema': CROSS_CLASS_INTEGRITY_SCHEMA, 'task_id': work.task_id,
                'work_order_id': work.work_order_id, 'expert_id': work.expert_id,
                'materials_index_path': config.get('materials_index_path', ''),
                'accepted_artifacts': rows}
    evidence.put(work.task_id, snapshot_id,
        json.dumps(manifest, ensure_ascii=False, indent=2).encode('utf-8'),
        kind='cross_class_integrity_snapshot')
    integrity = {'schema': CROSS_CLASS_INTEGRITY_SCHEMA,
                 'evidence_id': snapshot_id, 'artifact_count': len(rows)}
    store.append_event(ids.mint('evt'), {'kind': 'static_cross_class_integrity_snapshot',
        'task_id': work.task_id, 'work_order_id': work.work_order_id, 'expert_id': work.expert_id,
        'evidence_id': snapshot_id, 'artifact_count': len(rows), 'simulation': True})
    return replace(work, artifact_contract={**work.artifact_contract,
        'static_audit': {**config, 'cross_class_integrity': integrity}})


def _bind_material_snapshot(store, evidence, ids, work):
    from plumb.kernel.product_material_index import _read_consumer_index, static_analysis_baseline_problem

    config = work.artifact_contract['static_audit']
    if config.get('materials_index_ref'):
        document, _ = read_static_material_index(work, evidence)
        return work, document
    from plumb.kernel.static_audit_port_bridge import bridge_available, bind_port_snapshot

    if bridge_available(store, work):
        return bind_port_snapshot(store, evidence, ids, work)
    from plumb.kernel.port_publication import has_port_bus
    from plumb.kernel.material_input_state import MaterialInputProblem

    if has_port_bus(store, work.task_id):
        raise MaterialInputProblem('This historical audit already owns a Session or material binding; '
            'its missing frozen material snapshot cannot be replaced by the current PortBus or product index.',
            code='legacy_material_snapshot_required',
            resume_condition='Restore this audit original frozen material snapshot without changing its coverage contract.')
    document, content = _read_consumer_index(work, store)
    if problem := static_analysis_baseline_problem(document):
        raise ValueError(f'Product materials index is incomplete for static analysis: {problem}')
    reference = ids.mint('static-material-index')
    evidence.put(work.task_id, reference, content.encode('utf-8'), kind='static_material_index_snapshot')
    product_id = store.load_task(work.task_id).record.product_id
    path = Path(store.sessions_root) / product_id / 'materials' / 'index.json'
    baseline_rows = _baseline_archive_bindings(document, store, evidence)
    bound = {**config, 'materials_index_ref': reference, 'materials_index_path': str(path),
             'materials_baselines': baseline_rows}
    if _semantic_coverage(bound.get('coverage_policy', {})):
        bound['assigned_baseline_identities'] = _semantic_anchor(
            work.task_id, baseline_rows, evidence, bound.get('assigned_baseline_identities', ()))
        bound['provenance_anchor_role'] = 'provenance_only'
    return replace(work, artifact_contract={**work.artifact_contract,
                                           'static_audit': bound}), document


def _semantic_anchor(task_id, baseline_rows, evidence, assigned):
    from plumb.kernel.static_audit_assignment import normalized_assigned_baseline_identities

    candidates = []
    inventory_keys = set()
    for row in baseline_rows:
        if row.get('type') != 'interface_inventory':
            continue
        inventory_keys.add(row.get('key', ''))
        try:
            text = evidence.read_bytes(row['source_task_id'], row['artifact_ref']).decode('utf-8')
            reader = csv.DictReader(io.StringIO(text, newline=''), strict=True)
            if reader.fieldnames is None or row.get(
                    'required_identity_column', 'interface_id') not in reader.fieldnames:
                continue
            for body in reader:
                identifier = body.get(row.get('required_identity_column', 'interface_id'))
                if isinstance(identifier, str) and identifier.strip():
                    candidates.append((row['key'], identifier.strip()))
        except (OSError, ValueError, UnicodeError, csv.Error):
            continue
    if not candidates:
        raise ValueError('Semantic coverage requires exactly one accepted interface_inventory anchor.')
    if assigned in (None, (), []):
        # Multiple accepted inventory archives are ambiguous only when they expose different
        # identity sets. An api_extractor delivery commonly publishes both a semantic route
        # registry and its reconciled identity CSV under different material keys; both describe
        # the same denominator. In that case the host can safely and deterministically name one
        # archive as the provenance-only anchor. Divergent inventories remain blocked and need
        # an explicit operator/Lead assignment, because silently choosing one would discard a
        # real coverage disagreement.
        identities_by_key = {}
        for key, identifier in candidates:
            identities_by_key.setdefault(key, set()).add(identifier)
        identity_sets = {frozenset(identities) for identities in identities_by_key.values()}
        if len(inventory_keys) == 1:
            key, identifier = min(candidates)
            return [{'key': key, 'identifier': identifier}]
        if len(identity_sets) == 1:
            key = min(inventory_keys)
            identifier = min(identities_by_key[key])
            return [{'key': key, 'identifier': identifier}]
        raise ValueError(
            'Semantic coverage found multiple accepted interface inventories with divergent identity sets; '
            'the host must assign one explicit provenance anchor.')
    try:
        normalized = normalized_assigned_baseline_identities(assigned)
    except ValueError as error:
        raise ValueError('Semantic coverage requires exactly one accepted interface_inventory anchor.') from error
    if len(normalized) != 1:
        raise ValueError('Semantic coverage requires exactly one accepted interface_inventory anchor.')
    selected = (normalized[0]['key'], normalized[0]['identifier'])
    if selected in candidates:
        return normalized
    raise ValueError(
        f'Semantic provenance anchor must be an accepted interface_inventory identity: {selected}.')


def _method_family_anchor(task_id, baseline_rows, evidence, assigned):
    return _semantic_anchor(task_id, baseline_rows, evidence, assigned)

def read_static_material_index(work, evidence):
    config = work.artifact_contract['static_audit']
    reference = config.get('materials_index_ref')
    if not reference:
        raise ValueError('Static audit work has no frozen accepted-materials index; current material paths cannot replace it.')
    content = evidence.read_bytes(work.task_id, reference).decode('utf-8')
    return json.loads(content), content


def _baseline_archive_bindings(document, store, evidence):
    """Freeze the one accepted identity archive for each static baseline material.

    A material index may reference a semantic route registry (for example JSON) while the
    accepted delivery also contains the machine-readable identity CSV.  Static auditing uses
    identity CSV, so the host resolves the index pointer only within the same accepted
    delivery.  Explicit pointers stay authoritative and are never silently repaired.
    """
    from plumb.kernel.product_material_index import _source_delivery

    columns = {'interface_inventory': 'interface_id', 'attack_surface': 'surface_id'}
    rows = []
    for entry in document['entries']:
        if entry['type'] not in columns or entry['status'] != 'available':
            continue
        source = entry['source']
        reference = source.get('artifact_ref', '')
        delivery = _source_delivery(store, source)
        if delivery is None:
            raise ValueError(f"Available static baseline {entry['key']!r} has no accepted source delivery.")
        artifacts = {row.get('artifact_ref'): row for row in delivery.get('artifacts', ())
                     if row.get('artifact_ref')}
        index_artifact = artifacts.get(reference)
        if not reference:
            raise ValueError(f"Available static baseline {entry['key']!r} has no accepted artifact reference.")
        if index_artifact is None:
            raise ValueError(f"Available static baseline {entry['key']!r} cites an artifact outside its accepted delivery.")
        required_column = columns[entry['type']]
        row, reason = _select_identity_artifact(
            entry, source, delivery, evidence, index_artifact, required_column)
        rows.append({**row, 'key': entry['key'], 'type': entry['type'],
                     'source_task_id': source['task_id'],
                     'source_delivery_id': source.get('delivery_id', ''),
                     'index_artifact_ref': reference,
                     'required_identity_column': required_column,
                     'selection_reason': reason})
    return rows


def _select_identity_artifact(entry, source, delivery, evidence, index_artifact, required_column):
    source_task_id = source['task_id']
    index_problem, _ = _identity_archive_problem(
        evidence, source_task_id, index_artifact, required_column)
    if str(index_artifact.get('relative_path', '')).lower().endswith('.csv'):
        if index_problem:
            raise ValueError(
                f"Available static baseline {entry['key']!r} cites an invalid identity CSV: "
                f"{index_problem}. The invalid index artifact cannot be replaced by a sibling.")
        return (index_artifact, 'index_artifact_is_identity_csv')

    expected_identities, semantic_problem = _semantic_identity_set(
        evidence, source_task_id, index_artifact, required_column)
    if semantic_problem:
        raise ValueError(
            f"Available static baseline {entry['key']!r} cannot prove the identity scope of a "
            f"sibling CSV: {semantic_problem}")
    candidates, mismatches = [], []
    for artifact in delivery.get('artifacts', ()):
        problem, identities = _identity_archive_problem(
            evidence, source_task_id, artifact, required_column)
        if problem:
            continue
        if identities != expected_identities:
            missing = sorted(expected_identities - identities)
            extra = sorted(identities - expected_identities)
            mismatches.append(
                f"{artifact.get('relative_path', artifact.get('artifact_ref'))} "
                f"missing={missing} extra={extra}")
            continue
        candidates.append(artifact)
    if not candidates:
        detail = '; '.join(mismatches) if mismatches else ''
        raise ValueError(
            f"Available static baseline {entry['key']!r} has no accepted identity CSV in "
            f"delivery {source.get('delivery_id')!r} whose required identity scope matches "
            f"the index artifact. {detail}".rstrip())
    if len(candidates) > 1:
        names = ', '.join(repr(row.get('relative_path', row.get('artifact_ref')))
                          for row in candidates)
        raise ValueError(
            f"Available static baseline {entry['key']!r} is ambiguous: its accepted delivery "
            f"contains multiple matching identity CSV archives: {names}.")
    return (candidates[0], 'unique_identity_csv_in_index_delivery')


def _identity_archive_problem(evidence, task_id, artifact, required_column):
    import csv
    import io

    path = artifact.get('relative_path', '')
    reference = artifact.get('artifact_ref', '')
    if not reference or not str(path).lower().endswith('.csv'):
        return 'artifact is not a CSV identity archive', set()
    try:
        text = evidence.read_bytes(task_id, reference).decode('utf-8')
        reader = csv.DictReader(io.StringIO(text, newline=''), strict=True)
        if reader.fieldnames is None or required_column not in reader.fieldnames:
            return f'CSV has no {required_column!r} identity column', set()
        identities = set()
        for number, row in enumerate(reader, 2):
            identifier = row.get(required_column)
            if not isinstance(identifier, str) or not identifier.strip():
                return f'CSV identity is blank at line {number}', set()
            identifier = identifier.strip()
            if identifier in identities:
                return f'CSV repeats identity {identifier!r} at line {number}', set()
            identities.add(identifier)
    except (OSError, ValueError, UnicodeError, csv.Error) as error:
        return f'CSV identity archive cannot be read: {error}', set()
    return '', identities


def _semantic_identity_set(evidence, task_id, artifact, required_column):
    """Read a language-neutral route registry graph and return its denominator identities."""
    import csv
    import io
    import json

    reference = artifact.get('artifact_ref', '')
    path = artifact.get('relative_path', '')
    if not reference:
        return set(), 'index artifact has no accepted reference'
    try:
        document = json.loads(evidence.read_bytes(task_id, reference).decode('utf-8'))
        if not isinstance(document, dict):
            return set(), 'index artifact is not a JSON object'
        if document.get('schema') not in {'api-route-registry/v1', 'api-route-registry/v2'}:
            return set(), 'index artifact is not an api-route-registry/v1 or v2 graph'
        interfaces = document.get('interfaces', ())
        if not isinstance(interfaces, list):
            return set(), 'route registry interfaces is not a list'
        identities = set()
        for index, row in enumerate(interfaces):
            if not isinstance(row, dict) or not isinstance(row.get(required_column), str):
                return set(), f'route registry interface {index} has no identity'
            identifier = row[required_column].strip()
            if not identifier:
                return set(), f'route registry interface {index} has a blank identity'
            if identifier in identities:
                return set(), f'route registry repeats identity {identifier!r}'
            identities.add(identifier)
    except (OSError, ValueError, UnicodeError, json.JSONDecodeError, csv.Error) as error:
        return set(), f'index artifact cannot be read: {error}'
    return identities, ''

def _cross_class_integrity_rows(document):
    rows, seen = [], set()
    for entry in document['entries']:
        row = _accepted_artifact_reference(entry)
        if row is None:
            continue
        key = row['source_task_id'], row['artifact_ref']
        if key not in seen:
            rows.append(row)
            seen.add(key)
    return tuple(rows)


def _accepted_artifact_reference(entry):
    if entry['type'] != 'static_baseline' or entry['status'] != 'available':
        return None
    source = entry['source']
    reference = source.get('artifact_ref')
    if not reference:
        raise ValueError(f"Available static baseline {entry['key']!r} has no accepted artifact reference.")
    return {'material_key': entry['key'], 'source_task_id': source['task_id'],
            'source_work_order_id': source.get('work_order_id', ''),
            'source_delivery_id': source.get('delivery_id', ''), 'artifact_ref': reference}


def _cross_class_integrity_problems(config, evidence, task_id):
    integrity = config.get('cross_class_integrity')
    if not integrity:
        return []
    snapshot_id = integrity['evidence_id']
    try:
        content = evidence.read_bytes(task_id, snapshot_id)
    except (OSError, ValueError) as error:
        return [_problem('cross_class_integrity.unavailable', 'host:evidence', '$', str(error), 'runtime')]
    manifest = json.loads(content.decode('utf-8'))
    # The host owns this manifest and evidence is append-only. Retain source identity
    # and check availability; neither an author nor a new supply redefines old bytes.
    return [_problem('cross_class_integrity.artifact', 'host:evidence',
                     f'$.accepted_artifacts[{index}]',
                     'Previously accepted static artifact cannot be read from append-only evidence.', 'runtime')
            for index, row in enumerate(manifest['accepted_artifacts'])
            if not evidence.exists(row['source_task_id'], row['artifact_ref'])]
