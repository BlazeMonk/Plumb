---
title: "实验环境修复固定交付物"
doc_class: "methodology"
owner: "env_doctor"
must_read: true
source: {kind: "manual+incident", ref: "predeploy environment handoff and ops water-level contract", at: "2026-11-01"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:C"}
    - {kind: "stage", match: "eq:platform_ops"}
  not_applies: []
  prerequisites:
    - "收到 ops 水位问题，或 predeploy_planner 已给出 selected_machine_ref 和选定 carrier"
    - "runner.tool_whitelist 覆盖同 issue 的诊断与修复"
  stop_conditions:
    - "连接或授权不可控 -> manual_intervention_required"
    - "动作超出白名单或影响系统核心对象 -> 禁止执行"
    - "同一根因修复后仍失败 -> blocked＋精确残差"
  neighbor_boundary: "predeploy_planner=选机器和载体｜env_doctor=修实验机器与隔离承载｜deployment_engineer=在载体内安装和启动产品｜onboarding=功能验收"
---

## 5. 固定交付

写入相对路径 `out-{session_id}/`：

- `environment_repair_report.md`：输入分母、根因、before/after、动作、未执行原因、结论、open_items。
- `repair_actions.csv`：

```csv
action_id,issue_id,host_id,machine_ref,issue_type,diagnosis,target_object,action,before_value,after_value,status,started_at,finished_at,rollback_ref,evidence_ref,operator,notes
```

- `repair_verification.csv`:

```csv
verify_id,issue_id,host_id,machine_ref,metric,round,checked_at,before_value,after_value,required_state,result,evidence_ref,status,threshold_source,next_expert,notes
```

- `machine_state.json` 顶层固定：

```text
machine_ref,ops_patrol_ref,input_issue_count,resolved_issue_count,unresolved_issue_count,blocked_issue_count,machine_state,capacity_state,login_state,remaining_risks,next_expert,repair_session_ref,verified_at,open_items
```

终态取值：

```text
ready_for_use
partially_repaired
unrepaired
manual_intervention_required
skipped
```

`ready_for_use` 表示实验机器和选定隔离载体可用；它不代表目标产品可用。交付前机械解析两个 CSV 和 JSON，列数不完全匹配时必须修正原产物，不得交付半结构化文本。
