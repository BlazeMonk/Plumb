import { useTaskBoard } from './useTaskBoard'
import { UsagePanel } from './components/UsagePanel'
import { LeaderInputsPanel } from './components/LeaderInputsPanel'
import { ConversationPanel } from './components/ConversationPanel'
import { PlanPanel } from './components/PlanPanel'
import { ReportPanel } from './components/ReportPanel'
import { StartForm } from './components/StartForm'
import { StatusBoard } from './components/StatusBoard'
import { TaskLoader } from './components/TaskLoader'
import { ExperimentControls, ExperimentForm, SourceLaunch } from './components/ResearchControls'
import { SourceResearchPanel } from './components/SourceResearchPanel'
import { SourceExperimentPanel } from './components/SourceExperimentPanel'
import { ArchivePreview } from './components/ArchivePreview'
import { ProductResearchForm } from './components/ProductResearchForm'
import { ProductResearchPanel } from './components/ProductResearchPanel'
import { KnowledgePanel } from './components/KnowledgePanel'
import { SourceCatalog, WorkspaceMaintenance } from './components/WorkspaceOperations'

export function App({ preview = false }: { preview?: boolean }) {
  const board = useTaskBoard()
  const { status, report, busy, actions } = board
  const source = report?.source_research
  const dynamic = report?.source_experiment
  const isDynamic = Boolean(status?.source_experiment_authorized || dynamic)
  const isProduct = Boolean(status?.research_regime || report?.product_research)
  const isSourceRecipe = Boolean(source) || (
    Boolean(status) && !isProduct && !isDynamic && !status?.debug
    && !status?.execution_mode && !status?.research_start
  )
  return <div className="app">
    <h1>Plumb — control plane</h1>
    <p className="subtle">授权范围内 · 仿真优先 · 证据锚定</p>
    {!preview && <ConversationPanel board={board} />}
    {preview ? <ArchivePreview onLoad={board.load} /> : <>
      <SourceCatalog />
      <WorkspaceMaintenance />
      <ProductResearchForm busy={busy} onSubmit={actions.startResearch} />
      <details><summary>单独创建只读自适应任务或使用已有源码配方</summary>
        <StartForm busy={busy} onSubmit={actions.start} />
      </details>
    </>}
    <TaskLoader board={board} readOnly={preview} />
    {status && <StatusBoard status={status} />}
    {status && <UsagePanel usage={status.budget_observed} />}
    {(status || preview) && <LeaderInputsPanel board={board} readOnly={preview} />}
    {isProduct && <ProductResearchPanel board={board} readOnly={preview} />}
    {!preview && isProduct && <KnowledgePanel board={board} />}
    {!preview && status && isSourceRecipe && !source && <SourceLaunch key={status.task_id}
      status={status} busy={busy} onRun={actions.research} />}
    {source && <SourceResearchPanel report={source} />}
    {!preview && source?.complete && source.sources.length === 2 && !isDynamic &&
      <ExperimentForm key={source.task_id} report={source} busy={busy} onCreate={actions.createExperiment} />}
    {!preview && status && isDynamic && <ExperimentControls status={status} busy={busy}
      complete={dynamic?.complete ?? false} onRun={actions.runExperiment} onRecover={actions.recover} />}
    {dynamic && <SourceExperimentPanel report={dynamic} />}
    {!preview && !isDynamic && !isProduct && !isSourceRecipe && !status?.debug && <GeneralControls board={board} />}
    <ReportPanel report={report} busy={busy}
      onRetryPublication={preview ? undefined : actions.retryPublication} />
  </div>
}

function GeneralControls({ board }: { board: ReturnType<typeof useTaskBoard> }) {
  const { status, busy, actions } = board
  const canControl = status !== null && !status.converged
  return <details className="card">
    <summary>通用编排</summary>
    <p className="subtle">Lead 提案，经内核门禁后由操作员批准。</p>
    <button onClick={actions.runTask} disabled={busy || !canControl}>Run to convergence</button>
    <PlanPanel plan={board.plan} busy={busy || !status} canControl={canControl}
      onPlan={actions.plan} onApprove={actions.approve} onReject={actions.reject} />
  </details>
}
