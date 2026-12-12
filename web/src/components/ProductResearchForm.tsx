import { useState, type FormEvent } from 'react'
import type { ArtifactInput, ProductResearchRequest, ResearchRegime } from '../productTypes'
import { sourcePaths } from './StartForm'

const newArtifact = (): ArtifactInput => ({ path: '', artifact_type: 'source', version: '' })
const deploymentExample = {
  services: [{ name: 'app', image: 'local-python:version',
    command: ['python3', '-B', '/plumb/artifacts/1/app.py'], depends_on: [],
    ready_command: ['python3', '-c', "import socket; socket.create_connection(('127.0.0.1', 8080), 2).close()"],
    environment: {}, user: '65534:65534' }],
  probe_image: 'local-python:version',
  probes: [{ id: 'homepage', service: 'app', port: 8080, method: 'GET', path: '/',
    headers: {}, expected_status: 200, body_contains: '', question: '该接口是否按预期响应？' }],
  timeout_s: 60,
}

export function ProductResearchForm({ busy, onSubmit }: {
  busy: boolean; onSubmit: (body: ProductResearchRequest) => void
}) {
  const [scope, setScope] = useState(''), [goal, setGoal] = useState('')
  const [roots, setRoots] = useState(''), [regime, setRegime] = useState<ResearchRegime>('C')
  const [maxCycles, setMaxCycles] = useState(1)
  const [artifacts, setArtifacts] = useState<ArtifactInput[]>([newArtifact()])
  const [receipts, setReceipts] = useState('')
  const [deployment, setDeployment] = useState(''), [authorize, setAuthorize] = useState(false)
  const [error, setError] = useState('')
  const submit = (event: FormEvent) => {
    event.preventDefault()
    try {
      const spec: unknown = deployment.trim() ? JSON.parse(deployment) : null
      if (spec !== null && (typeof spec !== 'object' || Array.isArray(spec))) throw new Error('部署合同必须是 JSON 对象。')
      setError('')
      onSubmit({ scope: scope.trim(), goal: goal.trim(), read_roots: sourcePaths(roots), artifacts,
        source_receipts: sourcePaths(receipts),
        regime, max_cycles: maxCycles, deployment: spec as Record<string, unknown> | null,
        authorize_execution: authorize })
    } catch (failure) { setError(failure instanceof Error ? failure.message : String(failure)) }
  }
  return <section className="card">
    <h2>导入制品并创建研究任务</h2>
    <p className="subtle">绑定本地制品及版本；创建后可启动或排队。所有研究与产物均为仿真。</p>
    <form className="stack" onSubmit={submit}>
      <label>研究授权范围<input type="text" required value={scope} onChange={(e) => setScope(e.target.value)} /></label>
      <label>研究目标<input type="text" required value={goal} onChange={(e) => setGoal(e.target.value)} /></label>
      <label>授权读取的绝对路径（每行一个）<textarea rows={3} value={roots} onChange={(e) => setRoots(e.target.value)} /></label>
      <ArtifactFields artifacts={artifacts} onChange={setArtifacts} />
      <label>已导入来源回执 ID（可选，每行一个）<textarea rows={2} value={receipts} onChange={(e) => setReceipts(e.target.value)} /></label>
      <div className="row"><label>研究路径 <select value={regime} onChange={(e) => setRegime(e.target.value as ResearchRegime)}>
        <option value="C">C · 精简端到端验证链</option>
        <option value="DAG">DAG · 动态黑板编排</option>
        <option value="B">B · Lead 自适应研究</option>
        <option value="A">A · 传统确定性流水线</option>
      </select></label><label>研究循环 <input type="number" min={1} step={1} required value={maxCycles}
        onChange={(e) => setMaxCycles(e.target.valueAsNumber)} /></label></div>
      <DeploymentFields value={deployment} onChange={setDeployment} authorized={authorize} onAuthorize={setAuthorize} />
      {error && <p className="error" role="alert">{error}</p>}
      <div><button type="submit" disabled={busy || (Boolean(deployment.trim()) && !authorize)}>导入并创建</button></div>
    </form>
  </section>
}

function ArtifactFields({ artifacts, onChange }: {
  artifacts: ArtifactInput[]; onChange: (value: ArtifactInput[]) => void
}) {
  const patch = (index: number, value: Partial<ArtifactInput>) =>
    onChange(artifacts.map((artifact, row) => row === index ? { ...artifact, ...value } : artifact))
  return <fieldset className="stack"><legend>制品清单</legend>
    {artifacts.map((artifact, index) => <div className="stack research-item" key={index}>
      <label>制品 {index + 1} 绝对路径<input type="text" required value={artifact.path}
        onChange={(e) => patch(index, { path: e.target.value })} /></label>
      <div className="row"><label>类型 <select value={artifact.artifact_type}
        onChange={(e) => patch(index, { artifact_type: e.target.value as ArtifactInput['artifact_type'] })}>
        <option value="source">源码</option><option value="jar">JAR</option><option value="elf">ELF</option>
      </select></label><label>精确版本<input type="text" required value={artifact.version}
        onChange={(e) => patch(index, { version: e.target.value })} /></label>
      <button type="button" onClick={() => onChange(artifacts.filter((_, row) => row !== index))}>移除</button></div>
    </div>)}
    <div><button type="button" onClick={() => onChange([...artifacts, newArtifact()])}>添加制品</button></div>
  </fieldset>
}

function DeploymentFields({ value, onChange, authorized, onAuthorize }: {
  value: string; onChange: (value: string) => void; authorized: boolean; onAuthorize: (value: boolean) => void
}) {
  return <details><summary>可选：部署与受控动态研究</summary>
    <p className="subtle">仅使用已有本地镜像，已授权的制品快照只读挂载到
      <code> /plumb/artifacts/选择序号/相对路径</code>；不挂载原宿主目标目录。
      服务通过隔离环境内的 localhost 互联，不发布宿主端口。缺少镜像或依赖会记录阻塞；留空走静态研究。</p>
    <label>部署合同 JSON<textarea rows={12} value={value} onChange={(e) => { onChange(e.target.value); onAuthorize(false) }} /></label>
    <details><summary>合同格式示例（请替换镜像、就绪检查与接口）</summary><pre>{JSON.stringify(deploymentExample, null, 2)}</pre></details>
    <label><input type="checkbox" checked={authorized} disabled={!value.trim()}
      onChange={(e) => onAuthorize(e.target.checked)} /> 我明确授权执行上述部署合同及列出的受控探测。</label>
  </details>
}
