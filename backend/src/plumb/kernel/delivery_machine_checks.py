"""Evaluate frozen author machine contracts before the settlement write lock."""


def machine_gate_checks(work, artifacts, evidence, task_id, *, produced_evidence=()):
    checks = []
    enabled = False
    if work.artifact_contract.get('static_audit'):
        from plumb.kernel.static_audit_validation import static_audit_gate_checks

        enabled = True
        checks.extend(static_audit_gate_checks(
            work, artifacts, evidence, task_id, produced_evidence=produced_evidence))
    if work.artifact_contract.get('delivery_repair_source'):
        from plumb.kernel.delivery_repair_checks import delivery_repair_source_checks

        enabled = True
        checks.extend(delivery_repair_source_checks(work, artifacts, evidence, task_id))
    if work.artifact_contract.get('dynamic_verification'):
        from plumb.kernel.dynamic_verification_validation import dynamic_verification_gate_checks

        enabled = True
        checks.extend(dynamic_verification_gate_checks(work, artifacts, evidence, task_id))
    # None requests the ordinary gate path; an empty tuple is a completed machine check.
    return tuple(checks) if enabled else None
