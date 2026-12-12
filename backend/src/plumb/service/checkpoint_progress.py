"""Project later checkpoint repairs without changing their original failure receipts."""

import json


_STAGES = {'identified': 'material_identification', 'material_ready': 'material_preparation',
           'documented': 'install_docs', 'compatible': 'compatibility'}
_IDENTITY = ('product', 'version', 'material_kind', 'remote_directory', 'readable_paths')


def checkpoint_recoveries(events, experts):
    pending, rows = {}, []
    for event in events:
        if event.get('kind') != 'host_tool' or event.get('tool') != 'plumb_environment_record':
            continue
        args = event.get('arguments')
        if not isinstance(args, dict):
            continue  # Historical events without checkpoint arguments cannot establish a repair.
        stage = args.get('stage')
        if (stage not in _STAGES or not event.get('work_order_id') or not event.get('evidence_id')
                or event.get('environment_generation') is None):
            continue
        details = args.get('details') or {}
        identity = json.dumps({field: details.get(field) for field in _IDENTITY}, sort_keys=True)
        key = (event['task_id'], event['work_order_id'], stage, event['environment_generation'],
               identity)
        if event['status'] == 'failed':
            pending.setdefault(key, []).append(event['evidence_id'])
        elif event['status'] == 'succeeded' and key in pending:
            failed = pending.pop(key)
            reference = event['evidence_id']
            rows.append({'id': f'checkpoint-recovered:{reference}', 'phase': 'checkpoint_recovered',
                         'stage': _STAGES[stage], 'work_order_id': event['work_order_id'],
                         'expert_id': experts[event['work_order_id']],
                         'recovered_failure_ids': failed, 'evidence_ids': [*failed, reference],
                         'text': f'同一工单的 {stage} 检查点已由 {reference} 成功记录，'
                                 f'此前 {len(failed)} 次失败已恢复（{", ".join(failed)}）。'
                                 '原始错误和回执保留；检查点恢复不等于部署完成或服务就绪。'})
    return rows
