import type { ObservedUsage } from '../types'

type Dimension = 'rounds' | 'tokens' | 'wall_clock_s' | 'cost_usd'
type Completeness = 'rounds_complete' | 'tokens_complete' | 'cost_complete' | 'wall_clock_complete'

const DIMS: Array<{ key: Dimension; label: string; fmt: (n: number) => string; complete: Completeness }> = [
  { key: 'rounds', label: '执行轮次', fmt: (n) => String(n), complete: 'rounds_complete' },
  { key: 'tokens', label: 'tokens', fmt: (n) => n.toLocaleString(), complete: 'tokens_complete' },
  { key: 'wall_clock_s', label: '运行时间', fmt: (n) => `${n.toFixed(1)} s`, complete: 'wall_clock_complete' },
  { key: 'cost_usd', label: '已记录费用', fmt: (n) => `$${n.toFixed(2)}`, complete: 'cost_complete' },
]

export function UsagePanel({ usage }: { usage?: ObservedUsage }) {
  return <section className="card">
    <h2>研究已观察用量</h2>
    <p className="subtle">所有研究模式均无任务预算上限。</p>
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: 12 }}>
      {DIMS.map(({ key, label, fmt, complete }) => (
        <div className="row" key={key} style={{ justifyContent: 'space-between' }}>
          <span className="subtle">{label}</span>
          <span className="mono">{amount(usage?.[key], usage?.[complete], fmt)}</span>
        </div>
      ))}
    </div>
    <p className="subtle">缺失计量仍为未知；记录不完整时，显示的数字仅含已回报部分。</p>
  </section>
}

function amount(value: number | null | undefined, complete: boolean | undefined, fmt: (n: number) => string) {
  if (value === null || value === undefined) return 'unknown'
  return complete === true ? fmt(value) : `${fmt(value)}（已观察；总量未知）`
}
