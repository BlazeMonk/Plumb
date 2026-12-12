// Plan/v1 panel (docs/06 §4 P3): run a planning round, then show the gate's per-proposal verdicts —
// which proposals were admitted (materialized work orders) and which the kernel refused, with the
// reason (docs/02 §2 propose→gate). The operator controls live here: Plan, Approve, Reject, Stop.
import type { PlanResult } from '../types'

interface PlanPanelProps {
  plan: PlanResult | null
  busy: boolean
  canControl: boolean
  onPlan: () => void
  onApprove: () => void
  onReject: () => void
}

export function PlanPanel({
  plan,
  busy,
  canControl,
  onPlan,
  onApprove,
  onReject,
}: PlanPanelProps) {
  return (
    <section className="card">
      <h2>Plan / v1</h2>
      <div className="row">
        <button onClick={onPlan} disabled={busy}>
          Run planning round
        </button>
        <button className="primary" onClick={onApprove} disabled={busy || !canControl}>
          Approve &amp; dispatch
        </button>
        <button onClick={onReject} disabled={busy || !canControl}>
          Reject
        </button>
      </div>

      {plan && <PlanOutcome plan={plan} />}
    </section>
  )
}

function PlanOutcome({ plan }: { plan: PlanResult }) {
  if (!plan.planned) {
    return <p className="subtle" style={{ marginTop: 12 }}>{plan.reason ?? 'Nothing to plan.'}</p>
  }
  const materialized = plan.materialized ?? []
  const rejected = plan.rejected ?? []
  const dispatched = plan.dispatched ?? []
  return (
    <div style={{ marginTop: 12 }}>
      {plan.narrative && <p>Lead proposal: {plan.narrative}</p>}
      <p className="subtle">
        admitted {materialized.length} · rejected {rejected.length} · dispatched {dispatched.length}
        {plan.stop_recommendation ? ' · Lead recommends stop' : ''}
      </p>
      {materialized.length > 0 && (
        <p className="row">
          {materialized.map((id) => (
            <span key={id} className="pill ok mono">
              {id}
            </span>
          ))}
        </p>
      )}
      {rejected.length > 0 && (
        <ul>
          {rejected.map((r, i) => (
            <li key={i} className="error">
              <span className="mono">{r.profile_id}</span>: {r.reason}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
