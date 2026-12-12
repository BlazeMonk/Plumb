"""The host's read-only Goal assessment, using the existing Session/Delivery lifecycle."""

from dataclasses import replace

HOST_ID = 'conductor'
STAGE = 'host:goal_verification'
SCOPE = 'goal_verification'
LEGACY_PROTOCOL = 'plumb.goal-verification/v1'
PROTOCOL = 'plumb.goal-verification/v2'
PROTOCOLS = (LEGACY_PROTOCOL, PROTOCOL)
REQUESTED = 'goal_verification_requested'
EMPTY_FIELDS = (
    'findings', 'evidence_produced', 'artifacts', 'artifact_refs', 'exit_gate_coverage',
    'material_dependencies', 'prerequisite_requests', 'external_input_requests',
    'runtime_prerequisite_gaps', 'host_control_waits',
)
INSTRUCTIONS = """# Host Goal assessment

This is a host protocol role, not a supplied research expert or a target-machine replay.
Independently assess every original user criterion from the frozen assigned evidence.
Read the originals. Prior reports and accepted submissions are claims with provenance,
not proof that their conclusions hold. Process records prove only the recorded process.
Where a criterion requires a domain replay, use its applicable independent evidence;
missing proof means unresolved or unmet, never infer success from author status.

Use only the local session reader. Do not investigate targets, create observations,
stage files, request capabilities, or spawn research. Return the structured Delivery
directly; the host archives it. There are no expert file-production or exit-gate items.
Cover every frozen criterion exactly once, citing only taskpack.inputs originals.
Return status=complete when the assessment is complete, including a valid negative
or unresolved assessment. Put concrete remaining gaps in open_items and reasons.
Keep all research/output/request arrays empty. An assessment can finish while the
original Goal remains unmet. Do not weaken the original criteria or declare achieved.
"""


def is_goal_review(work):
    return bool(work and getattr(work, 'expert_id', '') == HOST_ID
                and getattr(work, 'research_stage', '') == STAGE
                and getattr(work, 'acceptance_scope', '') == SCOPE
                and getattr(work, 'artifact_contract', {}).get('goal_verification') in PROTOCOLS)


def profile(work):
    return {'expert_id': HOST_ID, 'host_protocol': work.artifact_contract['goal_verification'], 'path': ''}


def policy():
    return {'acceptance': (), 'budget': {}, 'exit_gate': {}, 'artifacts': {},
            'forbidden': (), 'subagents': False}


def request_for_work(store, work):
    return next((row for row in store.list_events(work.task_id, kinds=(REQUESTED,))
                 if row['work_order_id'] == work.work_order_id), None)


def audit_context(store, work):
    request = request_for_work(store, work)
    return {'purpose': request['protocol'], 'authority': request['authority'],
            'source_packets': request['source_packets'],
            'process_snapshot_ref': request.get('process_snapshot_ref'),
            'content_role': 'frozen_host_process_state_not_research_proof'}


def authority(task):
    return {'goal': task.goal, 'criteria': list(task.goal_criteria),
            'scope': task.scope, 'mode': task.mode, 'read_roots': list(task.read_roots)}


def admission_problem(store, work):
    if work.research_stage != STAGE and work.acceptance_scope != SCOPE:
        return ''
    request = request_for_work(store, work)
    if (not is_goal_review(work) or not request or request.get('protocol') not in PROTOCOLS
            or work.artifact_contract['goal_verification'] != request['protocol']):
        return 'Host Goal assessment requires its registered, versioned host contract.'
    if (list(work.inputs) != request['inputs'] or list(work.acceptance) != request['criteria']
            or work.expert_exit_gate or work.targets):
        return 'Host Goal assessment no longer matches its frozen inputs, criteria or read-only contract.'
    return ''


def restrict_request(request):
    return replace(request, network_access=False, documentation_search=False,
                   allowed_read_roots=(request.session_dir,))


def restrict_schema(schema, work):
    schema['description'] += '; ' + work.artifact_contract['goal_verification']
    for name in EMPTY_FIELDS:
        if name in schema['properties']:
            schema['properties'][name]['maxItems'] = 0
    return schema


def prompt(taskpack_text):
    return INSTRUCTIONS + '\nFrozen TaskPack:\n' + taskpack_text


def assess(delivery, work, evidence, store):
    from plumb.kernel import gates

    if problem := admission_problem(store, work):
        return gates.GateOutcome(gates.BLOCKED, problem)
    if any(getattr(delivery, name, ()) for name in EMPTY_FIELDS):
        return gates.GateOutcome(gates.BLOCKED, 'Goal assessment cannot create research or request work.')
    if (len(delivery.goal_coverage) != len(work.acceptance)
            or {item.criterion_id for item in delivery.goal_coverage} != set(work.acceptance)):
        return gates.GateOutcome(gates.BLOCKED, 'Goal assessment must cover every original criterion exactly once.')
    if any(ref not in work.inputs for item in delivery.goal_coverage for ref in item.evidence_ref):
        return gates.GateOutcome(gates.BLOCKED, 'Goal assessment may cite only its frozen assigned evidence.')
    if problem := gates._check_evidence(delivery, evidence, work.task_id):
        return problem
    if delivery.status not in ('complete', 'completed', 'partial', 'unresolved', 'blocked'):
        return gates.GateOutcome(gates.BLOCKED, 'Goal assessment must report a completed assessment or specific gaps.')
    if any(not item.reason.strip() for item in delivery.goal_coverage):
        return gates.GateOutcome(gates.BLOCKED, 'Every Goal assessment needs its evidence-backed reason or gap.')
    failures = [f'{item.criterion_id}: {item.reason}' for item in delivery.goal_coverage
                if item.verdict != 'met']
    if not failures and delivery.status not in ('complete', 'completed'):
        return gates.GateOutcome(gates.BLOCKED, 'A blocked or partial assessment must identify its original-criterion gap.')
    return gates.GateOutcome(gates.PARTIAL if failures else gates.ACCEPTED,
        '\n'.join(failures) or 'Independent Goal assessment found every original criterion met.',
        audit_complete=True)


def cleanup_confirmed(store, task_id, evidence, *, work_ids=None, include_applications=True):
    from plumb.kernel import statuses
    from plumb.kernel.retry_receipts import recovery_blocker
    from plumb.persistence.session_runtime import SessionRuntime

    sessions = [body for _, body, _ in store._repo.list_collection('sessions', task_id=task_id)
                if work_ids is None or body['work_order_id'] in work_ids]
    if evidence is None or any(row['status'] == statuses.SESSION_RUNNING for row in sessions):
        return False
    session_ids = {row['session_id'] for row in sessions}
    if any(not SessionRuntime(evidence, task_id, sid).cleanup_receipt()['cleanup_confirmed']
           for sid in session_ids):
        return False
    collections = ('application_resources', 'lab_operations') if include_applications else ('lab_operations',)
    for collection in collections:
        if any(not row.get('cleanup_confirmed') for _, row, _ in
               store._repo.list_collection(collection, task_id=task_id)
               if work_ids is None or row.get('session_id') in session_ids):
            return False
    return not any(recovery_blocker(store, task_id, row['work_order_id'], session_ids)
                   for row in sessions)
