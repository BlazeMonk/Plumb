"""A task keeps the execution contract chosen at its creation across process restarts."""

KIND = 'research_execution_contract'
CONTRACT = 'research-start-v1'


def bind(store, task, now):
    # Ordinary research has outcome criteria too; only goal_criteria enables Goal convergence.
    store.append_event(f'research-contract-{task.task_id}', {
        'kind': KIND, 'task_id': task.task_id, 'contract': CONTRACT,
        'goal': task.goal, 'outcome_criteria': list(task.goal_criteria) or [task.goal],
        'goal_mode': bool(task.goal_criteria), 'created_at': now, 'recorded_at': now,
        'planning_contract_version': 6,
        'simulation': True,
    })


def contract_for(store, task_id):
    return next(iter(store.list_events(task_id, kinds=(KIND,))), None)


def enabled(store, task_id):
    contract = contract_for(store, task_id)
    return contract is not None and contract['contract'] == CONTRACT
