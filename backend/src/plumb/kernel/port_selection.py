"""Pure selection rules shared by plan admission, claim and physical port mounting."""

SETTLED_CANDIDATE_STATES = frozenset({
    'DYNAMIC_EXISTS', 'INDEPENDENTLY_CONFIRMED', 'EXPORTED_0DAY',
    'NOT_REPRODUCED', 'REFUTED', 'WITHDRAWN',
})
PROBER_SELECTION_FIELDS = frozenset({'packet_ids', 'unverified_vuln_keys'})
PROBER_HOST_FIELDS = frozenset({'batch_keys_digest', 'independent_reason'})


def select_packets(candidates, selector, *, allow_empty=False):
    """An explicit selection must resolve completely; omission is handled by the caller."""
    if allow_empty and selector == []:
        return [], ''
    if selector in ('all', 'latest', 'latest_active'):
        return list(candidates), ''
    if isinstance(selector, str) and selector.strip():
        for prefix, field in (('from_work:', 'work_order_id'), ('from:', 'work_order_id'),
                              ('producer:', 'producer_expert_id')):
            if selector.startswith(prefix):
                value = selector[len(prefix):]
                selected = [row for row in candidates if value and row[field] == value]
                return selected, '' if selected else f'selector {selector!r} has no active packet'
        identifiers = [selector.removeprefix('packet:')]
    elif isinstance(selector, (list, tuple)) and selector and all(
            isinstance(item, str) and item.strip() for item in selector):
        identifiers = [item.removeprefix('packet:') for item in selector]
    else:
        return [], 'selector must be nonempty text or a nonempty array of packet IDs'
    available = {row['packet_id'] for row in candidates}
    missing = sorted(set(identifiers) - available)
    if missing:
        return [], f'selected packet IDs are not active in this slot: {missing!r}'
    return [row for row in candidates if row['packet_id'] in identifiers], ''


def select_input_packets(contract, packets, bindings, *, allow_host_fields=True, allow_empty=False):
    slots = {slot.name: slot for slot in contract.inputs}
    special = PROBER_SELECTION_FIELDS | PROBER_HOST_FIELDS if contract.expert_id == 'dynamic_prober' else set()
    problems = [f'port_bindings.{name}: unknown input slot; choose from {sorted(slots)!r}'
                for name in bindings if name not in slots and name not in special]
    if not allow_host_fields:
        problems.extend(f'port_bindings.{name}: field belongs to host-created verification batches'
                        for name in bindings if name in PROBER_HOST_FIELDS)
    if 'unverified_vuln_keys' in bindings and bindings['unverified_vuln_keys'] is None:
        problems.append('port_bindings.unverified_vuln_keys: an explicit candidate selection cannot be null')
    selected = {}
    for name, slot in slots.items():
        candidates = [row for row in packets if row['port_type'] == slot.port_type.value]
        if name in bindings:
            candidates, problem = select_packets(candidates, bindings[name], allow_empty=allow_empty)
            if problem:
                problems.append(f'port_bindings.{name}: {problem}')
        if name == 'static_candidates' and 'packet_ids' in bindings:
            candidates, problem = select_packets(candidates, bindings['packet_ids'])
            if problem:
                problems.append(f'port_bindings.packet_ids: {problem}')
        selected[name] = candidates
    return selected, problems


def packet_candidate_points(packets):
    points, problems = [], []
    for packet in packets:
        meta = packet.get('summary_meta') or {}
        point_ids = meta.get('point_ids')
        if point_ids is None:
            point_ids = _artifact_point_ids(packet)
        if not point_ids and 'point_ids' not in meta and not _declared_zero(meta):
            problems.append(f"static_candidates packet {packet['packet_id']!r} has no candidate identity inventory")
        for point_id in dict.fromkeys(point_ids):
            source, packet_id = packet['producer_expert_id'], packet['packet_id']
            points.append({'source_expert_id': source, 'packet_id': packet_id, 'point_id': point_id,
                           'qualified_point_id': f'{source}:{packet_id}:{point_id}'})
    return points, problems


def _artifact_point_ids(packet):
    identifiers = []
    for artifact in packet.get('artifacts', ()):
        parts = artifact['relative_path'].lstrip('/').split('/')
        if len(parts) == 3 and parts[0] == 'points' and parts[2] == 'point.json':
            identifiers.append(parts[1])
    return identifiers


def _declared_zero(meta):
    return any(name in meta and meta[name] == 0
               for name in ('candidate_point_count', 'candidate_count'))


def candidate_key(point):
    return f"{point['source_expert_id']}:{point['point_id']}"


def select_candidate_points(points, ledger_rows, requested_keys=None):
    settled = {row.get('vuln_key') or candidate_key(row) for row in ledger_rows
               if row.get('state') in SETTLED_CANDIDATE_STATES}
    requested, problems = _requested_candidate_keys(points, requested_keys)
    if requested_keys is not None:
        settled_requested = sorted({candidate_key(point) for point in points
                                    if point['qualified_point_id'] in requested} & settled)
        if settled_requested:
            problems.append(f'unverified_vuln_keys already have settled verdicts: {settled_requested!r}')
    selected = [point for point in points if candidate_key(point) not in settled
                and (requested_keys is None or point['qualified_point_id'] in requested)]
    return selected, problems


def _requested_candidate_keys(points, selectors):
    if selectors is None:
        return set(), []
    if isinstance(selectors, str):
        selectors = [selectors]
    if not isinstance(selectors, (list, tuple)) or not selectors or any(
            not isinstance(value, str) or not value.strip() for value in selectors):
        return set(), ['unverified_vuln_keys must select a nonempty list of candidate identities']
    selected, problems = set(), []
    for value in selectors:
        exact = [point for point in points if value == point['qualified_point_id']]
        matches = exact or [point for point in points
                            if value in (candidate_key(point), point['point_id'])]
        if len({candidate_key(point) for point in matches}) != 1:
            problems.append(f'unverified_vuln_keys {value!r} must identify one candidate in the selected packets')
        else:
            selected.update(point['qualified_point_id'] for point in matches)
    return selected, problems


def candidate_selection(packets, ledger_rows, requested_keys=None):
    points, problems = packet_candidate_points(packets)
    selected, selection_problems = select_candidate_points(points, ledger_rows, requested_keys)
    return selected, [*problems, *selection_problems]
