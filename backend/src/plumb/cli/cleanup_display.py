"""Display cleanup ownership separately from active research and operator cancellation."""


def display_status(state):
    cleanup = state.get('cleanup_pending')
    stopped = state.get('status') in ('cancelling', 'pausing')
    owned = cleanup and cleanup['blocked'] and not cleanup.get('dependency_only')
    return 'cleanup_pending' if stopped and owned else state.get('status')


def display_work_status(status, task_status):
    return 'cleanup_pending' if status == 'running' and task_status in ('pausing', 'cancelling') else status


def cleanup_text(state):
    cleanup = state.get('cleanup_pending')
    if not cleanup:
        return ''
    lines = [cleanup['reason'], cleanup['ownership_note']]
    for operation in cleanup['operations']:
        owner = ' · ' + operation['node_id'] if operation.get('node_id') else ''
        task = f'所属任务：{operation["task_id"]}；' if operation.get('task_id') else ''
        lines.append(f'清理未确认操作：{operation["operation_id"]} · {operation["operation"]}{owner}'
                     f'（{task}记录状态：{operation["status"]}）。')
    if cleanup['session_ids']:
        lines.append('清理待确认的会话：' + '、'.join(cleanup['session_ids']) + '。')
    lines.append(cleanup['recovery'])
    return '\n'.join(lines)
