import type { PlanningStatus as PlanningState } from '../types'

export function PlanningStatus({ planning }: { planning?: PlanningState | null }) {
  if (planning?.state !== 'blocked') return null
  return <div role="status">
    <h2>规划受阻</h2>
    <p>{planning.active_expert_count > 0
      ? `仍有 ${planning.active_expert_count} 位专家执行已获准的工作。`
      : '当前没有专家执行。'}</p>
    <p className="error" style={{ whiteSpace: 'pre-wrap' }}>{planning.reason}</p>
  </div>
}
