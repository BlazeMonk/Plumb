"""Expose completed host observations separately from accepted research conclusions."""

_LABELS = {'inspect': '远程目录检查', 'material': '归档检查', 'material_index': '归档检查', 'read': '远程文件读取'}
_STATES = {'succeeded': '已返回', 'cancelled': '已取消', 'failed': '失败'}
_EXECUTION_LABELS = {'run': '实验节点命令', 'prepare': '实验节点准备', 'upload': '实验节点上传'}


def execution_progress(store, task_id, *, states=None):
    operations = store._repo.list_collection('lab_operations', task_id=task_id)
    rows = []
    for _identifier, operation, _revision in sorted(operations, key=lambda row: row[1]['created_at']):
        kind, status = operation['operation'], operation['status']
        if status == 'running' and kind in _EXECUTION_LABELS and states and operation.get('intent_evidence_id'):
            if fact := states.get(operation['operation_id']):
                rows.append(_running_operation(operation, fact))
                continue
        reference = operation.get('receipt_evidence_id')
        visible = kind in _LABELS or kind in _EXECUTION_LABELS and status in ('failed', 'cancelled')
        if not visible or status not in _STATES or not reference:
            continue
        material = operation.get('material', {})
        text = {**_LABELS, **_EXECUTION_LABELS}[kind] + _STATES[status]
        if status == 'succeeded' and material.get('inspection_complete') is False:
            text = '归档检查仅取得部分结果'
        details = material.get('limitations', [])
        if reason := operation.get('error') or operation.get('stderr'):
            details = [reason]
        if status == 'failed' and operation.get('exit_code') is not None:
            details = [f'退出码：{operation["exit_code"]}', *details]
        if operation.get('cleanup_confirmed') is False:
            details = [*details, f'操作 {operation["operation_id"]} 的清理尚未确认。']
        rows.append({'operation_id': operation['operation_id'],
                     'work_order_id': operation.get('work_order_id'), 'status': status,
                     'cleanup_confirmed': operation.get('cleanup_confirmed'),
                     'text': text, 'details': details, 'evidence_id': reference})
    return rows


def _running_operation(operation, fact):
    active = fact['state'] == 'active'
    return {'operation_id': operation['operation_id'],
            'work_order_id': operation.get('work_order_id'), 'status': operation['status'],
            'cleanup_confirmed': operation.get('cleanup_confirmed'),
            'text': _EXECUTION_LABELS[operation['operation']] + ('执行中' if active else '待核对'),
            'details': [fact['reason']], 'evidence_id': operation.get('intent_evidence_id')}
