"""Name the immutable submission separately from the reviewing work order."""

import json

from plumb.kernel.delivery_identity import submitted_output
from plumb.kernel.audit_citations import citation_contract
from plumb.kernel.goal_review import audit_context as goal_context, is_goal_review
from plumb.contracts.deployment_policy import policy_for
from plumb.kernel.static_audit_shared import (
    STATIC_AUDIT_REVIEW_MODE,
    STATIC_AUDIT_CHECKPOINT_PROJECTION,
    is_catalog_static_review,
)

def prepare_audit_context(work, store, directory, *, evidence=None):
    if is_goal_review(work):
        return goal_context(store, work)
    if not work.exit_review_for:
        return {}
    source = store.load_work_order(work.exit_review_for).record
    delivery = next(row for row in store.list_deliveries_for_work_order(work.exit_review_for)
                    if row['delivery_id'] == work.exit_review_delivery)
    session = store.load_session(delivery['session_id'])
    version = delivery.get('delivery_contract_version', session.record.delivery_contract_version if session else 1)
    acceptance = delivery.get('acceptance_items', list(session.record.acceptance_items) if session else [])
    output = submitted_output(delivery, contract_version=version)
    root = directory / 'audit'
    root.mkdir()
    path = root / 'source-delivery.json'
    path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding='utf-8')
    # Self-checks are part of the submitted claims, never new observations or permission
    # to read unrelated authors' analyses. Archived artifact bytes are assigned separately.
    submission = {key: value for key, value in output.items() if key != 'artifacts'}
    context = {'review_work_order_id': work.work_order_id,
            'source_work_order_id': source.work_order_id,
            'source_expert_id': source.expert_id,
            'source_deployment_policy': policy_for(store, source.task_id),
            'source_delivery_id': delivery['delivery_id'],
            'source_session_id': delivery['session_id'],
            'source_delivery_contract_version': version,
            'source_acceptance_items': acceptance,
            'source_attempt': delivery['attempt'],
            'source_delivery_path': 'audit/source-delivery.json',
            'source_goal': source.goal,
            'source_acceptance': [row['text'] for row in acceptance] if acceptance else list(work.acceptance),
            'source_exit_gate': work.expert_exit_gate,
            'source_artifact_contract': source.artifact_contract,
            'source_dependency_inputs': list(source.dependency_inputs),
            'source_submission': submission, 'submitted_files': delivery.get('artifacts', []),
            **_correction_context(delivery, root, work.task_id, evidence),
            'citation_contract': citation_contract(work),
            'content_role': 'submission_under_review_not_independent_evidence',
            'simulation': True}
    context.update(_report_reads(store, source, root))
    _catalog_context(context, work, source, delivery)
    return context


def _catalog_context(context, work, source, delivery):
    if not is_catalog_static_review(work):
        return
    static = source.artifact_contract.get('static_audit', {})
    context.update({
        'source_review_mode': STATIC_AUDIT_REVIEW_MODE,
        'source_machine_check_result': _machine_check_projection(delivery.get('checks', ())),
        'source_static_contract': {key: static.get(key) for key in STATIC_AUDIT_CHECKPOINT_PROJECTION},
        'source_dependency_inputs': [],
    })
    context.pop('source_artifact_contract', None)


def _report_reads(store, source, root):
    from plumb.kernel.goal_process_facts import source_reads

    if source.expert_id != 'report_writer':
        return {}
    (root / 'source-reads.json').write_text(json.dumps(
        source_reads(store, source.task_id, {source.work_order_id}), ensure_ascii=False, indent=2), encoding='utf-8')
    return {'source_read_facts': {
        'path': 'audit/source-reads.json',
        'meaning': 'Host-recorded read selections and receipt IDs; a read receipt proves only '
                   'the returned selection, not full-file consumption or research truth. '
                   'Check actual original-consumption claims against these facts.'}}


def _machine_check_projection(checks):
    rows = tuple(checks) if isinstance(checks, (list, tuple)) else ()
    verdicts = [row.get('verdict') if isinstance(row, dict) else 'invalid' for row in rows]
    return {'executed': bool(rows), 'check_count': len(rows),
            'unmet_count': sum(value != 'met' for value in verdicts),
            'machine_complete': bool(rows) and all(value == 'met' for value in verdicts),
            'checks': rows}


def _correction_context(delivery, root, task_id, evidence):
    provenance = delivery.get('correction_provenance')
    if not provenance:
        return {}
    paths = {}
    if evidence is not None:
        for key, name in (('original_ref', 'original-delivery.json'),
                          ('patch_ref', 'author-correction.json'), ('wire_ref', 'correction-wire.txt')):
            (root / name).write_bytes(evidence.read_bytes(task_id, provenance[key]))
            paths[key] = 'audit/' + name
    return {'source_correction': {**provenance, 'paths': paths,
            'meaning': 'Source submission is assembled from the frozen original and explicit author '
                       'field replacements. Original, patch and wire reply are review subjects, not '
                       'independent evidence or an accepted conclusion.'}}
