"""A planner fault and live expert execution are independent, observable conditions."""


def planning_text(state):
    planning = state.get('planning')
    if not planning or planning['state'] != 'blocked':
        return ''
    active = planning['active_expert_count']
    continuation = f'；仍有 {active} 位专家执行' if active else '；当前没有专家执行'
    return '规划受阻' + continuation + '。原因：' + planning['reason']
