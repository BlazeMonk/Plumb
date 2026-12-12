"""Resume recorded host changes after provider interruption without executing them twice."""

from plumb.executor.base import ExecutorError
from plumb.kernel.retry_receipts import MUTATING_TOOLS, mutation_receipts
from plumb.kernel.runtime_failures import retry_state
from plumb.service.lab_effects import operation_effect


def recovery_reply(store, owner, name, args, generation):
    if name not in MUTATING_TOOLS:
        return None
    # Read-only runs never participate in mutation replay; retrying them is harmless.
    if name == 'plumb_lab_run' and operation_effect(name, args).source_read:
        return None
    work = store.load_work_order(owner.work_order_id).record
    state = retry_state(store, owner.task_id, work)
    if not state or state.get('resolved') or state.get('active_session_id') != owner.session_id:
        return None
    chain = state.get('recovery_sessions', [])
    matches = [row for row in mutation_receipts(store, owner.task_id, owner.work_order_id, chain)
               if row['name'] == name and row['arguments'] == args and not row.get('reused_from')]
    if not matches:
        return None
    if any(row['status'] != 'finished' or row['result'].get('cleanup_confirmed') is False for row in matches):
        raise ExecutorError('Previous host operation outcome is unconfirmed; inspect it before retrying.',
                            cleanup_confirmed=False)
    prior = max(matches, key=lambda row: (
        chain.index(row['session_id']), int(row['result']['host_observation_id'].rsplit('-', 1)[-1])))
    result = prior['result']
    provenance = {'session_id': prior['session_id'], 'call_id': prior['call_id'],
                  'host_observation_id': result.get('host_observation_id')}
    recorded = result.get('environment', {}).get('generation', prior.get('environment_generation'))
    if recorded != generation:
        return {'status': 'blocked', 'cleanup_confirmed': True, 'reused_from': provenance,
                'error': 'Environment changed after this recorded operation. Its historical receipt '
                         'is not current readiness; inspect the new state and revise the plan before rerunning.',
                'evidence_ids': result.get('evidence_ids', []), 'requires_replanning': True}
    return {**result, 'reused_from': provenance,
            'recovery_note': 'Previously completed operation; original receipt reused, no operation executed.'}
