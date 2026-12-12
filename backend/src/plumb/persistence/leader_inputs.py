"""Leader advice is assessed by a recorded plan, not by a transport receipt."""

from plumb.persistence.dialogue_state import FINISHED_TASKS


def list_leader_inputs(store, task_id):
    decisions = store.list_decisions(task_id, author='operator')
    lead_decisions = [row for row in decisions if row.get('audience') == 'lead']
    if not lead_decisions:
        return []
    assessments = _assessments(store, task_id)
    recording_reason = leader_input_recording_reason(store, task_id)
    stopped = any(row.get('by') == 'operator' and row.get('disposition') == 'stopped'
                  for row in decisions)
    inputs = []
    for row in lead_decisions:
        identifier = row['input_id']
        item = {'input_id': identifier, 'text': row['note'], 'status': row['input_status']}
        if item['status'] == 'queued' and identifier in assessments:
            item.update(status='assessed', assessment=assessments[identifier])
        elif item['status'] == 'queued' and stopped:
            item['status'] = 'cancelled'
        elif recording_reason and item['status'] in ('queued', 'recorded'):
            item.update(status='recorded', reason=recording_reason)
        inputs.append(item)
    return inputs


def leader_input_recording_reason(store, task_id):
    if store.load_task(task_id).record.status in FINISHED_TASKS:
        return '研究已结束；补充保留为对话上下文，不会自动进入后续任务。'
    # Single-expert debug runs have no open planning turn.
    events = store.list_events(task_id, kinds=('debug_expert_started',))
    if any(row.get('kind') == 'debug_expert_started' for row in events):
        return '当前任务为单专家调试运行，没有自动 Leader 评估；内容仅保存为备注。'
    return ''


def _assessments(store, task_id):
    assessments = {}
    for event in store.list_events(task_id, kinds=('plan',)):
        for item in event.get('input_assessments', ()):
            assessments[item['input_id']] = {
                key: item[key] for key in ('disposition', 'reason', 'next_step')}
    return assessments
