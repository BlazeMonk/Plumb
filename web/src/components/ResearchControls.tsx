import { useState, type FormEvent } from 'react'
import type { TaskStatus } from '../types'
import type { ExperimentRequest, SourceResearchReport } from '../researchTypes'
import { sourcePaths } from './StartForm'

export function SourceLaunch({ status, busy, onRun }: {
  status: TaskStatus; busy: boolean; onRun: (sources: string[]) => void
}) {
  const [sources, setSources] = useState((status.read_roots ?? []).join('\n'))
  const submit = (event: FormEvent) => { event.preventDefault(); onRun(sourcePaths(sources)) }
  return <section className="card">
    <h2>静态源码研究 · simulation</h2>
    <p className="subtle">当前配方：Python get_note 跨 owner 读取。候选与独立复核分别读取冻结源码，目标源码不会执行。</p>
    <form className="stack" onSubmit={submit}>
      <label>本次源码文件（授权范围内的绝对路径，每行一个）
        <textarea required aria-label="研究源码路径" value={sources} rows={3}
          onChange={(e) => setSources(e.target.value)} />
      </label>
      <div><button disabled={busy || status.status !== 'running' || !sourcePaths(sources).length}>
        启动静态研究
      </button></div>
    </form>
  </section>
}

export function ExperimentForm({ report, busy, onCreate }: {
  report: SourceResearchReport; busy: boolean; onCreate: (body: ExperimentRequest) => void
}) {
  const [consent, setConsent] = useState(false)
  const [scope, setScope] = useState('')
  const [image, setImage] = useState('python:3.12-slim')
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (!consent || !scope.trim()) return
    onCreate({ source_ids: report.sources.map((row) => row.source_id), image: image.trim(),
      scope: scope.trim(), authorize_execution: true })
  }
  return <section className="card">
    <h2>独立动态授权</h2>
    <p className="subtle">固定配方 note-ownership/v1：两份冻结源码的正常读取与跨 owner 读取，再用新容器独立复验。
      仅使用已有本地镜像，容器断网。此授权会创建新任务；创建后需另行点击运行。</p>
    <p className="mono">原任务 {report.task_id} · {report.sources.map((s) => s.source_id).join(', ')}</p>
    <form aria-label="独立动态授权" className="stack" onSubmit={submit}>
      <label>新执行范围
        <input required type="text" aria-label="动态 scope" value={scope} onChange={(e) => setScope(e.target.value)} />
      </label>
      <label>已有本地镜像
        <input required type="text" aria-label="动态 image" value={image} onChange={(e) => setImage(e.target.value)} />
      </label>
      <label><input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
        我明确授权执行这两份自建源码的 note-ownership/v1 仿真配方
      </label>
      <div><button disabled={busy || !consent || !scope.trim() || !image.trim()}>创建独立动态任务</button></div>
    </form>
  </section>
}

export function ExperimentControls({ status, busy, complete, onRun, onRecover }: {
  status: TaskStatus; busy: boolean; complete: boolean; onRun: () => void; onRecover: () => void
}) {
  return <section className="card">
    <h2>动态任务 · simulation</h2>
    <p className="subtle">note-ownership/v1 · 创建与运行分开。恢复只清理资源，不重新研究或启动容器。</p>
    <div className="row">
      <button onClick={onRun} disabled={busy || complete || status.status !== 'running'}>运行动态验证</button>
      <button onClick={onRecover} disabled={busy}>恢复清理</button>
    </div>
  </section>
}
