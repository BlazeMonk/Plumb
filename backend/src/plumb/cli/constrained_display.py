"""Render the same current responsibilities and continuation facts as the report API."""

OWNERS = {'host_material_binding': '宿主材料登记', 'host_coordinator': '宿主协调',
          'operator': '用户控制', 'operator_external_input': '外部条件提供方',
          'controller_config_admin': '本地配置管理者', 'upstream_work_owner': '上游责任方'}


def constrained_lines(summary):
    lines = []
    snapshot = summary.get('constrained_report')
    if snapshot:
        lines.append('宿主事实快照：不构成独立验收。正式报告独审状态：'
                     + snapshot.get('formal_report_review_status', 'unknown')
                     + '；原 Goal：' + ('已独立验收' if snapshot.get('original_goal_achieved') else '尚未独立验收'))
        if not snapshot.get('artifact_snapshot_current'):
            lines.append('已发布快照与当前状态不同；以下按当前责任显示。')
        lines.extend(snapshot[key] for key in ('report_path', 'coverage_limits_path', 'continuation_contract_path')
                     if snapshot.get(key))
    blockers = summary.get('current_blockers') or []
    if blockers:
        lines.append('当前责任与解除条件：\n' + '\n'.join(_blocker(row) for row in blockers))
    if (snapshot or blockers) and (continuation := summary.get('continuation')):
        lines.append('接续：' + continuation['reason'])
    return lines


def _blocker(row):
    owner = OWNERS.get(row['owner'], row['owner'])
    return (f"- {row['work_order_id'] or '任务'} · {owner} · {'必要' if row['required'] else '可选'}："
            f"{row['reason']}；解除条件：{row['resume_condition']}")
