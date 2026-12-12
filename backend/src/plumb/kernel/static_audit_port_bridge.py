"""Bind unstarted legacy audit inputs to accepted ports without changing its research contract."""

from dataclasses import replace
import json
from pathlib import Path

from plumb.contracts.io_registry import PortType
from plumb.kernel.material_input_contract import PORT_STATIC_BRIDGE
from plumb.kernel.material_input_state import MaterialInputProblem
from plumb.kernel.static_audit_shared import _semantic_coverage

POINTER_REPRESENTATION = 'interface-inventory-pointer/v1'


def bridge_available(store, work):
    from plumb.kernel.port_publication import has_port_bus

    config = work.artifact_contract.get('static_audit', {})
    return (has_port_bus(store, work.task_id) and bool(config.get('schema'))
            and not config.get('materials_index_ref') and not config.get('materials_baselines')
            and not config.get('source_packets') and not work.attempts
            and not work.exit_review_for and not work.parent_delivery
            and not store._repo.list_collection('sessions', work_order_id=work.work_order_id))


def bind_port_snapshot(store, evidence, ids, work):
    from plumb.kernel.static_audit_contract import _baseline_archive_bindings, _semantic_anchor

    config = work.artifact_contract['static_audit']
    slots, packet = _selected_route(store, work)
    delivery = _accepted_source(store, packet)
    entry = _route_entry(store, packet, delivery)
    document = {'version': 1, 'product_id': store.load_task(work.task_id).record.product_id,
                'source': PORT_STATIC_BRIDGE, 'entries': [entry]}
    pointer = entry['absolute_path'].endswith('/interface_location.json')
    if pointer:
        rows, assigned, scope = _pointer_binding(work, packet, entry, evidence)
    else:
        rows = _baseline_archive_bindings(document, store, evidence)
        assigned = config.get('assigned_baseline_identities', ())
        if _semantic_coverage(config.get('coverage_policy', {})):
            assigned = _semantic_anchor(work.task_id, rows, evidence, assigned)
        scope = {'identity_set_complete': True, 'source_packet_id': packet['packet_id']}
    reference = ids.mint('static-port-materials')
    evidence.put(work.task_id, reference, json.dumps(document, ensure_ascii=False).encode(),
                 kind='static_port_material_snapshot')
    bound = {**config, 'materials_binding': PORT_STATIC_BRIDGE, 'materials_index_ref': reference,
             'materials_index_path': '', 'materials_baselines': rows,
             'assigned_baseline_identities': list(assigned), 'material_scope': scope,
             'source_packets': _source_identities(slots)}
    if scope.get('identity_set_complete') is False:
        bound['report_summary_requirements'] = {
            'interface_denominator': None, 'interface_closed_count': None,
            'interface_analysis_status': 'unknown', 'provenance_anchor_count': scope['anchor_count'],
            'declared_interface_count': scope['declared_interface_count']}
    if _semantic_coverage(config.get('coverage_policy', {})):
        bound['provenance_anchor_role'] = 'provenance_only'
    store.append_event(ids.mint('evt'), {'kind': 'static_material_binding_bridged',
        'task_id': work.task_id, 'work_order_id': work.work_order_id,
        'binding_contract': PORT_STATIC_BRIDGE, 'snapshot_ref': reference,
        'source_packets': bound['source_packets'], 'material_scope': scope,
        'preserved_fields': ['local_checker_source', 'coverage_policy', 'acceptance'],
        'simulation': True})
    bindings = {**work.port_bindings, **{name: [row['packet_id'] for row in packets]
                                       for name, packets in slots.items() if packets}}
    return replace(work, artifact_contract={**work.artifact_contract, 'static_audit': bound},
                   port_bindings=bindings), document


def _selected_route(store, work):
    from plumb.kernel.port_bus import list_packets, resolve_inputs_for_expert

    slots, missing = resolve_inputs_for_expert(store, work.task_id, work.expert_id,
        work.port_bindings, allow_provisional=False, work_order_id=work.work_order_id)
    if missing:
        raise MaterialInputProblem('Accepted port inputs are unavailable: ' + '; '.join(missing),
            code='required_port_input_unavailable',
            condition_refs=[{'kind': 'port_input', 'requirement': item} for item in missing])
    selected = slots.get('route_registry', ())
    if len(selected) != 1:
        raise MaterialInputProblem('Static compatibility requires one selected accepted RouteRegistry.',
                                   code='route_registry_selection_required')
    current = list_packets(store, work.task_id, port_type=PortType.ROUTE_REGISTRY, allow_provisional=False)
    if len(current) > 1 and not work.port_bindings.get('route_registry'):
        raise MaterialInputProblem('Multiple accepted RouteRegistry packets require an explicit selection.',
                                   code='route_registry_selection_required')
    packet = selected[0]
    if packet['status'] != 'accepted':
        raise MaterialInputProblem('The selected RouteRegistry is not accepted for consumption.',
            code='route_registry_not_current', condition_refs=[{'packet_id': packet['packet_id']}])
    return slots, packet


def _accepted_source(store, packet):
    from plumb.kernel.product_material_index import _source_delivery

    source = {key: packet[key] for key in ('task_id', 'work_order_id', 'session_id', 'delivery_id')}
    delivery = _source_delivery(store, source)
    if delivery and delivery.get('disposition') == 'review_required':
        delivery = next((row for row in reversed(store.list_deliveries_for_work_order(source['work_order_id']))
            if row.get('disposition') == 'accepted' and row.get('source_delivery_id') == source['delivery_id']
            and row.get('session_id') == source['session_id']), None)
    work = store.load_work_order(source['work_order_id'])
    session = store.load_session(source['session_id'])
    if (delivery is None or delivery.get('disposition') != 'accepted'
            or work is None or work.record.task_id != source['task_id']
            or session is None or session.record.task_id != source['task_id']
            or session.record.work_order_id != source['work_order_id']
            or source['delivery_id'] not in (delivery.get('delivery_id'), delivery.get('source_delivery_id'))
            or any(delivery.get(key) != source[key] for key in ('work_order_id', 'session_id'))
            or delivery.get('task_id', source['task_id']) != source['task_id']):
        raise MaterialInputProblem('RouteRegistry must identify its exact accepted source Delivery.',
                                   code='route_registry_source_unavailable', condition_refs=[source])
    return delivery


def _route_entry(store, packet, delivery):
    accepted = {row['artifact_ref']: row for row in delivery.get('artifacts', ())}
    artifacts = {row['relative_path']: row for row in packet['artifacts']
                 if row.get('artifact_ref') in accepted
                 and accepted[row['artifact_ref']]['relative_path'] == row['relative_path']}
    path = next((name for name in ('route_registry.json', 'interface_location.json') if name in artifacts), '')
    if not path:
        raise MaterialInputProblem('RouteRegistry has no accepted registry graph or interface location original.',
                                   code='route_registry_artifact_unavailable')
    artifact = artifacts[path]
    source = {key: packet[key] for key in ('task_id', 'work_order_id', 'session_id', 'delivery_id')}
    source['delivery_id'] = delivery['delivery_id']
    source['artifact_ref'] = artifact['artifact_ref']
    product = store.load_task(packet['task_id']).record.product_id
    archive = Path(store.sessions_root) / product / packet['task_id'] / packet['session_id']
    return {'key': 'route_registry_' + packet['packet_id'], 'name': 'Accepted RouteRegistry',
            'type': 'interface_inventory', 'status': 'available',
            'absolute_path': str(archive / ('out-' + packet['session_id']) / path),
            'source': source, 'evidence_refs': list(artifact.get('evidence_refs', ())), 'note': ''}


def _pointer_binding(work, packet, entry, evidence):
    config = work.artifact_contract['static_audit']
    if not _semantic_coverage(config.get('coverage_policy', {})):
        raise MaterialInputProblem(
            'An interface_identity audit requires its complete accepted interface_id archive; '
            'a RouteRegistry pointer, count or sample is not that denominator.',
            code='interface_identity_archive_required', condition_refs=[entry['source']],
            resume_condition='Supply the complete accepted interface_id archive for this frozen audit scope.')
    source = entry['source']
    document = read_pointer(evidence, source['task_id'], source['artifact_ref'])
    anchor = {'key': entry['key'], 'identifier': document['sample_interface_id'].strip()}
    assigned = config.get('assigned_baseline_identities', ())
    if assigned and list(assigned) != [anchor]:
        raise MaterialInputProblem('The frozen assigned provenance anchor does not match the accepted pointer sample.',
                                   code='provenance_anchor_mismatch', condition_refs=[source])
    row = {'key': entry['key'], 'type': 'interface_inventory', 'source_task_id': source['task_id'],
           'source_delivery_id': source['delivery_id'], 'artifact_ref': source['artifact_ref'],
           'index_artifact_ref': source['artifact_ref'], 'relative_path': 'interface_location.json',
           'representation': POINTER_REPRESENTATION, 'identity_role': 'provenance_only'}
    scope = {'source_packet_id': packet['packet_id'], 'source_artifact_ref': source['artifact_ref'],
             'anchor_count': 1, 'declared_interface_count': document['interface_count'],
             'covered_interface_count': None, 'identity_set_complete': False,
             'coverage_state': document['coverage_state'], 'open_gaps': document['open_gaps']}
    return [row], [anchor], scope


def read_pointer(evidence, task_id, reference):
    from plumb.kernel.port_gate import _validate_interface_location_json

    raw = evidence.read_bytes(task_id, reference)
    document = json.loads(raw.decode('utf-8'))
    problems = _validate_interface_location_json('route_registry', raw)
    if (problems or not isinstance(document, dict)
            or not isinstance(document.get('sample_interface_id'), str)
            or not document['sample_interface_id'].strip()):
        raise MaterialInputProblem('Accepted interface pointer has no usable provenance anchor: '
                                   + '; '.join(problems), code='provenance_anchor_missing')
    return document


def _source_identities(slots):
    fields = ('packet_id', 'task_id', 'work_order_id', 'session_id', 'delivery_id', 'epoch', 'generation')
    return [{**{key: packet[key] for key in fields}, 'slot': name}
            for name, packets in sorted(slots.items()) for packet in packets]


def frozen_port_inputs(store, work):
    """An accepted frozen baseline survives supersession, but never explicit invalidation."""
    slots, missing = {}, []
    for source in work.artifact_contract['static_audit']['source_packets']:
        stored = store._repo.load('port_packets', source['packet_id'])
        packet = stored[0] if stored else None
        if (packet is None or packet['status'] not in ('accepted', 'superseded')
                or any(packet.get(key) != value for key, value in source.items() if key != 'slot')):
            missing.append('Frozen accepted source is unavailable: ' + source['packet_id'])
            continue
        slots.setdefault(source['slot'], []).append(packet)
    return slots, missing
