import { useState, type FormEvent } from 'react'
import type { StartRequest } from '../types'

export const sourcePaths = (text: string) => text.split('\n').map((line) => line.trim()).filter(Boolean)

export function StartForm({ busy, onSubmit }: { busy: boolean; onSubmit: (body: StartRequest) => void }) {
  const [scope, setScope] = useState('')
  const [goal, setGoal] = useState('')
  const [roots, setRoots] = useState('')
  const [workflow, setWorkflow] = useState<'adaptive' | 'source'>('adaptive')
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (!scope.trim() || !goal.trim()) return
    onSubmit({ scope: scope.trim(), goal: goal.trim(), read_roots: sourcePaths(roots), workflow })
  }
  return <section className="card">
    <h2>Start a task</h2>
    <p className="subtle">创建授权任务；默认使用自适应研究编排，也可选择旧版固定静态源码配方。</p>
    <form onSubmit={submit} className="stack">
      <label>工作流模式
        <select value={workflow} onChange={(e) => setWorkflow(e.target.value as 'adaptive' | 'source')}>
          <option value="adaptive">adaptive · 自适应研究编排</option>
          <option value="source">source · 固定 Python 静态源码配方</option>
        </select>
      </label>
      <label>授权范围 scope
        <input required type="text" value={scope} aria-label="scope"
          placeholder="仅研究我方自建源码样本" onChange={(e) => setScope(e.target.value)} />
      </label>
      <label>研究问题 goal
        <input required type="text" value={goal} aria-label="goal" onChange={(e) => setGoal(e.target.value)}
          placeholder="对于 get_note 的读取路径，已认证调用者能否获得另一调用者的记录？" />
      </label>
      <label>允许读取的本地源码绝对路径（每行一个）
        <textarea value={roots} aria-label="read_roots" rows={3}
          placeholder={'/absolute/path/original.py\n/absolute/path/fixed.py'} onChange={(e) => setRoots(e.target.value)} />
      </label>
      <div><button type="submit" disabled={busy || !scope.trim() || !goal.trim()}>Start</button></div>
    </form>
  </section>
}
