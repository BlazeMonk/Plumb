"""Choose one material authority without consulting mutable product navigation files."""

PORT_INPUTS = 'accepted-ports/v1'
LEGACY_STATIC = 'accepted-archive/v1'
PORT_STATIC_BRIDGE = 'accepted-port-static/v1'
LEGACY_PRODUCT = 'legacy-product-index/v1'


def material_input_mode(store, work):
    from plumb.kernel.port_publication import has_port_bus

    static = work.artifact_contract.get('static_audit', {})
    if static.get('schema'):
        # Even an unstarted historical author owns its checker and coverage contract.
        return static.get('materials_binding', LEGACY_STATIC)
    if work.port_bindings or has_port_bus(store, work.task_id):
        return PORT_INPUTS
    return LEGACY_PRODUCT


def uses_port_inputs(store, work):
    return material_input_mode(store, work) in (PORT_INPUTS, PORT_STATIC_BRIDGE)


def consumable_packets(consumer, packets, provisional_claims_only):
    if not provisional_claims_only:
        return packets
    return [packet for packet in packets if packet.status == 'accepted'
            or _provisional_review_claim(consumer, packet)]


def _provisional_review_claim(consumer, packet):
    """A machine-passing claim may be reviewed; it is not accepted baseline material."""
    from plumb.contracts.io_registry import EXPERT_IO_REGISTRY, PortType

    producer = EXPERT_IO_REGISTRY.get(packet.producer_expert_id)
    if consumer.expert_id == 'dynamic_prober':
        return packet.port_type == PortType.STATIC_CANDIDATE_BUNDLE.value
    if not consumer.blind_input_isolation or producer is None:
        return False
    return (producer.review.reviewer_expert_id == consumer.expert_id
            and any(slot.port_type.value == packet.port_type and slot.requirement == 'conditional'
                    for slot in consumer.inputs))


def resolve_material_inputs(store, work, *, bindings=None):
    from plumb.kernel.port_bus import resolve_inputs_for_expert

    if material_input_mode(store, work) == PORT_STATIC_BRIDGE:
        from plumb.kernel.static_audit_port_bridge import frozen_port_inputs

        return frozen_port_inputs(store, work)
    return resolve_inputs_for_expert(store, work.task_id, work.expert_id,
        work.port_bindings if bindings is None else bindings, work_order_id=work.work_order_id,
        provisional_claims_only=True)
