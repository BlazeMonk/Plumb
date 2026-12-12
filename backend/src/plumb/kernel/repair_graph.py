"""Read current blocking relations without creating another persisted scheduler."""

from plumb.contracts.prerequisite import ACTIVE, COLLECTION

ACTIVE_RESOLVER_STATUSES = frozenset({'pending', 'waiting', 'running', 'paused'})


def blocking_edges(store, task_id, gaps):
    works = {row.record.work_order_id: row.record for row in store.list_work_orders(task_id)
             if row.record.status in ACTIVE_RESOLVER_STATUSES}
    edges = {identifier: set(work.depends_on).intersection(works) for identifier, work in works.items()}
    for _, request, _ in store._repo.list_collection(COLLECTION, task_id=task_id):
        if request.get('superseded_by') or request['status'] not in ACTIVE:
            continue
        consumer, producer = request['consumer_work_order_id'], request['producer_work_order_id']
        if consumer in works and producer in works:
            edges[consumer].add(producer)
    for gap in gaps:
        consumer = gap['consumer_work_order_id']
        if consumer in works:
            edges[consumer].update(identifier for identifier in active_resolvers(gap) if identifier in works)
    return edges


def active_resolvers(gap):
    identifiers = [row['work_order_id'] for row in gap.get('legacy_request_resolvers', ())
                   if row['status'] in ACTIVE_RESOLVER_STATUSES]
    if gap.get('resolver_status') in ACTIVE_RESOLVER_STATUSES:
        identifiers.append(gap['resolver_work_order_id'])
    return tuple(dict.fromkeys(identifiers))


def path_between(edges, start, destination):
    pending, visited = [(start, [start])], set()
    while pending:
        identifier, path = pending.pop()
        if identifier == destination:
            return path
        if identifier in visited:
            continue
        visited.add(identifier)
        pending.extend((upstream, [*path, upstream]) for upstream in sorted(edges.get(identifier, ())))
    return []


def assignment_cycles(store, task_id, gaps, assignments, verdicts):
    edges = blocking_edges(store, task_id, gaps)
    proposal_nodes = {}
    for _, row in assignments:
        index = row['work_order_index']
        node = f'proposal[{index}]'
        proposal_nodes[node] = index
        edges.setdefault(node, set()).update(verdicts[index].proposal.depends_on)
        edges.setdefault(row['consumer_work_order_id'], set()).add(node)
    problems = []
    for row_index, row in assignments:
        consumer = row['consumer_work_order_id']
        path = path_between(edges, f'proposal[{row["work_order_index"]}]', consumer)
        if path:
            indexes = sorted({proposal_nodes[node] for node in path if node in proposal_nodes})
            problems.append((row_index, indexes, [consumer, *path]))
    return problems


def gap_key(row):
    return {key: row[key] for key in ('consumer_work_order_id', 'request_id', 'gap_id')}


def routing_view(store, rows):
    by_consumer = {}
    for row in rows:
        by_consumer.setdefault(row['consumer_work_order_id'], []).append(row)
    result = []
    for row in rows:
        resolver = store.load_work_order(row['resolver_work_order_id']) if row['resolver_work_order_id'] else None
        children = [child for identifier in active_resolvers(row) for child in by_consumer.get(identifier, ())]
        result.append({**row, 'routeable': not active_resolvers(row),
            'resolver_expert_id': resolver.record.expert_id if resolver else '',
            'resolver_waiting_for': resolver.record.waiting_for if resolver else '',
            'resolver_wait_reason': resolver.record.wait_reason if resolver else '',
            'resolver_gap_keys': [gap_key(child) for child in children],
            'leaf_gap_keys': _leaf_keys(row, by_consumer)})
    return result


def _leaf_keys(row, by_consumer):
    pending, visited, leaves = [row], set(), []
    while pending:
        gap = pending.pop()
        identity = tuple(gap_key(gap).values())
        if identity in visited:
            continue
        visited.add(identity)
        resolvers = active_resolvers(gap)
        if not resolvers:
            leaves.append(gap_key(gap))
        pending.extend(child for identifier in resolvers for child in by_consumer.get(identifier, ()))
    return leaves
