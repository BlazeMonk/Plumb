import type { LeaderInput } from '../types'
import type { useTaskBoard } from '../useTaskBoard'
import { NoteForm } from './NoteForm'

const DISPOSITIONS = { accepted: '采纳', partial: '部分采纳', deferred: '暂缓', rejected: '未采纳' }
const STATES = { queued: '已记录，等待 Leader 评估', recorded: '仅记录',
  cancelled: '任务已停止，未处理的建议已取消' }

export function LeaderInputsPanel({ board, readOnly = false }: {
  board: ReturnType<typeof useTaskBoard>; readOnly?: boolean
}) {
  const rows = board.status?.leader_inputs ?? board.report?.leader_inputs ?? []
  if (!board.status && !rows.length) return null
  const recordingReason = board.status?.leader_input_recording_reason
  const leaderAvailable = recordingReason !== undefined ? !recordingReason
    : !['A', 'C'].includes(board.status?.research_regime ?? '') && !board.status?.debug
      && !board.status?.source_experiment_authorized && !board.report?.source_research
  return <section className="card">
    <h2>{leaderAvailable ? '与 Leader 协作' : '研究备注'}</h2>
    {!readOnly && board.status && <NoteForm key={board.activeId}
      busy={board.sendingNote} onSubmit={board.sendNote} leaderAvailable={leaderAvailable} />}
    {board.noteError && <p role="alert" className="error">{board.noteError}</p>}
    <LeaderInputReceipts rows={rows} />
  </section>
}

export function LeaderInputReceipts({ rows }: { rows: LeaderInput[] }) {
  if (!rows.length) return <p className="subtle">还没有研究过程中的建议。</p>
  return <div aria-label="Leader 建议处理记录">
    <p className="subtle">评估结果说明计划取舍；实际执行和交付验收以任务状态为准。</p>
    {rows.map(row => <article key={row.input_id}>
      <p><span className="mono">{row.input_id}</span>{' · '}
        <strong>{row.status === 'assessed' ? DISPOSITIONS[row.assessment!.disposition] : STATES[row.status]}</strong></p>
      <p style={{ whiteSpace: 'pre-wrap' }}>{row.text}</p>
      {row.reason && <p>{row.reason}</p>}
      {row.status === 'assessed' && <>
        <p>理由：{row.assessment!.reason}</p>
        <p>下一步：{row.assessment!.next_step}</p>
      </>}
    </article>)}
  </div>
}
