// The one network seam (docs/06 §4 P3). Every call hits the FastAPI control plane, unwraps the shared
// {success, data, error} envelope, and either returns data or throws the server's error message. The UI
// never reads fetch/Response directly — it calls these nine functions, mirroring the nine service ops.

import type {
  ControlResult,
  Envelope,
  PlanResult,
  PublicationStatus,
  ReportResult,
  StartRequest,
  TaskStatus,
} from './types'
import type { ExperimentRequest, RecoveryResult, SourceExperimentReport, SourceResearchReport } from './researchTypes'
import type { OperatorResult, ProductResearchRequest, ProductResearchState } from './productTypes'
import type { ConversationAction, ConversationActionResult, ConversationMessage, ConversationResponse,
  ConversationStream, ConversationSummary, ConversationView } from './conversationTypes'

// Vite inlines import.meta.env at build; default to localhost so a dev run works with zero config.
const API_BASE: string = import.meta.env.VITE_API_BASE ?? 'http://localhost:8000'

export class ApiError extends Error {}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      headers: { 'Content-Type': 'application/json', 'X-Plumb-Control': '1' },
      ...init,
    })
  } catch {
    // Network-level failure (server down, CORS): surface a clear message, not a raw TypeError.
    throw new ApiError(`Cannot reach the control plane at ${API_BASE}.`)
  }

  const envelope = (await response.json()) as Envelope<T>
  if (!envelope.success || envelope.data === null) {
    throw new ApiError(envelope.error ?? `Request failed (${response.status}).`)
  }
  return envelope.data
}

// POST /tasks — originate a task under its contract; the server returns the fresh task's status
// (carrying its minted task_id). The other calls steer a task this one created.
export const startTask = (body: StartRequest) =>
  request<TaskStatus>('/tasks', { method: 'POST', body: JSON.stringify(body) })

// POST /tasks/{id}/run — drive the task to convergence autonomously; returns the convergence report.
export const runTask = (taskId: string) =>
  request<ReportResult>(`/tasks/${encodeURIComponent(taskId)}/run`, { method: 'POST' })

export const getStatus = (taskId: string) =>
  request<TaskStatus>(`/tasks/${encodeURIComponent(taskId)}`)

export const getReport = (taskId: string) =>
  request<ReportResult>(`/tasks/${encodeURIComponent(taskId)}/report`)

export const retryPublication = (taskId: string) =>
  request<{ task_id: string; publication: PublicationStatus }>(
    `/tasks/${encodeURIComponent(taskId)}/publication/retry`, { method: 'POST' },
  )

export const runPlan = (taskId: string) =>
  request<PlanResult>(`/tasks/${encodeURIComponent(taskId)}/plan`, { method: 'POST' })

export const approve = (taskId: string) =>
  request<ControlResult>(`/tasks/${encodeURIComponent(taskId)}/approve`, { method: 'POST' })

export const reject = (taskId: string) =>
  request<ControlResult>(`/tasks/${encodeURIComponent(taskId)}/reject`, { method: 'POST' })

export const stop = (taskId: string) =>
  request<ControlResult>(`/tasks/${encodeURIComponent(taskId)}/stop`, { method: 'POST' })

export const pauseTask = (taskId: string) =>
  request<TaskStatus>(`/tasks/${encodeURIComponent(taskId)}/pause`, { method: 'POST' })

export const continueTask = (taskId: string, enqueue = true) =>
  request<TaskStatus>(`/tasks/${encodeURIComponent(taskId)}/continue`, {
    method: 'POST',
    body: JSON.stringify({ enqueue }),
  })

export const getAgents = (taskId: string) =>
  request<OperatorResult[]>(`/tasks/${encodeURIComponent(taskId)}/agents`)

export const getTrace = (taskId: string) =>
  request<OperatorResult>(`/tasks/${encodeURIComponent(taskId)}/trace`)

export const reReview = (taskId: string, reviewWorkOrderId: string, reason: string) =>
  request<OperatorResult>(
    `/tasks/${encodeURIComponent(taskId)}/exit-reviews/${encodeURIComponent(reviewWorkOrderId)}/re-review`,
    { method: 'POST', body: JSON.stringify({ reason }) },
  )

export const injectNote = (taskId: string, note: string) =>
  request<ControlResult>(`/tasks/${encodeURIComponent(taskId)}/notes`, {
    method: 'POST',
    body: JSON.stringify({ note }),
  })

export const researchSource = (taskId: string, sources: string[]) =>
  request<SourceResearchReport>(`/tasks/${encodeURIComponent(taskId)}/source-research`, {
    method: 'POST', body: JSON.stringify({ sources }),
  })

export const createExperiment = (taskId: string, body: ExperimentRequest) =>
  request<TaskStatus>(`/tasks/${encodeURIComponent(taskId)}/source-experiments`, {
    method: 'POST', body: JSON.stringify(body),
  })

export const runExperiment = (taskId: string) =>
  request<SourceExperimentReport>(`/tasks/${encodeURIComponent(taskId)}/source-experiment/run`, {
    method: 'POST',
  })

export const recoverExperiment = (taskId: string) =>
  request<RecoveryResult>(`/tasks/${encodeURIComponent(taskId)}/source-experiment/recover`, {
    method: 'POST',
  })

export const researchArtifactUrl = (taskId: string, evidenceId: string) =>
  `${API_BASE}/tasks/${encodeURIComponent(taskId)}/research-artifacts/${encodeURIComponent(evidenceId)}`

export const stagePackageUrl = (taskId: string, deliveryId: string) =>
  `${API_BASE}/tasks/${encodeURIComponent(taskId)}/stage-deliveries/${encodeURIComponent(deliveryId)}`

export const startResearch = (body: ProductResearchRequest) =>
  request<TaskStatus>('/research-tasks', { method: 'POST', body: JSON.stringify(body) })

export const getResearch = (taskId: string) =>
  request<ProductResearchState>(`/tasks/${encodeURIComponent(taskId)}/research`)

export const runResearch = (taskId: string) =>
  request<ReportResult>(`/tasks/${encodeURIComponent(taskId)}/research/run`, { method: 'POST' })

export const enqueue = (taskId: string) =>
  request<OperatorResult>(`/tasks/${encodeURIComponent(taskId)}/enqueue`, { method: 'POST' })

export const takeover = (taskId: string, resume: boolean) =>
  request<OperatorResult>(`/tasks/${encodeURIComponent(taskId)}/takeover`, {
    method: 'POST', body: JSON.stringify({ resume }),
  })

export const schedulerTick = () => request<OperatorResult>('/scheduler/tick', { method: 'POST' })

export const getKnowledge = (taskId: string, query = '') =>
  request<OperatorResult>(`/tasks/${encodeURIComponent(taskId)}/knowledge?query=${encodeURIComponent(query)}`)

export const knowledgeAction = (taskId: string, domain: 'knowledge' | 'learning', action: string, payload: OperatorResult) =>
  request<OperatorResult>(`/tasks/${encodeURIComponent(taskId)}/${domain}/${encodeURIComponent(action)}`, {
    method: 'POST', body: JSON.stringify({ payload }),
  })

export const sourceCatalog = () => request<OperatorResult>('/sources')
export const authorizeSource = (spec: OperatorResult, authorizeSource: boolean) =>
  request<OperatorResult>('/source-permits', { method: 'POST',
    body: JSON.stringify({ spec, authorize_source: authorizeSource }) })
export const revokeSource = (permitId: string) =>
  request<OperatorResult>(`/source-permits/${encodeURIComponent(permitId)}/revoke`, { method: 'POST' })
export const downloadSource = (permitId: string, requestId: string) =>
  request<OperatorResult>('/source-imports', { method: 'POST',
    body: JSON.stringify({ permit_id: permitId, request_id: requestId }) })
export const recoverSource = (requestId: string) =>
  request<OperatorResult>(`/source-imports/${encodeURIComponent(requestId)}/recover`, { method: 'POST' })
export const workspaceDoctor = () => request<OperatorResult>('/operations/doctor')
export const backupWorkspace = () => request<OperatorResult>('/operations/backup', { method: 'POST' })
export const restoreWorkspace = (backupId: string, destination: string) =>
  request<OperatorResult>('/operations/restore', { method: 'POST',
    body: JSON.stringify({ backup_id: backupId, destination }) })

const conversationPath = (id: string) => `/conversations/${encodeURIComponent(id)}`
export const listConversations = () => request<ConversationSummary[]>('/conversations')
export const createConversation = (title = '') => request<ConversationView>('/conversations', {
  method: 'POST', body: JSON.stringify({ title }),
})
export const getConversation = (id: string) => request<ConversationView>(conversationPath(id))
export const postConversationMessage = (
  id: string,
  text: string,
  submissionId?: string,
  agentId?: string,
) =>
  request<ConversationMessage>(`${conversationPath(id)}/messages`, {
    method: 'POST',
    body: JSON.stringify({
      text,
      submission_id: submissionId,
      ...(agentId ? { agent_id: agentId } : {}),
    }),
  })
export const respondConversation = (id: string, ownerId: string) =>
  request<ConversationResponse>(`${conversationPath(id)}/respond`, {
    method: 'POST', body: JSON.stringify({ owner_id: ownerId }),
  })
export const conversationStream = (id: string, cursors: Record<string, number>) =>
  request<ConversationStream>(`${conversationPath(id)}/stream?cursor=${encodeURIComponent(JSON.stringify(cursors))}`)
export const retryConversationMessage = (id: string, messageId: string) =>
  request<ConversationMessage>(`${conversationPath(id)}/messages/${encodeURIComponent(messageId)}/retry`, { method: 'POST' })
export const dismissConversationMessage = (id: string, messageId: string) =>
  request<ConversationMessage>(`${conversationPath(id)}/messages/${encodeURIComponent(messageId)}/dismiss`, { method: 'POST' })
export const cancelConversationResponse = (id: string, turnId: string, ownerId: string) =>
  request<OperatorResult>(`${conversationPath(id)}/response/cancel`, {
    method: 'POST', body: JSON.stringify({ turn_id: turnId, owner_id: ownerId }),
  })
export const requestConversationAction = (id: string, action: ConversationAction) =>
  request<ConversationActionResult>(`${conversationPath(id)}/actions`, {
    method: 'POST', body: JSON.stringify({ action: action.action, text: action.text,
      goal_mode: Boolean(action.goal_mode),
      goal_criteria: action.goal_criteria, message_id: action.message_id,
      proposal_turn_id: action.proposal_turn_id, settings: action.settings }),
  })
