import { researchArtifactUrl } from '../api'
import type { ResearchBase, ResearchStage } from '../researchTypes'

export function ResearchSummary({ report }: { report: ResearchBase }) {
  return <>
    <p className="mono">simulation: {String(report.simulation)}</p>
    <p className="mono">complete: {String(report.complete)} · resolved: {String(report.resolved)}</p>
    <p className="subtle">complete 表示本轮证据链齐备；resolved 表示裁决无未决。二者均不表示 Task 生命周期已结束。</p>
  </>
}

export function EvidenceRefs({ refs }: { refs: string[] }) {
  return <p className="mono">证据引用：{refs.length ? refs.join(', ') : '暂无'}</p>
}

export function ResearchStages({ stages }: { stages: Record<string, ResearchStage> }) {
  return <details>
    <summary>交付与独立会话</summary>
    {Object.entries(stages).map(([name, stage]) => <div key={name} className="research-item">
      <p>{name} · accepted: {String(stage.accepted)}{stage.reason ? ` · ${stage.reason}` : ''}</p>
      <p className="mono">work: {stage.work_order_id ?? '—'} · delivery: {stage.delivery_id ?? '—'} ·
        session: {stage.session_id ?? '—'} · parent: {stage.parent_delivery ?? '—'}</p>
      {stage.receipt_evidence_id && <EvidenceRefs refs={[stage.receipt_evidence_id]} />}
    </div>)}
  </details>
}

export function ResearchFooter({ report }: { report: ResearchBase }) {
  return <>
    <h3>覆盖局限</h3>
    <ul>{report.coverage_limits.map((item, index) => <li key={index}>{item}</li>)}</ul>
    <h3>未决清单</h3>
    {report.open_items.length ? <ul>{report.open_items.map((item, index) => <li key={index}>{item}</li>)}</ul> : <p>无额外未决项。</p>}
    <h3>仿真产物</h3>
    <p className="subtle">PoC 仅离线回放已记录证据。</p>
    <ul>{Object.entries(report.artifact_refs ?? {}).map(([name, ref]) => <li key={name}>
      <a href={researchArtifactUrl(report.task_id, ref.evidence_id)} download>{name}</a>
      {' '}<span className="mono">({ref.evidence_id})</span>
    </li>)}</ul>
  </>
}

export function Verdict({ value }: { value: string }) {
  const tone = value === 'unresolved' ? 'warn' : value === 'supported' ? 'bad' : 'ok'
  return <span className={`pill ${tone}`}>{value}</span>
}
