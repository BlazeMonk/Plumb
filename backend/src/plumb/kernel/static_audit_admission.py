"""Record unavailable static inputs before claiming an execution attempt."""

from plumb.kernel.static_audit_contract import bind_cross_class_integrity_snapshot
from plumb.kernel.material_input_state import block_material_input
from plumb.persistence.write_gate import RepositoryBusy


def bind_claim_inputs(store, evidence, ids, stored):
    work = stored.record
    try:
        return bind_cross_class_integrity_snapshot(store, evidence, ids, work)
    except (RepositoryBusy, InterruptedError):
        raise  # Preserve scheduler contention and cancellation paths, not input blockers.
    except (OSError, ValueError) as error:
        # A missing accepted input is a concrete work blocker, not a model failure.
        # Record it before spending an attempt or interrupting unrelated claimed work.
        reason = f'Static audit inputs are unavailable: {error}'
        block_material_input(store, ids, stored, kind='static_audit_inputs_blocked',
                             waiting_for='static_materials_unavailable', reason=reason, problem=error)
        return None
