"""Project one command's result without presenting earlier observations as its evidence."""


def operation_details(tool, arguments, result):
    return {'tool': tool, 'command': arguments.get('command'),
            'exit_code': result.get('exit_code'),
            'error': result.get('error') or result.get('stderr') or ''}


def legacy_operation_events(store, task_id, events):
    candidates = [row for row in events if row.get('kind') == 'environment_progress'
                  and row.get('stage') == 'execution' and 'operation' not in row
                  and row.get('phase') in ('failed', 'succeeded', 'cancelled')]
    if not candidates:
        return {}
    calls = {row['result'].get('host_observation_id'): row
             for _, row, _ in store._repo.list_collection('host_tool_calls', task_id=task_id)
             if row['status'] == 'finished' and not row.get('reused_from')}
    projections = {}
    for event in candidates:
        # Without an exact receipt, old cumulative references cannot identify this operation.
        projections[event['id']] = {'evidence_ids': []}
        # Old events appended this operation last. Check ownership and generation, never guess
        # from the command text or replace the persisted append-only event.
        reference = next(reversed(event.get('evidence_ids', [])), None)
        call = calls.get(reference)
        if not call or call.get('work_order_id') != event.get('work_order_id'):
            continue
        if (call.get('environment_generation') != event.get('generation', 0) - 1
                or call['result'].get('status') != event['phase']):
            continue
        projections[event['id']] = {'evidence_ids': [reference],
            'operation': operation_details(call['name'], call['arguments'], call['result'])}
    return projections
