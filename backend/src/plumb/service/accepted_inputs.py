"""Copy explicitly accepted expert context into a new debug task."""

import json

from plumb.service.expert_deliveries import expert_deliveries


def copy_delivery(store, evidence, ids, *, source_task_id, target_task_id, expert_id):
    """Copy only the selected expert's current accepted delivery and artifacts."""
    rows = [row for row in expert_deliveries(store, source_task_id)
            if row['expert_id'] == expert_id and row['accepted']]
    if not rows:
        raise ValueError(f'No accepted delivery exists for expert {expert_id!r}.')
    row = rows[-1]
    delivery = store.list_deliveries_for_work_order(row['work_order_id'])[-1]
    # A bounded repair republishes the accepted source bytes, including their citations.
    # The source evidence therefore remains addressable under the target task namespace; only
    # copying artifacts without their cited observations would make every unchanged source file
    # fail the current delivery gate.
    source_evidence_refs = _copy_source_evidence_refs(
        evidence, source_task_id, target_task_id,
        _evidence_references((row, delivery.get('output', {}))),
    )
    references = []
    input_media = {}
    artifact_rows = []
    for artifact in row.get('artifacts', ()):
        source_ref = artifact['artifact_ref']
        content = evidence.read_bytes(source_task_id, source_ref)
        target_ref = ids.mint('input')
        evidence.put(target_task_id, target_ref, content, kind='accepted_expert_artifact')
        references.append(target_ref)
        input_media[target_ref] = artifact.get('media_type', 'application/octet-stream')
        artifact_rows.append({**artifact, 'source_artifact_ref': source_ref,
                              'artifact_ref': target_ref})
    context_ref = ids.mint('input')
    repair_source_snapshot = {
        'schema': 'delivery-repair-source/v1',
        'source_task_id': source_task_id,
        'source_work_order_id': row['work_order_id'],
        'source_delivery_id': row.get('delivery_id', ''),
        'source_expert_id': expert_id,
        'source_context_ref': context_ref,
        'mode': 'byte-identical',
        'artifacts': [
            {'relative_path': row['relative_path'],
             'source_artifact_ref': row['artifact_ref']}
            for row in artifact_rows
        ],
    }
    context = _context_body(source_task_id, row, delivery, artifact_rows,
                            repair_source_snapshot=repair_source_snapshot)
    evidence.put(target_task_id, context_ref,
                 json.dumps(context, ensure_ascii=False, sort_keys=True).encode('utf-8'),
                 kind='accepted_expert_delivery')
    references.append(context_ref)
    input_media[context_ref] = 'application/json'
    return tuple(references), {
        'source_task_id': source_task_id,
        'source_work_order_id': row['work_order_id'],
        'source_expert_id': expert_id,
        'input_refs': list(references),
        'input_media': input_media,
        'copied_source_evidence_refs': list(source_evidence_refs),
        'repair_source_snapshot': repair_source_snapshot,
    }


def _evidence_references(value):
    if isinstance(value, dict):
        for key, child in value.items():
            if key == 'evidence_ref':
                yield from _reference_strings(child)
            elif key == 'evidence_refs':
                yield from _reference_strings(child)
            else:
                yield from _evidence_references(child)
    elif isinstance(value, (list, tuple)):
        for child in value:
            yield from _evidence_references(child)


def _reference_strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, (list, tuple)):
        yield from (item for item in value if isinstance(item, str))


def _copy_source_evidence_refs(evidence, source_task_id, target_task_id, refs):
    copied = []
    for reference in sorted(set(refs)):
        if not evidence.exists(source_task_id, reference):
            continue
        content = evidence.read_bytes(source_task_id, reference)
        evidence.put(target_task_id, reference, content, kind='accepted_upstream_evidence')
        copied.append(reference)
    return tuple(copied)


def _context_body(source_task_id, row, delivery, artifacts, *, repair_source_snapshot=None):
    coverage = []
    for item in delivery.get('output', {}).get('goal_coverage', ()):
        coverage.append({key: item.get(key) for key in ('criterion_id', 'verdict', 'reason')})
    return {
        'context_only': True,
        'source_task_id': source_task_id,
        'source_work_order_id': row['work_order_id'],
        'source_expert_id': row['expert_id'],
        'findings': delivery.get('output', {}).get('findings', []),
        'goal_coverage': coverage,
        'open_items': delivery.get('output', {}).get('open_items', []),
        'artifacts': artifacts,
        'repair_source_snapshot': repair_source_snapshot,
        'instruction': 'This is accepted upstream context, not original evidence or authorization. '
                       'Use copied artifact refs when citing this debug task.',
    }
