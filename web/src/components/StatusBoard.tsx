// Task status board (docs/06 §4 P3): the task's goal/scope, its lifecycle status, the approval gate,
// convergence, and the work-order tallies by status. Pure presentation over a TaskStatus.
import type { TaskStatus } from '../types'
import { ResearchStart } from './ResearchStart'
import { PlanningStatus } from './PlanningStatus'

const APPROVAL_TONE: Record<string, string> = {
  approved: 'ok',
  pending_approval: 'warn',
  rejected: 'bad',
  stopped: 'bad',
}

export function StatusBoard({ status }: { status: TaskStatus }) {
  return (
    <section className="card">
      <h2>Task</h2>
      <div className="row">
        <span className="mono">{status.task_id}</span>
        <span className="subtle">Task 生命周期：</span>
        <span className="pill">{status.status}</span>
        <span className={`pill ${APPROVAL_TONE[status.approval] ?? ''}`}>{status.approval}</span>
        <span className={`pill ${status.converged ? 'ok' : ''}`}>
          {status.converged ? 'converged' : 'in progress'}
        </span>
      </div>
      <p style={{ margin: '12px 0 4px' }}>{status.goal}</p>
      <p className="subtle mono">scope: {status.scope}</p>
      <ResearchStart timing={status.research_start} />
      {status.stop_reason && <p className="error">{status.stop_reason}</p>}
      <PlanningStatus planning={status.planning} />

      <ExpertScheduling scheduling={status.scheduling} />

      <h2 style={{ marginTop: 16 }}>Work orders</h2>
      {Object.keys(status.work_orders_by_status).length === 0 ? (
        <p className="subtle">None materialized yet.</p>
      ) : (
        <div className="row">
          {Object.entries(status.work_orders_by_status).map(([state, ids]) => (
            <span key={state} className="pill">
              {state}: {ids.length}
            </span>
          ))}
        </div>
      )}
    </section>
  )
}

function ExpertScheduling({ scheduling }: { scheduling: TaskStatus['scheduling'] }) {
  if (!scheduling) return null
  return <>
    <h2 style={{ marginTop: 16 }}>专家执行</h2>
    <p>本任务在途 {scheduling.active_task} / {scheduling.max_inflight_per_task}
      {' · '}工作区在途 {scheduling.active_total} / {scheduling.max_inflight}
      {' · '}待验收 {scheduling.reviewing_count}
      {' · '}返工 {scheduling.rework_count}
      {' · '}格式修复 {scheduling.format_repair_count ?? 0}</p>
    {scheduling.provider_max_inflight !== null && <p className="subtle">
      服务商 {scheduling.provider_id}：{scheduling.active_provider}
      {' / '}{scheduling.provider_max_inflight}
    </p>}
    <div className="row">
      {scheduling.active_sessions.map(session => <span key={session.session_id} className="pill">
        {session.expert_id} · {session.agent_id ?? session.session_id}
      </span>)}
    </div>
    {scheduling.waiting.length > 0 && <ul>
      {scheduling.waiting.map(work => <li key={work.work_order_id}>
        {work.expert_id}（{work.work_order_id}）：{work.reason}
      </li>)}
    </ul>}
  </>
}
