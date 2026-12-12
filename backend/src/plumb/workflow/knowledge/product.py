"""Product research promotion preserves version, source evidence and independent receipts."""

import json

from plumb.kernel.vuln_ledger import STATE_INDEPENDENTLY_CONFIRMED, STATE_REFUTED
from plumb.workflow.dag_engine import registration
from plumb.workflow.knowledge.records import ACTIVE_STATES, KnowledgeNote
from plumb.workflow.knowledge.service import KnowledgeService
from plumb.workflow.knowledge.store import KnowledgeStore


def version_scope(config):
    return json.dumps(sorted((config['task_id'], item['artifact_id'], item['evidence_id'],
                              item['path'], item['version'])
                             for item in config['manifest']['artifacts']), ensure_ascii=False)


def knowledge(*, store, evidence, task_id, query=''):
    config = registration(store, task_id)
    if config is None:
        raise ValueError('Knowledge queries require an imported product research task.')
    task = store.load_task(task_id).record
    ledger = KnowledgeStore(store._repo)
    facts = ledger.search(query, product_id=task.product_id, version=version_scope(config))
    history = [row for _key, row, _revision in store._repo.list_collection('knowledge_audit')
               if row['fact']['product_id'] == task.product_id
               and row['fact']['applicable_version'] == version_scope(config)]
    return {'task_id': task_id, 'simulation': True, 'facts': [fact.as_dict() for fact in facts],
            'history': history}


def historical_input(store, evidence, task_id):
    """Historical conclusions are labeled context, never automatically current-version facts."""
    reference = 'product-history'
    if evidence.exists(task_id, reference):
        return reference
    product_id = store.load_task(task_id).record.product_id
    facts = [fact.as_dict() for fact in KnowledgeStore(store._repo).facts()
             if fact.product_id == product_id and fact.status in ACTIVE_STATES]
    context = {'simulation': True, 'applicability': 'unverified_for_current_snapshot',
               'constraint': 'Historical assessments require fresh evidence before use on this task.',
               'facts': facts}
    evidence.put(task_id, reference, json.dumps(context, ensure_ascii=False, indent=2).encode(),
                 kind='historical_knowledge_context')
    return reference


def knowledge_action(*, store, evidence, ids, task_id, action, payload):
    required = {'promote': ('candidate_id',), 'freeze': ('fact_id', 'version'),
                'retract': ('fact_id', 'reason')}
    if action not in required or not isinstance(payload, dict):
        raise ValueError('Knowledge action must be promote, freeze or retract with an object payload.')
    if any(not isinstance(payload.get(key), str) or not payload[key].strip() for key in required[action]):
        raise ValueError(f'Knowledge {action} requires non-empty {required[action]}.')
    with store.transaction() as transaction:
        return _knowledge_action(transaction, evidence, ids, task_id, action, payload)


def _knowledge_action(store, evidence, ids, task_id, action, payload):
    config = registration(store, task_id)
    if config is None:
        raise ValueError('Knowledge actions require an imported product research task.')
    task = store.load_task(task_id).record
    ledger = KnowledgeStore(store._repo)
    service = KnowledgeService(store=ledger, evidence_store=evidence, evidence_task_id=task_id)
    if action == 'promote':
        return _promote(store, service, ids, task, config, payload['candidate_id']).as_dict()
    fact = ledger.load_fact(payload['fact_id'])
    if fact is None or fact.record.product_id != task.product_id:
        raise ValueError('Fact does not belong to this product.')
    if fact.record.applicable_version != version_scope(config):
        raise ValueError('Fact belongs to a different artifact version.')
    if action == 'freeze':
        return service.freeze(fact.record.fact_id, payload['version']).as_dict()
    if action == 'retract':
        return service.retract(fact.record.fact_id, payload['reason']).as_dict()
    raise ValueError('Knowledge action must be promote, freeze or retract.')


def _promote(store, service, ids, task, config, candidate_id):
    matches = [
        body for _rid, body, _rev in store._repo.list_collection('vuln_ledger', task_id=task.task_id)
        if body.get('point_id') == candidate_id or body.get('vuln_key') == candidate_id
    ]
    if len(matches) != 1:
        raise ValueError('Candidate is not an accepted product discovery.')
    entry = matches[0]
    state = entry.get('state', '')
    if state not in (STATE_INDEPENDENTLY_CONFIRMED, STATE_REFUTED):
        raise ValueError('Promotion requires consistent independent accepted assessments.')
    history = entry.get('history') or []
    source_deliveries = tuple(dict.fromkeys(
        str(ev.get('delivery_id')) for ev in history if ev.get('delivery_id')
    )) or (str(entry.get('last_delivery_id', '')),)
    refs = tuple(dict.fromkeys(str(ref) for ref in (entry.get('evidence_refs') or ()) if ref))
    verdict = 'confirmed' if state == STATE_INDEPENDENTLY_CONFIRMED else 'refuted'
    note = KnowledgeNote(
        note_id=f'{task.task_id}-{entry["point_id"]}',
        subject=f"{entry['source_expert_id']}: {entry.get('target_ref') or entry['point_id']}",
        statement=f'simulation {verdict}: {entry.get("marker") or entry["point_id"]}',
        evidence_ids=refs,
        applicable_version=version_scope(config),
        product_id=task.product_id,
        task_id=task.task_id,
        source_deliveries=source_deliveries,
        kind='simulation_assessment',
    )
    existing = service._store.load_fact(note.note_id)
    return existing.record if existing else service.promote(note)
