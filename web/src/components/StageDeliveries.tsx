import type { PublicationStatus, StageDelivery } from '../types'
import { researchArtifactUrl, stagePackageUrl } from '../api'

const LABELS: Record<PublicationStatus['status'], string> = {
  not_evaluated: '尚未检查', outdated: '待按当前来源重新检查', failed: '发布失败',
  blocked: '发布条件未满足', empty: '没有符合严格出口的成果',
  partial: '部分已发布', published: '已发布',
}

export function StageDeliveries({ taskId, deliveries, publication, busy, onRetryPublication }: {
  taskId: string; deliveries: StageDelivery[]; publication?: PublicationStatus
  busy?: boolean; onRetryPublication?: () => void
}) {
  if (!deliveries.length && !publication) return null
  return <>
    {!!deliveries.length && <>
      <h2>已有阶段成果</h2>
      <p className="subtle">文件已接纳。原 Goal、严格成果发布与清理状态分别验收。</p>
      {deliveries.map(delivery => <details key={delivery.delivery_id} open>
        <summary>{delivery.title} · {delivery.artifacts.length} 个文件</summary>
        <p><a href={stagePackageUrl(taskId, delivery.delivery_id)} download>下载成果包</a></p>
        {delivery.navigation_entry && <p className="subtle">解压后打开 {delivery.navigation_entry}，可浏览各版本原件。</p>}
        {delivery.publication_scope === 'limited_report' &&
          <p className="subtle">此包只交付已独立审查的有限用途报告；原 Goal 仍须独立验收。</p>}
        {delivery.package_error && <p className="error">成果包生成失败：{delivery.package_error}</p>}
        {delivery.package_issues?.map(issue => <p className="subtle" key={issue}>{issue}</p>)}
        <ul>{delivery.artifacts.map(artifact => <li key={artifact.artifact_ref}>
          <a href={researchArtifactUrl(taskId, artifact.artifact_ref)} download>{artifact.relative_path}</a>
        </li>)}</ul>
      </details>)}
    </>}
    {publication && <>
      <h2>严格成果发布</h2>
      <p>{LABELS[publication.status]}</p>
      {publication.reason && <p className="subtle">{publication.reason}</p>}
      {!!publication.diagnostics?.length && <ul>{publication.diagnostics.map((item, index) =>
        <li key={index}>{[item.poc_id, item.chain_id, item.code].filter(Boolean).join(' / ')
          || '发布检查'}：{item.reason}</li>)}</ul>}
      {onRetryPublication && <button disabled={busy} onClick={onRetryPublication}>重新检查并发布</button>}
    </>}
  </>
}
