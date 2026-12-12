import { useEffect, useRef, useState } from 'react'
import * as api from './api'
import type { PlanResult, ReportResult, StartRequest, TaskStatus } from './types'
import type { ExperimentRequest } from './researchTypes'
import type { OperatorResult, ProductResearchRequest, ProductResearchState } from './productTypes'
import { useLeaderInputs } from './useLeaderInputs'

interface Snapshot {
  status: TaskStatus | null
  plan: PlanResult | null
  report: ReportResult | null
  product: ProductResearchState | null
  operation: OperatorResult | null
  error: string | null
}
const empty: Snapshot = { status: null, plan: null, report: null, product: null, operation: null, error: null }
const ACTIVE_POLL_STATUSES = new Set(['running', 'pausing', 'cancelling'])
const AUTO_REPORT_STATUSES = new Set(['completed', 'blocked', 'failed', 'cancelled', 'paused', 'budget_exhausted'])
type View = ReturnType<typeof useTaskView>

function statusVersion(status: TaskStatus): number | undefined {
  const raw = (status as TaskStatus & { task_version?: unknown }).task_version
  return typeof raw === 'number' ? raw : undefined
}

function reportKey(id: string, status: TaskStatus): string {
  const version = statusVersion(status)
  return `${id}:${status.status}:${version ?? ''}`
}

function useTaskView() {
  const [activeId, setActiveId] = useState('')
  const [snapshot, setSnapshot] = useState<Snapshot>(empty)
  const epoch = useRef(0)
  const selected = useRef('')
  const lastReportKey = useRef('')
  const lastProductKey = useRef('')
  const patch = (value: Partial<Snapshot>) => setSnapshot((prior) => ({ ...prior, ...value }))
  const select = (id: string, status: TaskStatus | null = null) => {
    epoch.current += 1
    selected.current = id
    lastReportKey.current = ''
    lastProductKey.current = ''
    setActiveId(id)
    setSnapshot({ ...empty, status })
    return epoch.current
  }
  const current = (token: number) => token === epoch.current
  return { activeId, snapshot, epoch, selected, lastReportKey, lastProductKey, select, current, patch }
}

interface MutationOptions { execution?: boolean; report?: boolean; create?: boolean }
type MutationResult = Partial<Snapshot> & { created?: TaskStatus }

function useMutation(view: View) {
  const gate = useRef(false)
  const [busy, setBusy] = useState(false)
  const [createdTaskId, setCreatedTaskId] = useState<string | null>(null)
  const [runningTaskId, setRunningTaskId] = useState<string | null>(null)
  const run = async (action: () => Promise<MutationResult>, options: MutationOptions = {}) => {
    if (gate.current) return
    gate.current = true
    const id = view.selected.current, token = ++view.epoch.current
    setBusy(true)
    if (options.execution) setRunningTaskId(id)
    view.patch({ error: null })
    try {
      const result = await action()
      if (result.created) setCreatedTaskId(result.created.task_id)
      if (!view.current(token)) {
        if (options.execution) await refreshTask(view, id, options.report)
        return
      }
      if (result.created) {
        view.select(result.created.task_id, result.created)
        if (result.created.research_regime) await refreshTask(view, result.created.task_id, true)
        return
      }
      view.patch(result)
      await refreshTask(view, id, options.report)
    } catch (err) {
      if (view.current(token) && options.create) view.patch({ error: message(err) })
      else if (view.current(token)) await refreshTask(view, id, options.report, message(err))
      else if (options.execution) await refreshTask(view, id, options.report)
    } finally {
      gate.current = false
      setBusy(false)
      if (options.execution) setRunningTaskId(null)
    }
  }
  return { run, busy, runningTaskId, createdTaskId }
}

async function refreshTask(view: View, id: string, withReport = false, error: string | null = null) {
  if (id !== view.selected.current) return
  const token = ++view.epoch.current
  try {
    const status = await api.getStatus(id)
    if (!view.current(token)) return
    view.patch({ status, error })
    const version = statusVersion(status)
    if (status.research_regime) {
      const productKey = version !== undefined ? `${id}:${version}` : ''
      if (withReport || !productKey || view.lastProductKey.current !== productKey) {
        const product = await api.getResearch(id)
        if (!view.current(token)) return
        if (productKey) view.lastProductKey.current = productKey
        view.patch({ product })
      }
    }
    const key = reportKey(id, status)
    const shouldFetchReport = withReport
      || (AUTO_REPORT_STATUSES.has(status.status) && view.lastReportKey.current !== key)
    if (!shouldFetchReport) return
    const report = await api.getReport(id)
    if (view.current(token)) {
      view.lastReportKey.current = key
      view.patch({ report })
    }
  } catch (failure) {
    if (view.current(token)) view.patch({ error: [error, `状态刷新失败：${message(failure)}`].filter(Boolean).join('\n') })
  }
}

function useReads(view: View) {
  const readSequence = useRef(0)
  const read = async (id: string, token: number, reportOnly = false) => {
    const sequence = ++readSequence.current
    try {
      const value = reportOnly ? { report: await api.getReport(id) } : { status: await api.getStatus(id) }
      if (!view.current(token) || sequence !== readSequence.current) return
      view.patch({ ...value, error: null })
      if ('status' in value && value.status?.research_regime) {
        const product = await api.getResearch(id)
        if (view.current(token) && sequence === readSequence.current) view.patch({ product })
      }
    } catch (err) {
      if (view.current(token) && sequence === readSequence.current) view.patch({ error: message(err) })
    }
  }
  return {
    load: (raw: string) => {
      const id = raw.trim()
      if (!id) { view.patch({ error: 'Enter a task id first.' }); return }
      return read(id, view.select(id))
    },
    loadReport: () => read(view.activeId, view.epoch.current, true),
  }
}

function useStop(view: View, runningTaskId: string | null) {
  const gate = useRef(false)
  const [stopping, setStopping] = useState(false)
  const target = runningTaskId ?? view.activeId
  const stop = async () => {
    if (!target || gate.current) return
    gate.current = true
    setStopping(true)
    // Cancel the displayed task's pending response as well as its backend execution.
    if (target === view.selected.current) view.epoch.current += 1
    const token = view.epoch.current
    try {
      await api.stop(target)
      await refreshTask(view, target, true)
    } catch (err) {
      if (view.current(token)) view.patch({ error: `Stop ${target}: ${message(err)}` })
    } finally { gate.current = false; setStopping(false) }
  }
  return { stop, stopping, stopTarget: target }
}

function taskActions(view: View, mutation: ReturnType<typeof useMutation>) {
  const id = view.activeId, run = mutation.run
  return {
    start: (body: StartRequest) => run(async () => ({ created: await api.startTask(body) }), { create: true }),
    pause: () => run(async () => ({ status: await api.pauseTask(id) }), { report: true }),
    continueTask: (enqueue = true) => run(async () => ({ status: await api.continueTask(id, enqueue) }), { report: true }),
    reReview: (reviewWorkOrderId: string, reason: string) =>
      run(async () => ({ operation: await api.reReview(id, reviewWorkOrderId, reason) }), { report: true }),
    retryPublication: () => run(async () => { await api.retryPublication(id); return {} }, { report: true }),
    plan: () => run(async () => ({ plan: await api.runPlan(id) }), { execution: true }),
    approve: () => run(async () => {
      const control = await api.approve(id)
      return { plan: view.snapshot.plan ? { ...view.snapshot.plan, ...control } : null }
    }, { execution: true }),
    reject: () => run(async () => { await api.reject(id); return {} }),
    runTask: () => run(async () => ({ report: await api.runTask(id) }), { execution: true }),
    research: (sources: string[]) => run(async () => {
      await api.researchSource(id, sources); return {}
    }, { execution: true, report: true }),
    createExperiment: (body: ExperimentRequest) => run(async () => ({ created: await api.createExperiment(id, body) }), { create: true }),
    runExperiment: () => run(async () => { await api.runExperiment(id); return {} }, { execution: true, report: true }),
    recover: () => run(async () => { await api.recoverExperiment(id); return {} }, { report: true }),
    ...productActions(view, mutation),
  }
}

function productActions(view: View, mutation: ReturnType<typeof useMutation>) {
  const id = view.activeId, run = mutation.run
  return {
    startResearch: (body: ProductResearchRequest) => run(async () => ({ created: await api.startResearch(body) }), { create: true }),
    runResearch: () => run(async () => ({ report: await api.runResearch(id) }), { execution: true, report: true }),
    enqueue: () => run(async () => ({ operation: await api.enqueue(id) }), { report: true }),
    takeover: (resume: boolean) => run(async () => ({ operation: await api.takeover(id, resume) }), { report: true }),
    tick: () => run(async () => ({ operation: await api.schedulerTick() }), { execution: true, report: true }),
    knowledge: (query: string) => run(async () => ({ operation: await api.getKnowledge(id, query) })),
    knowledgeAction: (domain: 'knowledge' | 'learning', action: string, payload: OperatorResult) =>
      run(async () => ({ operation: await api.knowledgeAction(id, domain, action, payload) }), { report: true }),
  }
}

export function useTaskBoard() {
  const view = useTaskView()
  const mutation = useMutation(view)
  const reads = useReads(view)
  const stopping = useStop(view, mutation.runningTaskId)
  const notes = useLeaderInputs(view.activeId, view.epoch, status => view.patch({ status }))
  const status = view.snapshot.status
  useEffect(() => {
    if (!status || !ACTIVE_POLL_STATUSES.has(status.status)) return
    let refreshing = false
    const timer = setInterval(async () => {
      if (refreshing) return
      refreshing = true
      try {
        if (mutation.busy) await pollStatus(view)
        else await refreshTask(view, view.activeId, false)
      } finally { refreshing = false }
    }, 3000)
    return () => clearInterval(timer)
  }, [view.activeId, status?.research_regime, status?.status, mutation.busy])
  return { activeId: view.activeId, ...view.snapshot, ...mutation, ...reads, ...stopping, ...notes,
    clearTask: () => view.select(''),
    actions: taskActions(view, mutation) }
}

async function pollStatus(view: View) {
  const token = view.epoch.current
  try {
    const status = await api.getStatus(view.activeId)
    if (view.current(token)) view.patch({ status })
  } catch (error) {
    if (view.current(token)) view.patch({ error: `状态刷新失败：${message(error)}` })
  }
}

function message(error: unknown) { return error instanceof Error ? error.message : String(error) }
