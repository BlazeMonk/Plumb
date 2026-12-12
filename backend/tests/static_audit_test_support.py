import csv
"""Accepted archive fixtures for static gate tests; never load a current checker at delivery."""

import json
from pathlib import Path

from plumb.kernel.ids import IdSequencer
from plumb.kernel.records import Session, WorkOrder, replace
from plumb.kernel.static_audit_contract import bind_cross_class_integrity_snapshot
from plumb.kernel.static_audit_validation import bind_static_audit_contract
from plumb.kernel.store import KernelStore
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository


def checker_source(expert):
    root = Path(__file__).resolve().parents[1] / 'src/plumb/modules/knowledge/content/experts'
    return (root / expert / 'scripts/static_audit_check.py').read_text(encoding='utf-8')


def binding_fixture(root, task, baseline_path):
    store = KernelStore(Repository(root / 'store.db'))
    evidence = EvidenceStore(root / 'evidence')
    store.create_task(task)
    store.create_work_order(WorkOrder('wo-source', task.task_id, 'accepted baseline', (),
                                     'api_extractor', status='completed'))
    store.create_session(Session('sess-source', 'wo-source', task.task_id, 'expert', 'completed'))
    source = {'task_id': task.task_id, 'work_order_id': 'wo-source',
              'session_id': 'sess-source', 'delivery_id': 'del-1'}
    entries, artifacts = [], []
    for key, kind, content, path in (
            ('interfaces', 'interface_inventory', baseline_path.read_bytes(), baseline_path),
            ('surface', 'attack_surface', b'surface_id\n', root / 'surface.csv')):
        reference = 'accepted-' + key
        evidence.put(task.task_id, reference, content, kind='accepted_artifact')
        entries.append({'key': key, 'name': key, 'type': kind, 'status': 'available',
                        'absolute_path': str(path), 'source': {**source, 'artifact_ref': reference},
                        'evidence_refs': [reference]})
        artifacts.append({'relative_path': key + '.csv', 'artifact_ref': reference})
    store.append_delivery('del-1', {'delivery_id': 'del-1', 'session_id': 'sess-source',
        'work_order_id': 'wo-source', 'attempt': 0, 'disposition': 'accepted',
        'reason': 'accepted fixture', 'output': {}, 'artifacts': artifacts})
    index = store.sessions_root / task.product_id / 'materials/index.json'
    index.parent.mkdir(parents=True)
    index.write_text(json.dumps({'version': 1, 'product_id': task.product_id, 'entries': entries}))
    return store, evidence, index


def json_pointer_binding_fixture(root, task, baseline_path, *, extra_artifacts=(), registry_ids=None):
    """Accepted index points at a semantic JSON archive; its delivery also has the CSV."""
    root = root / 'json-pointer'
    root.mkdir(parents=True, exist_ok=True)
    store = KernelStore(Repository(root / 'store.db'))
    evidence = EvidenceStore(root / 'evidence')
    store.create_task(task)
    store.create_work_order(WorkOrder('wo-source', task.task_id, 'accepted baseline', (),
                                     'api_extractor', status='completed'))
    store.create_session(Session('sess-source', 'wo-source', task.task_id, 'expert', 'completed'))
    source = {'task_id': task.task_id, 'work_order_id': 'wo-source',
              'session_id': 'sess-source', 'delivery_id': 'del-1'}
    registry = root / 'route_registry.json'
    if registry_ids is None:
        with baseline_path.open(newline='', encoding='utf-8') as handle:
            reader = csv.DictReader(handle)
            registry_ids = [row['interface_id'] for row in reader]
    registry.write_text(json.dumps({
        'schema': 'api-route-registry/v2',
        'interfaces': [{'interface_id': identifier} for identifier in registry_ids],
    }), encoding='utf-8')
    surface = root / 'surface.csv'
    surface.write_bytes(b'surface_id\n')
    evidence.put(task.task_id, 'accepted-routes', registry.read_bytes(), kind='accepted_artifact')
    evidence.put(task.task_id, 'accepted-interfaces', baseline_path.read_bytes(),
                 kind='accepted_artifact')
    evidence.put(task.task_id, 'accepted-surface', surface.read_bytes(), kind='accepted_artifact')
    artifacts = [
        {'relative_path': 'route_registry.json', 'artifact_ref': 'accepted-routes'},
        {'relative_path': 'network_interfaces.csv', 'artifact_ref': 'accepted-interfaces'},
        {'relative_path': 'surface.csv', 'artifact_ref': 'accepted-surface'},
        *extra_artifacts,
    ]
    entries = [
        {'key': 'interfaces', 'name': 'interfaces', 'type': 'interface_inventory',
         'status': 'available', 'absolute_path': str(registry),
         'source': {**source, 'artifact_ref': 'accepted-routes'},
         'evidence_refs': ['accepted-routes']},
        {'key': 'surface', 'name': 'surface', 'type': 'attack_surface',
         'status': 'available', 'absolute_path': str(surface),
         'source': {**source, 'artifact_ref': 'accepted-surface'},
         'evidence_refs': ['accepted-surface']},
    ]
    store.append_delivery('del-1', {'delivery_id': 'del-1', 'session_id': 'sess-source',
        'work_order_id': 'wo-source', 'attempt': 0, 'disposition': 'accepted',
        'reason': 'accepted fixture', 'output': {}, 'artifacts': artifacts})
    index = store.sessions_root / task.product_id / 'materials/index.json'
    index.parent.mkdir(parents=True)
    index.write_text(json.dumps({'version': 1, 'product_id': task.product_id, 'entries': entries}))
    return store, evidence, index


def bind_published_fixture(work, store, evidence, coverage_policy=None):
    work = bind_static_audit_contract(work, store, checker_source=checker_source(work.expert_id), coverage_policy=coverage_policy)
    return bind_cross_class_integrity_snapshot(store, evidence, IdSequencer(), work)


def freeze_gate_materials(work, materials_path, evidence, sequence):
    """Schema tests begin with an explicit frozen accepted-material snapshot."""
    document = json.loads(materials_path.read_text())
    entries, baselines = [], []
    for number, entry in enumerate(document['entries']):
        if entry.get('status', 'available') != 'available':
            continue
        reference = f'baseline-{sequence}-{number}'
        evidence.put(work.task_id, reference, Path(entry['absolute_path']).read_bytes())
        entries.append({**entry, 'name': entry['key'], 'status': 'available', 'evidence_refs': [reference],
                        'source': {'task_id': work.task_id, 'artifact_ref': reference}})
        baselines.append({'key': entry['key'], 'type': entry['type'], 'source_task_id': work.task_id,
                          'artifact_ref': reference, 'relative_path': entry['key'] + '.csv'})
    if not any(entry['type'] == 'attack_surface' for entry in entries):
        reference = f'empty-surface-{sequence}'
        evidence.put(work.task_id, reference, b'surface_id\n')
        baselines.append({'key': 'surface', 'type': 'attack_surface', 'source_task_id': work.task_id,
                          'artifact_ref': reference, 'relative_path': 'surface.csv'})
    reference = f'materials-index-{sequence}'
    evidence.put(work.task_id, reference, json.dumps({'version': 1, 'product_id': 'fixture-product', 'entries': entries}).encode())
    config = {**work.artifact_contract['static_audit'], 'materials_index_ref': reference,
              'materials_baselines': baselines}
    return replace(work, artifact_contract={**work.artifact_contract, 'static_audit': config})
