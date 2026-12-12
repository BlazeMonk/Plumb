import { useRef, useState } from 'react'
import * as api from '../api'
import type { OperatorResult } from '../productTypes'
import { JsonDetails } from './ProductResearchPanel'

function useOperation() {
  const gate = useRef(false)
  const [busy, setBusy] = useState(false), [error, setError] = useState('')
  const [receipt, setReceipt] = useState<OperatorResult | null>(null)
  const run = async (operation: () => Promise<OperatorResult>) => {
    if (gate.current) return
    gate.current = true; setBusy(true); setError('')
    try { setReceipt(await operation()) }
    catch (failure) { setError(failure instanceof Error ? failure.message : String(failure)) }
    finally { gate.current = false; setBusy(false) }
  }
  return { run, busy, error, receipt }
}

const permitExample = {
  permit_id: 'owned-release', location: '/absolute/owned/app.py', artifact_type: 'source',
  version: 'release-1', license: 'Owned source; internal research permitted',
  reason: 'Authorized simulation research', not_before: Math.floor(Date.now() / 1000),
  expires_at: Math.floor(Date.now() / 1000) + 86400, max_bytes: 1048576, timeout_s: 30,
  read_roots: ['/absolute/owned'],
}

export function SourceCatalog() {
  const operation = useOperation()
  const [spec, setSpec] = useState(JSON.stringify(permitExample, null, 2))
  const [authorized, setAuthorized] = useState(false)
  const [permitId, setPermitId] = useState(''), [requestId, setRequestId] = useState('')
  const authorize = () => operation.run(async () => {
    const body: unknown = JSON.parse(spec)
    if (!body || typeof body !== 'object' || Array.isArray(body)) throw new Error('来源许可必须是 JSON 对象。')
    return api.authorizeSource(body as OperatorResult, authorized)
  })
  return <details className="card">
    <summary>来源授权与导入</summary>
    <p className="subtle">授权固定本地文件或数字 loopback HTTP 地址、许可与有效期；授权后单独导入。
      有效期使用 Unix 秒；成功回执可用于下方研究任务，撤销会禁止后续获取和新任务选用。</p>
    <label>来源许可 JSON<textarea rows={10} value={spec} onChange={(e) => {
      setSpec(e.target.value); setAuthorized(false)
    }} /></label>
    <label><input type="checkbox" checked={authorized} onChange={(e) => setAuthorized(e.target.checked)} />
      我明确授权许可中指定的来源获取</label>
    <div className="row"><button disabled={operation.busy || !authorized} onClick={authorize}>登记来源许可</button>
      <button disabled={operation.busy} onClick={() => void operation.run(api.sourceCatalog)}>查看来源与回执</button></div>
    <div className="row"><label>来源许可 ID<input value={permitId} onChange={(e) => setPermitId(e.target.value)} /></label>
      <label>本次获取请求 ID<input value={requestId} onChange={(e) => setRequestId(e.target.value)} /></label>
      <button disabled={operation.busy || !permitId.trim() || !requestId.trim()}
        onClick={() => void operation.run(() => api.downloadSource(permitId.trim(), requestId.trim()))}>导入来源</button>
      <button disabled={operation.busy || !permitId.trim()}
        onClick={() => void operation.run(() => api.revokeSource(permitId.trim()))}>撤销来源许可</button></div>
    <button disabled={operation.busy || !requestId.trim()}
      onClick={() => void operation.run(() => api.recoverSource(requestId.trim()))}>取消收尾中断的来源获取</button>
    <p className="subtle">取消收尾仅在原获取进程已退出后标记失败，不重新下载；仍在获取时会拒绝。</p>
    <OperationResult operation={operation} />
  </details>
}

export function WorkspaceMaintenance() {
  const operation = useOperation()
  const [backupId, setBackupId] = useState(''), [destination, setDestination] = useState('')
  return <details className="card">
    <summary>工作区诊断与备份恢复</summary>
    <p className="subtle">诊断不启动研究。备份写入工作区的独立目录；恢复只写入尚不存在的目录，
      恢复副本不会自动执行旧队列。</p>
    <div className="row"><button disabled={operation.busy} onClick={() => void operation.run(api.workspaceDoctor)}>诊断工作区</button>
      <button disabled={operation.busy} onClick={() => void operation.run(api.backupWorkspace)}>创建工作区备份</button></div>
    <div className="row"><label>备份 ID<input value={backupId} onChange={(e) => setBackupId(e.target.value)} /></label>
      <label>恢复到新的绝对路径<input value={destination} onChange={(e) => setDestination(e.target.value)} /></label>
      <button disabled={operation.busy || !backupId.trim() || !destination.trim()}
        onClick={() => void operation.run(() => api.restoreWorkspace(backupId.trim(), destination.trim()))}>恢复到新目录</button></div>
    <OperationResult operation={operation} />
  </details>
}

function OperationResult({ operation }: { operation: ReturnType<typeof useOperation> }) {
  return <>
    {operation.error && <p role="alert" className="error">{operation.error}</p>}
    {operation.receipt && <JsonDetails title="操作回执与历史" value={operation.receipt} open />}
  </>
}
