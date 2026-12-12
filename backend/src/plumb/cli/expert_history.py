"""Frozen work contracts and actual review links alongside each expert's public history."""

import json
import re

from plumb.cli.terminal_render import status_label


def context_blocks(agent, agents=(), expanded=()):
    return [_work_block(work, agents, expanded) for work in agent.get('work_orders', ())]


def _work_block(work, agents, expanded):
    key = 'contract:' + work['work_order_id']
    attempts = work.get('attempts')
    text = ['### 工单 ' + work['work_order_id'], work.get('goal', ''),
            '当前记录：' + status_label(work.get('phase') or work.get('status'))]
    if attempts is not None:
        text.append(f'工单当前尝试 {attempts}；以下会话按真实专家归属保留，不按会话数推算尝试。')
    if work.get('wait_reason'):
        text.append('等待原因：' + work['wait_reason'])
    if key in expanded:
        text.extend(_contract_text(work))
        text.extend(_relations(work, agents))
        text.append('Enter 收起合同与交接。')
    else:
        text.append('Enter 查看原标准、准出合同与复核返修关系。')
    return {'key': key, 'kind': 'contract', 'markdown': '\n\n'.join(text),
            'search_text': '\n\n'.join([*text, *_contract_text(work), *_relations(work, agents)]),
            'expandable': True, 'expanded': key in expanded, 'artifacts': []}


def _contract_text(work):
    criteria = work.get('acceptance', ())
    text = ['**原验收标准**\n\n' + ('\n'.join('- ' + item for item in criteria)
                                 if criteria else '当前记录未提供原标准。')]
    if work.get('research_stage'):
        text.append('原阶段标记：' + work['research_stage'])
    if work.get('expert_exit_gate'):
        body = json.dumps(work['expert_exit_gate'], ensure_ascii=False, indent=2)
        text.append('**原专家准出合同**\n\n' + _literal(body))
    if work.get('evidence_ids'):
        text.append('已接纳引用：' + '、'.join(work['evidence_ids']))
    if work.get('blockers'):
        text.append('已记录未决项：\n\n' + '\n'.join('- ' + item for item in work['blockers']))
    return text


def _relations(work, agents):
    rows = []
    if work.get('depends_on'):
        rows.append('原依赖工单：' + '、'.join(work['depends_on']))
    if work.get('replacement_of'):
        rows.append('显式承接工单：' + work['replacement_of'])
    if work.get('superseded_by'):
        rows.append('后继工单：' + work['superseded_by'] + '；原合同与结果保留。')
    if work.get('exit_review_for'):
        rows.append(f'独立复核：{work["exit_review_for"]} 第 {work["exit_review_attempt"]} 次提交；'
                    f'原交付 {work["exit_review_delivery"]}。')
    if work.get('delivery_id'):
        rows.append('当前交付：' + work['delivery_id'] + ' · ' + work['delivery_disposition'])
        if work.get('delivery_reason'):
            rows.append('宿主判定：' + work['delivery_reason'])
    rows.extend(label + '：' + work[key] for key, label in (
        ('source_delivery_id', '原作者交付'), ('review_work_order_id', '独立复核工单'),
        ('review_delivery_id', '独立复核交付')) if work.get(key))
    rows.extend(_review_links(work, agents))
    return rows


def _review_links(work, agents):
    links = {}
    for agent in agents:
        for review in agent.get('work_orders', ()):
            if review.get('exit_review_for') == work['work_order_id']:
                links[review['work_order_id']] = (
                    f'复核记录：{review["work_order_id"]} → 原第 {review["exit_review_attempt"]} 次提交；'
                    f'{status_label(review.get("phase") or review["status"])}。')
    return list(links.values())


def session_heading(agent, entry, seen):
    for work in agent.get('work_orders', ()):
        session = next((value for value in work.get('session_ids', ())
                        if entry.key.startswith(value + ':')), None)
        if session is None or session in seen:
            continue
        seen.add(session)
        return {'key': 'session:' + session, 'kind': 'session', 'expandable': False,
                'expanded': True, 'artifacts': [], 'markdown':
                f'### 会话 {session}\n\n所属工单 {work["work_order_id"]}；以下为该会话已记录的公开过程。'}
    return None


def _literal(text):
    fence = '`' * max(3, max((len(part) for part in re.findall(r'`+', text)), default=0) + 1)
    return fence + 'json\n' + text + '\n' + fence
