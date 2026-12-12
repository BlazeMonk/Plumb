// Advice is persisted for Leader evaluation; submission does not resume a paused task.
import { useState, type FormEvent } from 'react'

export function NoteForm({
  busy,
  onSubmit,
  leaderAvailable = true,
}: {
  busy: boolean
  onSubmit: (note: string) => Promise<boolean>
  leaderAvailable?: boolean
}) {
  const [note, setNote] = useState('')

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const trimmed = note.trim()
    if (busy || !trimmed) return
    const submitted = note
    if (await onSubmit(trimmed)) setNote(current => current === submitted ? '' : current)
  }

  return (
    <div>
      <p className="subtle" style={{ marginTop: 0 }}>
        {leaderAvailable ? '补充线索或建议；Leader 会结合当前证据和进展决定是否采纳，研究中的专家继续执行。'
          : '当前任务使用固定研究流程，补充内容仅保存为备注，不触发 Leader 评估。'}
      </p>
      <form onSubmit={submit}>
        <textarea
          rows={2}
          value={note}
          placeholder="例如：已发现的配置文件可能解释认证行为，建议优先核对。"
          onChange={(e) => setNote(e.target.value)}
          aria-label={leaderAvailable ? '给 Leader 的建议' : '研究备注'}
        />
        <div className="row" style={{ marginTop: 8 }}>
          <button type="submit" disabled={busy || note.trim() === ''}>
            {busy ? '正在发送…' : leaderAvailable ? '发送给 Leader' : '记录备注'}
          </button>
        </div>
      </form>
      <p className="subtle">补充不会自动恢复或重新启动任务，也不会改变原授权和验收要求。</p>
    </div>
  )
}
