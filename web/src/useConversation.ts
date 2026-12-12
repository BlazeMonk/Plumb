import { useEffect, useRef, useState } from 'react'
import * as api from './api'
import { messageAction, pendingAuthorization } from './conversationActions'
import { beginSubmission, confirmSubmission } from './messageSubmissions'
import type { ConversationAction, ConversationFrame, ConversationSummary, ConversationView } from './conversationTypes'

export function useConversation(taskId: string, onTask: (id: string) => void) {
  const [view, setView] = useState<ConversationView | null>(null)
  const [history, setHistory] = useState<ConversationSummary[]>([])
  const [error, setError] = useState<string | null>(null)
  const [sending, setSending] = useState(false)
  const [responding, setResponding] = useState(false)
  const [selecting, setSelecting] = useState(false)
  const [frames, setFrames] = useState<ConversationFrame[]>([])
  const [authorization, setAuthorization] = useState<ConversationAction | null>(null)
  const active = useRef(''), boundTask = useRef(''), currentTask = useRef(''), owner = useRef(crypto.randomUUID())
  const cursors = useRef<Record<string, number>>({}), cancelRequested = useRef(false)
  const responseGate = useRef(false), sendGate = useRef(false), retryRequired = useRef(false)
  const selectionGate = useRef(false), selectionEpoch = useRef(0)
  const viewOrder = useRef({ generation: 0, readSequence: 0, mutations: new Map<string, number>() })
  const responseInputs = useRef(new Set<string>()), blockedInputs = useRef(new Set<string>())
  const onTaskRef = useRef(onTask)
  onTaskRef.current = onTask
  const state = { view, authorization, setView, setHistory, setError, setSending, setResponding, setSelecting, setFrames, setAuthorization,
    active, boundTask, currentTask, owner, cursors, responseGate, sendGate, retryRequired, cancelRequested, onTaskRef,
    selectionGate, selectionEpoch, viewOrder, responseInputs, blockedInputs }
  const actions = conversationActions(state)
  useEffect(() => {
    if (taskId && taskId !== boundTask.current) void actions.open(taskId)
  }, [taskId, responding])
  useReplyPolling(state)
  return { view, history, error, sending, responding, selecting, frames, authorization, ...actions }
}

type State = {
  view: ConversationView | null
  authorization: ConversationAction | null
  setView: React.Dispatch<React.SetStateAction<ConversationView | null>>
  setHistory: React.Dispatch<React.SetStateAction<ConversationSummary[]>>
  setError: React.Dispatch<React.SetStateAction<string | null>>
  setSending: React.Dispatch<React.SetStateAction<boolean>>
  setResponding: React.Dispatch<React.SetStateAction<boolean>>
  setSelecting: React.Dispatch<React.SetStateAction<boolean>>
  setFrames: React.Dispatch<React.SetStateAction<ConversationFrame[]>>
  setAuthorization: React.Dispatch<React.SetStateAction<ConversationAction | null>>
  active: { current: string }; boundTask: { current: string }; currentTask: { current: string }; owner: { current: string }
  cursors: { current: Record<string, number> }; cancelRequested: { current: boolean }
  responseGate: { current: boolean }; sendGate: { current: boolean }; retryRequired: { current: boolean }
  selectionGate: { current: boolean }; selectionEpoch: { current: number }
  viewOrder: { current: { generation: number; readSequence: number; mutations: Map<string, number> } }
  responseInputs: { current: Set<string> }; blockedInputs: { current: Set<string> }
  onTaskRef: { current: (id: string) => void }
}

function select(state: State, view: ConversationView) {
  state.viewOrder.current.generation += 1
  state.active.current = view.conversation_id
  state.cursors.current = {}
  state.retryRequired.current = false
  state.blockedInputs.current = new Set()
  state.cancelRequested.current = false
  state.currentTask.current = view.task_id ?? ''
  selectTask(state, state.currentTask.current)
  updateView(state, view)
  state.setFrames([])
  state.setError(null)
}

function updateView(state: State, view: ConversationView) {
  state.setView(view)
  state.setAuthorization(previous => pendingAuthorization(view.messages, previous))
  linkTask(state, view)
}

function beginViewMutation(state: State, id: string) {
  const order = state.viewOrder.current
  order.mutations.set(id, (order.mutations.get(id) ?? 0) + 1)
  return ++order.generation
}

function currentMutation(state: State, id: string, generation: number) {
  return state.active.current === id && state.viewOrder.current.generation === generation
}

function finishViewMutation(state: State, id: string) {
  const order = state.viewOrder.current
  const remaining = order.mutations.get(id)! - 1
  if (remaining) order.mutations.set(id, remaining)
  else order.mutations.delete(id)
  // A read issued before the write acknowledgement must not restore its old snapshot.
  if (state.active.current === id) order.readSequence += 1
}

function currentViewRead(state: State, id: string, generation: number, sequence: number) {
  const order = state.viewOrder.current
  return currentMutation(state, id, generation) && order.readSequence === sequence
    && !order.mutations.has(id)
}

function linkTask(state: State, view: ConversationView) {
  const task = view.task_id ?? ''
  if (state.currentTask.current !== task) {
    state.currentTask.current = task
    selectTask(state, task)
  }
}

function selectTask(state: State, task: string) {
  state.boundTask.current = task
  state.onTaskRef.current(task)
}

function conversationActions(state: State) {
  const failure = (error: unknown) => state.setError(message(error))
  const open = (id: string) => selectConversation(state, () => api.getConversation(id))
  const create = () => selectConversation(state, api.createConversation)
  const refreshHistory = async () => {
    try { state.setHistory(await api.listConversations()) } catch (error) { failure(error) }
  }
  const authorize = async (settings: { scope: string; read_roots: string[] }) => {
    if (!state.authorization) return
    try { await applyAction(state, state.active.current, { ...state.authorization, settings }) }
    catch (error) { failure(error) }
  }
  const apply = async (id: string) => {
    const row = state.view?.messages.find(row => row.message_id === id)
    const action = row && messageAction(row)
    if (!action) return
    try { await applyAction(state, state.active.current, action) } catch (error) { failure(error) }
  }
  return { open, create, refreshHistory, authorize, apply,
    retry: (id: string) => changeMessage(state, id, 'retry'),
    dismiss: (id: string) => changeMessage(state, id, 'dismiss'),
    send: (text: string) => send(state, text), cancel: () => cancel(state),
    viewTask: (id: string) => selectTask(state, id) }
}

async function selectConversation(state: State, read: () => Promise<ConversationView>) {
  if (state.responseGate.current || state.sendGate.current) {
    state.setError('请等待消息保存或回复结束，再切换对话。'); return
  }
  const epoch = ++state.selectionEpoch.current
  const previousId = state.active.current, { generation } = state.viewOrder.current
  const sequence = ++state.viewOrder.current.readSequence
  state.selectionGate.current = true
  state.setSelecting(true)
  try {
    const view = await read()
    const currentRead = view.conversation_id !== previousId
      || currentViewRead(state, previousId, generation, sequence)
    if (state.selectionEpoch.current === epoch && currentRead) select(state, view)
  } catch (error) {
    if (state.selectionEpoch.current === epoch) state.setError(message(error))
  } finally {
    if (state.selectionEpoch.current === epoch) {
      state.selectionGate.current = false
      state.setSelecting(false)
    }
  }
}

async function changeMessage(state: State, id: string, action: 'retry' | 'dismiss') {
  const conversationId = state.active.current
  const generation = beginViewMutation(state, conversationId)
  try {
    const method = action === 'retry' ? api.retryConversationMessage : api.dismissConversationMessage
    await method(conversationId, id)
    if (!currentMutation(state, conversationId, generation)) return
    state.retryRequired.current = false
    if (action === 'retry') state.cancelRequested.current = false
    state.setError(null)
  } catch (error) {
    if (currentMutation(state, conversationId, generation)) state.setError(message(error))
  } finally { finishViewMutation(state, conversationId) }
}

async function send(state: State, text: string): Promise<boolean> {
  if (state.sendGate.current || state.selectionGate.current) return false
  state.sendGate.current = true
  state.setSending(true)
  state.setError(null)
  let recorded = false
  let id = state.active.current, generation: number | null = null
  try {
    if (!id) { select(state, await api.createConversation()); id = state.active.current }
    generation = beginViewMutation(state, id)
    const submissionId = beginSubmission(id, text)
    await api.postConversationMessage(id, text, submissionId)
    recorded = true
    confirmSubmission(id, submissionId)
    if (currentMutation(state, id, generation)) state.retryRequired.current = false
    const view = await api.getConversation(id)
    if (currentMutation(state, id, generation)) updateView(state, view)
  } catch (error) {
    state.setError((recorded ? '消息已保存，回执刷新失败：' : '消息保存未确认；重发同一消息会复用提交身份：') + message(error))
  } finally {
    if (generation !== null) finishViewMutation(state, id)
    state.sendGate.current = false; state.setSending(false)
  }
  return recorded
}

function useReplyPolling(state: State) {
  useEffect(() => {
    const id = state.view?.conversation_id
    if (!id) return
    let reading = false, stopped = false
    const refresh = async () => {
      if (reading) return
      reading = true
      const { generation } = state.viewOrder.current
      const sequence = ++state.viewOrder.current.readSequence
      try {
        const [viewResult, streamResult] = await Promise.allSettled([
          api.getConversation(id), api.conversationStream(id, state.cursors.current),
        ])
        if (stopped || state.active.current !== id) return
        if (streamResult.status === 'fulfilled') {
          state.cursors.current = streamResult.value.cursors
          state.setFrames(previous => mergeFrames(previous, streamResult.value.events))
        } else state.setError('实时回复暂不可用：' + message(streamResult.reason))
        if (!currentViewRead(state, id, generation, sequence)) return
        if (viewResult.status === 'rejected') throw viewResult.reason
        const view = viewResult.value
        updateView(state, view)
        if (view.messages.some(row => row.reply_status === 'queued' && row.routing_state === 'received'
            && !state.blockedInputs.current.has(row.message_id))) state.retryRequired.current = false
        if (state.cancelRequested.current) await cancelOwned(state, view)
        if (!currentViewRead(state, id, generation, sequence)) return
        if (view.pending_reply && !['failed', 'needs_clarification'].includes(view.response_status)
            && !state.cancelRequested.current && !state.retryRequired.current
            && !state.responseGate.current && !state.selectionGate.current) void respond(state, id, view)
      } catch (error) {
        if (!stopped && currentViewRead(state, id, generation, sequence)) {
          state.setError('对话刷新失败：' + message(error))
        }
      } finally { reading = false }
    }
    void refresh()
    const timer = setInterval(() => { void refresh() }, 1000)
    return () => { stopped = true; clearInterval(timer) }
  }, [state.view?.conversation_id])
}

async function respond(state: State, id: string, view: ConversationView) {
  state.responseGate.current = true
  const inputs = new Set(view.messages.map(row => row.message_id))
  state.responseInputs.current = inputs
  state.setResponding(true)
  try {
    const result = await api.respondConversation(id, state.owner.current)
    if (state.active.current !== id) return
    if (state.cancelRequested.current) {
      await cancelOwned(state, await api.getConversation(id))
      return
    }
    if (result.status === 'failed') {
      state.retryRequired.current = true
      state.blockedInputs.current = new Set()
      state.setError(result.reason ?? 'Leader 回复未完成，消息已保留。')
    }
    for (const action of state.cancelRequested.current ? [] : result.action_proposals ?? []) {
      try { await applyAction(state, id, action) }
      catch (error) { state.setError('回复已保存，执行请求未完成：' + message(error)) }
    }
  } catch (error) {
    state.retryRequired.current = true
    state.blockedInputs.current = inputs
    state.setError('Leader 回复未完成：' + message(error))
  } finally {
    state.responseGate.current = false
    state.cancelRequested.current = false
    state.setResponding(false)
  }
}

async function applyAction(state: State, id: string, action: ConversationAction) {
  const generation = beginViewMutation(state, id)
  try {
    const result = await api.requestConversationAction(id, action)
    if (!currentMutation(state, id, generation)) return
    updateView(state, result.conversation)
    if (result.reason) state.setError(result.reason)
  } finally { finishViewMutation(state, id) }
}

async function cancel(state: State) {
  state.cancelRequested.current = true
  // Keep this request paused even if its response arrives before a turn id is visible.
  state.retryRequired.current = true
  state.blockedInputs.current = state.responseInputs.current
  try {
    await cancelOwned(state, await api.getConversation(state.active.current))
  } catch (error) { state.setError('停止回复失败：' + message(error)) }
}

async function cancelOwned(state: State, view: ConversationView) {
  if (view.active_turn_id && view.active_turn_owner_id === state.owner.current) {
    await api.cancelConversationResponse(view.conversation_id, view.active_turn_id, state.owner.current)
  }
}

const MAX_CONVERSATION_FRAMES = 2000

function mergeFrames(previous: ConversationFrame[], incoming: ConversationFrame[]) {
  if (!incoming.length) return previous
  const frames = new Map(previous.map(frame => [`${frame.session_id}:${frame.seq}`, frame]))
  incoming.forEach(frame => frames.set(`${frame.session_id}:${frame.seq}`, frame))
  const merged = [...frames.values()]
  return merged.length > MAX_CONVERSATION_FRAMES
    ? merged.slice(merged.length - MAX_CONVERSATION_FRAMES)
    : merged
}

function message(error: unknown) { return error instanceof Error ? error.message : String(error) }
