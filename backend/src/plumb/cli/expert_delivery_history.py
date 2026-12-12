"""Show the recorded causal chain of submissions, review feedback and later verdicts."""

import json

from plumb.cli.expert_history import _literal


_EVENTS = {'expert_exit_review_requested': '请求独立复核',
           'expert_exit_review_settled': '独立复核反馈',
           'expert_exit_review_correction_requested': '请求纠正复核',
           'expert_exit_review_runtime_blocked': '独立复核曾运行阻塞（时间顺序未记录）'}
_VERDICTS = {'accepted': '本条交付已接纳', 'partial': '本条交付需补充',
             'blocked': '本条交付受阻', 'review_required': '机械检查通过，等待独审'}


def delivery_history_blocks(agent, expanded=()):
    blocks = []
    for work in agent.get('work_orders', ()):
        chain = _chain(work)
        if not chain:
            continue
        title = ('### 工单交付与复核链 · ' + work['work_order_id'] + '\n\n'
                 '按真实尝试与原提交 → 复核 → 宿主判定的关联展示。'
                 '旧记录未提供墙钟时间，不与公开过程拼造时间顺序；每条保留实际作者。')
        blocks.append(_block('history:' + work['work_order_id'], title))
        for kind, row in chain:
            blocks.append(_record_block(kind, row, agent['agent_id'], expanded))
    return blocks


def _chain(work):
    deliveries, events = work.get('delivery_history', ()), work.get('history_events', ())
    result, seen = [], set()
    for original in deliveries:
        if original.get('source_delivery_id'):
            continue
        result.append(('delivery', original))
        seen.add(original['delivery_id'])
        for event in events:
            if event.get('source_delivery_id') != original['delivery_id']:
                continue
            result.append(('event', event))
            seen.add(event['record_id'])
            result.extend(_verdicts(deliveries, event, seen))
    result.extend(('delivery', row) for row in deliveries if row['delivery_id'] not in seen)
    result.extend(('event', row) for row in events if row['record_id'] not in seen)
    return result


def _verdicts(deliveries, event, seen):
    if event['kind'] != 'expert_exit_review_settled':
        return []
    rows = [row for row in deliveries if row.get('source_delivery_id') == event.get('source_delivery_id')
            and row.get('review_work_order_id') == event.get('review_work_order_id')
            and row.get('review_delivery_id') == event.get('review_delivery_id')
            and row['delivery_id'] not in seen]
    seen.update(row['delivery_id'] for row in rows)
    return [('delivery', row) for row in rows]


def _record_block(kind, row, agent_id, expanded):
    identifier = row['delivery_id'] if kind == 'delivery' else row['record_id']
    key = 'history-record:' + identifier
    title = _VERDICTS.get(row.get('disposition'), row.get('disposition')) if kind == 'delivery' else _EVENTS[row['kind']]
    attempt = str(row['attempt']) if row.get('attempt') is not None else '未记录'
    lines = [f'#### 第 {attempt} 次尝试 · {title} · {identifier}']
    if kind == 'delivery':
        lines.append(f'实际作者 {row.get("agent_id") or "未记录"} · 会话 {row["session_id"]}')
    if row.get('reason'):
        lines.append(row['reason'])
    if row.get('source_delivery_id'):
        lines.append('关联原提交：' + row['source_delivery_id'])
    raw = json.dumps(row, ensure_ascii=False, indent=2)
    lines.append(_literal(raw) if key in expanded else 'Enter 查看原提交、宿主检查、逐项反馈与修订原文。')
    block = _block(key, '\n\n'.join(lines))
    block.update(expandable=True, expanded=key in expanded, search_text=raw)
    if kind == 'delivery' and row.get('agent_id') == agent_id:
        block['artifacts'] = [{'reference': item['artifact_ref'], 'name': item.get('relative_path') or item['artifact_ref'],
                               'status': 'submitted'} for item in row.get('artifacts', ())]
    return block


def _block(key, markdown):
    return {'key': key, 'kind': 'history', 'markdown': markdown,
            'expandable': False, 'expanded': True, 'artifacts': []}
