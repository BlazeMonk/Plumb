"""Render recorded expert calls without inferring timings or causal links."""

from plumb.cli.terminal_render import status_label


_EXECUTION = {'observed': '已观察执行', 'not_started': '确认未启动', 'unknown': '是否执行未确认'}
_SOURCES = {'session_accounting': '会话结算', 'runtime_result': '执行回执',
            'runtime_registered': '会话登记', 'delivery': '交付记录',
            'runtime_failure': '故障记录', 'session_event': '会话事件'}
_ROLES = {'lead': 'Leader', 'expert': '研究或复核', 'analysis': '固定分析',
          'experiment': '固定实验', 'deployment': '固定部署'}
_INVOCATIONS = {'model': '模型会话', 'mechanical': '机械执行'}
_RELATIONS = {
    'planned': '规划派单', 'reused': '规划复用', 'observed_result': '规划参考结果',
    'depends_on': '工单依赖', 'review_of': '独立复核', 'replacement_of': '显式替代',
    'parent_delivery': '源交付', 'repair_of': '交付纠正',
    'attempt_of': '执行尝试', 'review_delivery': '复核交付',
}
_ENTITIES = {'session': '会话', 'work_order': '工单', 'delivery': '交付'}
_DISPOSITIONS = {'accepted': '已接纳', 'partial': '部分满足', 'blocked': '已阻塞',
                 'review_required': '等待独立复核'}


def trace_text(trace):
    summary = trace['summary']
    lines = [f'任务 {trace["task_id"]} · {status_label(trace["task_status"])} · 专家调用链路',
             trace['scope_note'], trace['timing_note'],
             f'共 {summary["call_count"]} 次会话登记：'
             f'{summary["observed_execution_count"]} 次已观察执行，'
             f'{summary["unstarted_count"]} 次确认未启动，'
             f'{summary["unknown_start_count"]} 次是否执行未确认。',
             '已记录执行耗时累计：' + _duration(summary['known_elapsed_s_sum']) +
             f'；{summary["elapsed_missing_count"]} 次耗时未知。',
             '\n按专家汇总（累计执行耗时，不能相加为任务墙钟时间）：']
    lines[3:3] = _research_timing_lines(trace.get('research_timing'))
    for expert in summary['expert_totals']:
        lines.append(f'- {_identity(expert)} · {expert["call_count"]} 次 · '
                     + _duration(expert['known_elapsed_s_sum'])
                     + f' · {expert["elapsed_missing_count"]} 次耗时未知')
    lines.append('\n逐次调用（会话登记顺序，不代表串行执行）：')
    if not trace['calls']:
        lines.append('尚无会话登记。')
    for index, call in enumerate(trace['calls'], 1):
        lines.extend(_call_lines(index, call))
    lines.append('\n工单记录：')
    for work in trace['work_orders']:
        lines.extend(_work_lines(work))
    lines.append('\n已记录关系（箭头方向按关系类型解释）：')
    lines.extend(_relation_line(row) for row in trace['relations'])
    if not trace['relations']:
        lines.append('尚无明确的关系记录。')
    lines.append('\n导出完整 JSON：plumb --workspace WORKSPACE trace ' + trace['task_id'])
    return '\n'.join(lines)


def _call_lines(index, call):
    attempt = str(call['attempt']) if call['attempt'] is not None else '未知'
    lines = [f'{index}. {_identity(call)} · {_INVOCATIONS[call["invocation_kind"]]} · {call["session_id"]}',
             f'   工单：{call["work_order_id"] or "无"} · 尝试：{attempt}'
             + (f'（{_source(call["attempt_source"])}）' if call['attempt_source'] else ''),
             f'   会话状态：{status_label(call["status"])} · {_EXECUTION[call["execution_state"]]}',
             '   执行耗时：' + _duration(call['elapsed_s'])
             + (f'（来源：{_source(call["elapsed_source"])}）' if call['elapsed_source'] else '')]
    if call['repair_of_session_id']:
        lines.append('   纠正来源会话：' + call['repair_of_session_id'])
    for delivery in call['deliveries']:
        disposition = delivery.get('disposition', '')
        lines.append(f'   交付 {delivery["delivery_id"]}：'
                     + _DISPOSITIONS.get(disposition, disposition or '处置未知'))
        if delivery.get('reason'):
            lines.append('   原因：' + delivery['reason'])
    if call['failure']:
        lines.append('   故障：' + call['failure']['reason'])
    return lines


def _work_lines(work):
    lines = [f'- {work["work_order_id"]} · {work["expert_id"]} · {status_label(work["status"])}',
             '  目标：' + work['goal']]
    if work['research_stage']:
        lines.append('  阶段：' + work['research_stage'])
    if work['depends_on']:
        lines.append('  依赖工单：' + '、'.join(work['depends_on']))
    lines.append('  规划来源会话：' + (work['planned_by_session_id'] or '未记录'))
    return lines


def _relation_line(relation):
    return (f'- {_ENTITIES[relation["source_type"]]} {relation["source_id"]} → '
            f'{_ENTITIES[relation["target_type"]]} {relation["target_id"]}：'
            + _RELATIONS.get(relation['kind'], relation['kind']))


def _source(source):
    return _SOURCES.get(source, source)


def _identity(row):
    role = row['role']
    fallback = '专家身份未知' if role in ('lead', 'expert') else '宿主固定流程'
    return (row['expert_id'] or fallback) + ' · ' + _ROLES.get(role, role)


def _duration(seconds):
    if seconds is None:
        return '未知'
    hours, remainder = divmod(seconds, 3600)
    minutes, remainder = divmod(remainder, 60)
    prefix = (f'{int(hours)} 小时 ' if hours else '') + (f'{int(minutes)} 分 ' if minutes else '')
    return prefix + f'{remainder:.3f} 秒'


def _research_timing_lines(timing):
    if not timing or not timing['enabled']:
        return []
    status = {'met': '有据达标', 'missed': '有据未达标', 'unknown': '尚不能判定'}
    start, result = timing['research_delay_s'], timing['result_delay_s']
    return ['研究启动（目标材料可读后 30 分钟）：' + status[start['status']],
            '可证开始等待区间：' + _interval(start),
            '首份可复查候选成果等待区间：' + _interval(result), timing['note']]


def _interval(row):
    if row['lower'] is None or row['upper'] is None:
        return '未知'
    return _duration(row['lower']) + ' 至 ' + _duration(row['upper'])
