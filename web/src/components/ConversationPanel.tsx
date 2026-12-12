import { useState, type FormEvent } from 'react'
import { useConversation } from '../useConversation'
import type { ConversationFrame, ConversationMessage } from '../conversationTypes'
import type { useTaskBoard } from '../useTaskBoard'
import { sourcePaths } from './StartForm'

const REPLIES = { queued: '等待回复', answering: '正在回复', waiting: '等待 Leader',
  answered: '已回复', failed: '回复失败', dismissed: '已跳过', needs_clarification: '等待补充', idle: '可以继续对话' }
const ACTIONS = { proposed: '等待执行', needs_authorization: '等待授权', applying: '正在应用请求',
  applied: '请求已应用', rejected: '请求未应用', uncertain: '执行结果待确认', dismissed: '请求已跳过',
  superseded: '新输入已取代旧请求，等待重新理解', needs_clarification: '执行意图需要澄清' }

export function ConversationPanel({ board }: { board: ReturnType<typeof useTaskBoard> }) {
  const chat = useConversation(board.activeId, id => { if (id) void board.load(id); else board.clearTask() })
  const [historyId, setHistoryId] = useState('')
  return <section className="card" aria-label="与 Leader 对话">
    <h2>{chat.view?.title || '与 Leader 对话'}</h2>
    <p className="subtle">可以随时提问、讨论或提出执行请求。研究暂停、阻塞、停止或完成后仍可对话。</p>
    <div className="row">
      <button onClick={chat.create} disabled={chat.responding || chat.sending || chat.selecting}>新对话</button>
      <button onClick={chat.refreshHistory}>历史对话</button>
      {chat.responding && <button onClick={chat.cancel}>停止本次回复</button>}
    </div>
    {chat.history.length > 0 && <div className="row">
      <select aria-label="历史对话" value={historyId} onChange={event => setHistoryId(event.target.value)}>
        <option value="">选择对话</option>
        {chat.history.map(row => <option key={row.conversation_id} value={row.conversation_id}>
          {row.title || row.conversation_id}</option>)}
      </select>
      <button disabled={!historyId || chat.responding || chat.sending || chat.selecting} onClick={() => chat.open(historyId)}>打开</button>
    </div>}
    {chat.view?.linked_tasks.length ? <p className="subtle">关联任务：{chat.view.linked_tasks.map(row =>
      <button key={row.task_id} onClick={() => chat.viewTask(row.task_id)}>{row.task_id}</button>)}</p> : null}
    <div aria-live="polite" aria-label="对话消息">
      {visibleMessages(chat.view?.messages ?? [], chat.frames).map(row =>
        <Message key={row.message_id} row={row} onRetry={chat.retry} onDismiss={chat.dismiss} onApply={chat.apply} />)}
    </div>
    <p role="status" className="subtle">{chat.responding ? 'Leader 正在回复…'
      : REPLIES[chat.view?.response_status ?? 'idle']}</p>
    {chat.view?.response_reason && <p className="subtle">{chat.view.response_reason}</p>}
    {chat.error && <p className="error" role="alert">{chat.error}</p>}
    {chat.authorization && <Authorization
      key={`${chat.view?.conversation_id}:${chat.authorization.message_id}:${chat.authorization.proposal_turn_id ?? 'control'}`}
      target={chat.authorization.text ?? ''} messageId={chat.authorization.message_id ?? ''}
      onSubmit={chat.authorize} />}
    <Composer busy={chat.sending || chat.selecting} onSubmit={chat.send} />
  </section>
}

function Message({ row, onRetry, onDismiss, onApply }: { row: ConversationMessage;
  onRetry: (id: string) => Promise<void>; onDismiss: (id: string) => Promise<void>;
  onApply: (id: string) => Promise<void> }) {
  const recoverReply = !row.offline_restore && row.action_status !== 'uncertain'
    && (row.reply_status === 'failed' || row.reply_status === 'needs_clarification')
  const recoverAction = !row.offline_restore
    && (row.action_status === 'proposed' || row.action_status === 'needs_authorization')
  return <article>
    <strong>{row.role === 'user' ? '你' : row.role === 'assistant' ? 'Leader' : '系统'}</strong>
    {row.message_phase === 'commentary' && <span className="subtle"> · 进展</span>}
    {row.message_phase === 'partial_answer' && <span className="subtle"> · 部分回复</span>}
    {row.reply_status && <span className="subtle"> · {REPLIES[row.reply_status]}</span>}
    <p style={{ whiteSpace: 'pre-wrap' }}>{row.text}</p>
    {row.offline_restore && <p className="subtle">{row.offline_restore.reason}</p>}
    {row.role === 'user' && <small className="subtle">{row.message_id} · {row.frozen_task_id
      ? `输入时任务 ${row.frozen_task_id}` : '输入时尚无研究任务'}</small>}
    {recoverReply && <>
      <p className="error">{row.reply_error || row.reason || '请继续补充消息，或重试、忽略此请求。'}</p>
      <button onClick={() => onRetry(row.message_id)}>重试回复</button>
      <button onClick={() => onDismiss(row.message_id)}>跳过此消息</button>
    </>}
    {row.action_status && <p className="subtle">{ACTIONS[row.action_status]}{row.action_reason && `：${row.action_reason}`}</p>}
    {recoverAction && <>
      <button onClick={() => onApply(row.message_id)}>重试执行请求</button>
      <button onClick={() => onDismiss(row.message_id)}>忽略执行请求</button>
    </>}
    {row.action_status === 'uncertain' && row.reply_status !== 'dismissed' && <>
      <p className="subtle">可忽略本条输入；旧动作结果仍需核对，实际研究不会被撤销。</p>
      <button onClick={() => onDismiss(row.message_id)}>忽略本条输入</button>
    </>}
    {!row.offline_restore && row.action_status === 'applied' && ['start', 'continue'].includes(row.action_proposal?.action ?? '')
      && <button onClick={() => onApply(row.message_id)}>检查并补全启动回执</button>}
  </article>
}

function Composer({ busy, onSubmit }: { busy: boolean; onSubmit: (text: string) => Promise<boolean> }) {
  const [draft, setDraft] = useState('')
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (busy || !draft.trim()) return
    const sent = draft
    if (await onSubmit(sent.trim())) setDraft(current => current === sent ? '' : current)
  }
  return <form onSubmit={submit}>
    <textarea aria-label="给 Leader 的消息" rows={3} value={draft}
      placeholder="例如：刚才为什么停止？先讨论解决方案。"
      onChange={event => setDraft(event.target.value)} />
    <button disabled={busy || !draft.trim()}>{busy ? '正在发送…' : '发送'}</button>
  </form>
}

function Authorization({ target, messageId, onSubmit }: {
  target: string; messageId: string
  onSubmit: (settings: { scope: string; read_roots: string[] }) => Promise<void>
}) {
  const [scope, setScope] = useState(''), [roots, setRoots] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (busy || !scope.trim()) return
    setBusy(true)
    try { await onSubmit({ scope: scope.trim(), read_roots: sourcePaths(roots) }) }
    finally { setBusy(false) }
  }
  return <form className="stack" onSubmit={submit}>
    <p>开始这项研究需要授权范围。讨论可以继续。</p>
    <p style={{ whiteSpace: 'pre-wrap' }}>授权目标（{messageId}）：{target}</p>
    <label>研究授权范围<input required value={scope} onChange={event => setScope(event.target.value)} /></label>
    <label>允许读取的本地绝对路径（每行一个）
      <textarea value={roots} onChange={event => setRoots(event.target.value)} /></label>
    <button disabled={busy || !scope.trim()}>保存授权并执行已提出的请求</button>
  </form>
}

export function visibleMessages(messages: ConversationMessage[], frames: ConversationFrame[]) {
  const saved = new Map(messages.map(row => [row.message_id, row]))
  const streamed = new Map<string, ConversationMessage>()
  for (const frame of frames) {
    if (frame.kind !== 'message' || !frame.message_id || saved.has(frame.message_id)) continue
    const previous = streamed.get(frame.message_id)
    const phase = frame.message_phase ?? previous?.message_phase
    const reply = frame.reply_id ? saved.get(frame.reply_id) : undefined
    if (frame.response_format === 'native_text_v2' && reply?.response_format === 'native_text_v2'
        && (reply.kind === 'dialogue_error' || reply.kind === 'dialogue_reply'
          && phase !== 'commentary' && phase !== 'partial_answer')) {
      streamed.delete(frame.message_id)
      continue
    }
    const text = frame.event === 'delta' ? (previous?.text ?? '') + (frame.text ?? '') : frame.text ?? ''
    streamed.set(frame.message_id, { message_id: frame.message_id, role: 'assistant', kind: 'message',
      text, status: frame.status ?? '', created_at: previous?.created_at ?? frame.wall ?? 0,
      reply_id: frame.reply_id, reply_to: frame.reply_to, message_phase: phase,
      content_format: frame.content_format, response_format: frame.response_format })
  }
  return orderMessages(messages, [...streamed.values()])
}

function orderMessages(messages: ConversationMessage[], streamed: ConversationMessage[]) {
  const before = new Map<string, ConversationMessage[]>(), after = new Map<string, ConversationMessage[]>()
  const tail: ConversationMessage[] = []
  for (const row of streamed) {
    const reply = messages.find(saved => saved.message_id === row.reply_id)
    const input = messages.filter(saved => row.reply_to?.includes(saved.message_id)).at(-1)
    const anchor = reply ?? input
    if (!anchor) { tail.push(row); continue }
    const groups = reply ? before : after
    groups.set(anchor.message_id, [...(groups.get(anchor.message_id) ?? []), row])
  }
  return messages.flatMap(row => [...(before.get(row.message_id) ?? []), row,
    ...(after.get(row.message_id) ?? [])]).concat(tail)
}
