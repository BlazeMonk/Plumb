import type { ExperimentReceipt, SourceExperimentReport } from '../researchTypes'
import { EvidenceRefs, ResearchFooter, ResearchStages, ResearchSummary, Verdict } from './ResearchShared'

export function SourceExperimentPanel({ report }: { report: SourceExperimentReport }) {
  return <section className="card" aria-label="动态仿真报告">
    <h2>动态仿真报告 · note-ownership/v1</h2>
    <ResearchSummary report={report} />
    <h3>原静态任务：{report.static_research.task_id}</h3>
    {report.static_research.conclusions.map((row) => <p key={row.source_id}>
      <span className="mono">{row.source_id} </span><Verdict value={row.verdict} />
    </p>)}
    <h3>动态裁决</h3>
    {report.dynamic_conclusions.map((row) => <div className="research-item" key={row.source_id}>
      <span className="mono">{row.source_id} </span><Verdict value={row.verdict} />
      <p>{row.reason}</p>
      <p>首次：{row.primary_verdict ?? '未决'} · 复验：{row.review_verdict ?? '未决'} · 原静态：{row.static_verdict ?? '未决'}</p>
      <EvidenceRefs refs={row.evidence_refs} />
    </div>)}
    <ResearchStages stages={report.stages} />
    {Object.entries(report.receipts).map(([name, receipt]) => <Receipt key={name} name={name} receipt={receipt} />)}
    <RecoveryHistory report={report} />
    <ResearchFooter report={report} />
  </section>
}

function Receipt({ name, receipt }: { name: string; receipt: ExperimentReceipt | null }) {
  if (!receipt) return <p>{name}：尚无 accepted 实例回执。</p>
  return <details>
    <summary>{name} 实例回执 · cleanup: {String(receipt.cleanup_confirmed)}</summary>
    <p className="mono">instance: {receipt.instance_id} · image: {receipt.image_id}</p>
    <p>exit: {receipt.exit_code ?? 'unknown'} · stop: {receipt.stop_reason || '无'}</p>
    <ul>{receipt.observations.map((row, index) => <li key={index}>
      {row.source_id} · {row.case} · {row.outcome} · {row.error_type || JSON.stringify(row.value)}
    </li>)}</ul>
  </details>
}

function RecoveryHistory({ report }: { report: SourceExperimentReport }) {
  if (!report.recovery_attempts?.length && !report.failure_history?.length) return null
  return <>
    <h3>中断与清理恢复</h3>
    <p className="subtle">清理确认不补充研究证据，也不会把未决裁决变成成功。</p>
    {report.failure_history?.map((reason, index) => <p className="error" key={index}>{reason}</p>)}
    {report.recovery_attempts?.map((row) => <p className="mono" key={row.evidence_id}>
      {row.session_id} · cleanup: {String(row.cleanup_confirmed)} · 证据：{row.evidence_id}
    </p>)}
  </>
}
