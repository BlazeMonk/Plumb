"""Research experience timings retain uncertain bounds instead of implying success."""


def timing_text(timing):
    if not timing:
        return ''
    delay = timing['research_delay_s']
    label = {'met': '有据达标', 'missed': '有据未达标', 'unknown': '尚无法判定'}[delay['status']]
    return ('提交至目标材料可读：' + _interval(timing['material_wait_s'])
            + '。材料可读后开始研究：' + _interval(delay) + '；30 分钟体验目标：' + label
            + '。材料可读后首份可复查成果：' + _interval(timing['result_delay_s'])
            + '。候选资格判断不代替独立验收，研究不设此时限。')


def _interval(interval):
    lower, upper = interval['lower'], interval['upper']
    if lower is None or upper is None:
        return '时间未知'
    if lower == upper:
        return f'{lower / 60:.1f} 分钟'
    return f'{lower / 60:.1f}–{upper / 60:.1f} 分钟'
