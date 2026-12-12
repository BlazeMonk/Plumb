import type { ProductResearchState } from '../productTypes'
import type { useTaskBoard } from '../useTaskBoard'
import { researchArtifactUrl } from '../api'

export function ProductResearchPanel({ board, readOnly = false }: {
  board: ReturnType<typeof useTaskBoard>; readOnly?: boolean
}) {
  const published = board.report?.product_research
  const state = board.product ? { ...published, ...board.product } : published
  if (!state) return null
  return <section className="card">
    <h2>产品研究 · Regime {state.regime}</h2>
    <p className="mono">simulation: {String(state.simulation)} · complete: {String(state.complete)}</p>
    <p className="subtle">阶段完成与结论支持度分别展示；阻塞、阴性和未决会保留在报告中。</p>
    {!readOnly && <PipelineControls board={board} complete={state.complete} />}
    {state.blockers.length > 0 && <><h3>阻塞</h3><ul>{state.blockers.map((reason, i) => <li key={i}>{reason}</li>)}</ul></>}
    <JsonDetails title="制品及精确版本" value={state.artifacts} />
    <JsonDetails title="流水线阶段与证据" value={state.stages} open />
    {state.deployment && <JsonDetails title="部署与动态研究" value={state.deployment} />}
    {state.cleanup && <JsonDetails title="资源清理回执" value={state.cleanup} />}
    <ResearchFindings state={state} />
    <h3>覆盖局限与未决项</h3>
    <ul>{[...(state.coverage_limits ?? []), ...(state.open_items ?? [])].map((item, i) => <li key={i}>{item}</li>)}</ul>
    <h3>仿真报告与产物</h3>
    {state.artifacts_current === false && <p className="subtle">研究状态已更新；以下下载仍为上一次发布的报告，
      新产物将在本轮结束或确认恢复后发布。</p>}
    <p className="subtle">PoC 只回放报告中记录的仿真证据，不执行真实利用。</p>
    <ul>{Object.entries(state.artifact_refs ?? {}).map(([name, ref]) => <li key={name}>
      <a href={researchArtifactUrl(state.task_id, ref.evidence_id)} download>{name}</a>{' '}
      <span className="mono">{ref.evidence_id}</span>
    </li>)}</ul>
  </section>
}

function PipelineControls({ board, complete }: { board: ReturnType<typeof useTaskBoard>; complete: boolean }) {
  const runnable = board.status?.status === 'running' && !complete
  return <>
    <div className="row">
      <button disabled={board.busy || !runnable} onClick={board.actions.runResearch}>运行研究</button>
      <button disabled={board.busy || !runnable} onClick={board.actions.enqueue}>加入后台队列</button>
      <button disabled={board.busy} onClick={() => board.actions.takeover(false)}>检查并清理中断资源</button>
      <button disabled={board.busy || complete} onClick={() => board.actions.takeover(true)}>确认清理后继续研究</button>
    </div>
    <p className="subtle">排队后由 API 后台调度或 <code>plumb work</code> 消费已授权请求。
      恢复仅在资源退出得到确认后释放占用。</p>
    {board.status?.scheduler && <JsonDetails title="后台调度状态" value={board.status.scheduler} />}
    {board.operation && <JsonDetails title="最近操作结果" value={board.operation} open />}
  </>
}

function ResearchFindings({ state }: { state: ProductResearchState }) {
  return <>
    <h3>候选</h3>
    {state.candidates.length === 0 ? <p>尚无候选；这不表示已确认安全。</p> :
      state.candidates.map((candidate, index) => <JsonDetails key={String(candidate.candidate_id ?? index)}
        title={String(candidate.question ?? candidate.subject ?? candidate.candidate_id ?? `候选 ${index + 1}`)} value={candidate} />)}
    <h3>独立复核与裁决</h3>
    {(state.conclusions ?? []).map((conclusion, index) => <JsonDetails key={String(conclusion.candidate_id ?? index)}
      title={`${String(conclusion.candidate_id ?? index + 1)} · ${String(conclusion.verdict ?? 'unresolved')}`}
      value={conclusion} open />)}
  </>
}

export function JsonDetails({ title, value, open = false }: { title: string; value: unknown; open?: boolean }) {
  return <details open={open}><summary>{title}</summary><pre className="mono">{JSON.stringify(value, null, 2)}</pre></details>
}
