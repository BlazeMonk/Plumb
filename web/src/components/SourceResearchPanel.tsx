import type { SourceAssessment, SourceResearchReport } from '../researchTypes'
import { EvidenceRefs, ResearchFooter, ResearchStages, ResearchSummary, Verdict } from './ResearchShared'

export function SourceResearchPanel({ report }: { report: SourceResearchReport }) {
  return <section className="card" aria-label="静态源码报告">
    <h2>静态源码仿真报告</h2>
    <ResearchSummary report={report} />
    <p>{report.question}</p>
    <ul>{report.sources.map((source) => <li key={source.source_id} className="mono">
      {source.source_id} · {source.path} · {source.line_count} 行
    </li>)}</ul>
    <Assessments title="候选结论" rows={report.candidates} />
    <Assessments title="独立复核" rows={report.independent_reviews} />
    <h3>最终静态裁决</h3>
    {report.conclusions.map((row) => <div className="research-item" key={row.source_id}>
      <span className="mono">{row.source_id} </span><Verdict value={row.verdict} />
      <p>{row.statement}</p><EvidenceRefs refs={row.evidence_refs} />
    </div>)}
    <ResearchStages stages={report.stages} />
    <ResearchFooter report={report} />
  </section>
}

function Assessments({ title, rows }: { title: string; rows: SourceAssessment[] }) {
  return <>
    <h3>{title}</h3>
    {!rows.length && <p className="subtle">尚无 accepted 交付。</p>}
    {rows.map((row) => <div key={row.source_id} className="research-item">
      <span className="mono">{row.source_id} </span><Verdict value={row.verdict} />
      <p>{row.statement}</p><EvidenceRefs refs={row.evidence_refs} />
      {row.excerpt && <details><summary>原文行 {row.start_line}–{row.end_line}</summary>
        <pre className="mono">{row.excerpt}</pre>
      </details>}
    </div>)}
  </>
}
