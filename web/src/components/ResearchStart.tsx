import type { ResearchStart as Timing, TimingInterval } from '../types'

function interval(value: TimingInterval) {
  if (value.lower === null || value.upper === null) return '时间未知'
  if (value.lower === value.upper) return `${(value.lower / 60).toFixed(1)} 分钟`
  return `${(value.lower / 60).toFixed(1)}–${(value.upper / 60).toFixed(1)} 分钟`
}

export function ResearchStart({ timing }: { timing?: Timing | null }) {
  if (!timing) return null
  const verdict = { met: '有据达标', missed: '有据未达标', unknown: '尚无法判定' }
  return <div>
    <p>提交至目标材料可读：{interval(timing.material_wait_s)}。</p>
    <p>材料可读后开始研究：{interval(timing.research_delay_s)}；
      30 分钟体验目标：{verdict[timing.research_delay_s.status]}。</p>
    <p>材料可读后首份可复查成果：{interval(timing.result_delay_s)}。</p>
    <p className="subtle">候选资格判断不代替独立验收。30 分钟是体验目标，研究不设此时限。</p>
    <details><summary>计时依据</summary><p>{timing.note}</p></details>
  </div>
}
