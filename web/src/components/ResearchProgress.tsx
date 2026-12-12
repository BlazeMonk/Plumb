import type { ResearchSummary } from '../types'
import { ResearchStart } from './ResearchStart'

const PHASES: Record<string, string> = {
  reviewing: '等待独立审核', waiting: '等待前置条件', planned: '等待调度', running: '执行中',
  paused: '已暂停', blocked: '已阻塞', rework: '等待补充交付',
  pausing: '正在暂停', cancelled: '已停止', cancelling: '正在停止', failed: '执行失败',
  cleanup_pending: '清理待确认',
  format_repair: '等待交付纠正', format_repair_running: '正在纠正交付', format_blocked: '交付格式恢复未成功',
  startup_retry: '等待重试启动', provider_retry: '等待服务商恢复',
  replaced: '已有显式替代工单',
  research_input: '等待输入影响判断或精确复验准入',
  external_input: '等待用户补充外部条件',
  host_control: '等待内部协调条件解除',
  stage_recorded: '前置事实已取得，专家报告仍须验收',
}

const OWNERS: Record<string, string> = {
  host_material_binding: '宿主材料登记', host_coordinator: '宿主协调', operator: '用户控制',
  operator_external_input: '外部条件提供方', controller_config_admin: '本地配置管理者',
  upstream_work_owner: '上游责任方',
}

export function ResearchProgress({ summary }: { summary: ResearchSummary }) {
  const environment = summary.environment
  return <>
    <h2>当前研究进度</h2>
    <ResearchStart timing={summary.research_start} />
    <CurrentResponsibilities summary={summary} />
    {environment && <p>
      {environment.material_ready ? '材料已可读' : environment.lead_managed ? '尚无材料可读记录' : '材料尚待准备'}；
      {environment.service_ready
        ? environment.lead_managed ? '所报服务检查已通过' : '实际就绪验证通过'
        : '服务尚未通过实际就绪验证'}。
    </p>}
    {summary.unresolved.length > 0 && <details open>
      <summary>尚待解决</summary>
      <ul>{summary.unresolved.map((reason, index) => <li key={index}>{reason}</li>)}</ul>
    </details>}
    {summary.outstanding.map(work => <details key={work.work_order_id}>
      <summary>{work.expert_id}（{work.work_order_id}）· {PHASES[work.phase] ?? work.status}</summary>
      {work.wait_reason && <p>{work.wait_reason}</p>}
      {work.delivery_reason && work.delivery_reason !== work.wait_reason && <p>原交付诊断：{work.delivery_reason}</p>}
      {work.upstream_work_order_ids.length > 0 && <p>上游：{work.upstream_work_order_ids.join('、')}</p>}
      {work.host_refusals?.map(refusal => <p key={refusal.refusal_id}>
        未执行动作：{refusal.reason}（{refusal.refusal_id}）
      </p>)}
      <ul>{work.prerequisites.map(request => <li key={request.request_id}>
        前置请求 {request.request_id} · {request.status} ·
        {' '}{request.producer_work_order_id || '尚无可执行生产者'}
        {' · '}{request.resume_condition || request.blocker_code}
      </li>)}</ul>
    </details>)}
  </>
}

function CurrentResponsibilities({ summary }: { summary: ResearchSummary }) {
  const snapshot = summary.constrained_report
  return <>
    {snapshot && <p>
      宿主事实快照，不构成独立验收。正式报告独审：{snapshot.formal_report_review_status ?? '未知'}；
      原 Goal：{snapshot.original_goal_achieved ? '已独立验收' : '尚未独立验收'}。
      {!snapshot.artifact_snapshot_current && '已发布快照与当前状态不同，以下显示当前责任。'}
    </p>}
    {(snapshot || !!summary.current_blockers?.length) && summary.continuation && <p>接续：{summary.continuation.reason}</p>}
    {!!summary.current_blockers?.length && <details open>
      <summary>当前责任与解除条件</summary>
      <ul>{summary.current_blockers.map((blocker, index) => <li key={`${blocker.work_order_id}-${blocker.code}-${index}`}>
        {blocker.work_order_id || '任务'} · {OWNERS[blocker.owner] ?? blocker.owner}
        {' · '}{blocker.required ? '必要' : '可选'}：{blocker.reason}
        <p>解除条件：{blocker.resume_condition}</p>
      </li>)}</ul>
    </details>}
  </>
}
