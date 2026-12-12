"""Read-only material navigation derived from the same packets consumed by experts."""

from plumb.kernel.material_input_contract import PORT_INPUTS


def material_navigation(store, task_id):
    from plumb.kernel.port_bus import list_packets
    from plumb.kernel.port_publication import current_dag_epoch

    task = store.load_task(task_id).record
    epoch = current_dag_epoch(store, task_id)
    packets = []
    for packet in list_packets(store, task_id, include_inactive=True):
        body = packet.as_dict()
        packets.append({key: body[key] for key in
                        ('packet_id', 'port_type', 'producer_expert_id', 'status', 'epoch', 'generation')})
        packets[-1].update(current=body['status'] == 'accepted', current_epoch=body['epoch'] == epoch,
            source={key: body[key] for key in ('task_id', 'work_order_id', 'session_id', 'delivery_id')},
            coverage=body['summary_meta'],
            artifacts=[{key: row[key] for key in ('artifact_ref', 'relative_path')}
                       for row in body['artifacts']])
    return {'authority': PORT_INPUTS, 'task_id': task_id, 'product_id': task.product_id,
            'epoch': epoch, 'read_only': True, 'packets': packets}


def port_material_catalog(store, task_id, evidence=None):
    from plumb.kernel.product_material_index import _catalog_artifacts

    navigation = material_navigation(store, task_id)
    materials = []
    for packet in navigation['packets']:
        if not packet['current']:
            continue
        record = {**packet['source'], 'artifacts': packet['artifacts']}
        materials.append({'source': packet['source'], 'expert_id': packet['producer_expert_id'], 'stage': '',
            'goal': packet['port_type'], 'summary': '', 'evidence_refs': [],
            'packet_id': packet['packet_id'], 'port_type': packet['port_type'],
            'status': packet['status'], 'current': True, 'epoch': packet['epoch'],
            'coverage': packet['coverage'],
            'artifacts': _catalog_artifacts(store, navigation['product_id'], record, evidence),
            'output_absolute_path_hints': []})
    return {**navigation, 'published_index': None, 'accepted_materials': materials}
