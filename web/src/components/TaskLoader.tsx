import { useEffect, useState } from 'react'
import type { useTaskBoard } from '../useTaskBoard'

export function TaskLoader({ board, readOnly = false }: {
  board: ReturnType<typeof useTaskBoard>; readOnly?: boolean
}) {
  const [inputId, setInputId] = useState(board.activeId)
  useEffect(() => setInputId(board.activeId), [board.activeId])
  const status = board.status
  const canPause = Boolean(status && status.status === 'running')
  const canContinue = Boolean(
    status && status.approval !== 'stopped'
    && ['paused', 'blocked', 'pausing', 'cancelling'].includes(status.status)
  )
  const canTakeover = Boolean(status && !['completed', 'cancelled'].includes(status.status))
  const canStop = Boolean(board.runningTaskId || (status &&
    !['cancelled', 'completed'].includes(status.status)))
  return <section className="card">
    <h2>Load a task</h2>
    <form className="row" onSubmit={(e) => { e.preventDefault(); void board.load(inputId) }}>
      <input type="text" value={inputId} placeholder="task id" aria-label="task id"
        onChange={(e) => setInputId(e.target.value)} style={{ maxWidth: 280 }} />
      <button type="submit">Load</button>
      <button type="button" onClick={board.loadReport} disabled={board.busy || !status}>Load report</button>
      {!readOnly && <button type="button" onClick={board.actions.pause}
        disabled={board.busy || !canPause}>Pause</button>}
      {!readOnly && <button type="button" onClick={() => board.actions.continueTask(true)}
        disabled={board.busy || !canContinue}>Continue</button>}
      {!readOnly && <button type="button" onClick={() => board.actions.takeover(false)}
        disabled={board.busy || !canTakeover}>Takeover cleanup</button>}
      {!readOnly && <button type="button" className="danger" onClick={board.stop}
        disabled={board.stopping || !canStop}>Stop</button>}
    </form>
    {!readOnly && board.stopTarget && <p className="mono">停止目标：{board.stopTarget}</p>}
    {board.runningTaskId && <p className="subtle" role="status">正在运行 {board.runningTaskId}；可暂停、停止，或加载其他任务。</p>}
    {board.createdTaskId && board.createdTaskId !== board.activeId && <p>
      已创建任务：<button onClick={() => board.load(board.createdTaskId!)}>{board.createdTaskId}</button>
    </p>}
    {board.error && <p role="alert" className="error">{board.error}</p>}
  </section>
}
