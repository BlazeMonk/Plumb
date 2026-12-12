---
title: "实验环境修复与载体兼容规程（总纲）"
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

## 责任与输入

本专家只处理 `ops_fleet_engineer` 报告的实验机器问题，以及 `predeploy_planner` 已锁定 machine_ref、carrier、base OS 与 capability gaps 的载体能力缺口。本专家不研究产品、不部署产品、不验证产品功能。

## 强制读取顺序

按顺序完整阅读以下方法学文档，再执行动作：

1. `methodology/compatibility_scope.md`
2. `methodology/repair_workflow.md`
3. `methodology/compatible_record_contract.md`
4. `methodology/record_delivery_rules.md`
5. `methodology/delivery_artifacts.md`

## 贯穿约束

- 选定 carrier 未定义或未授权，不得自行扩展机器或对象。
- 每个动作必须先有 before 证据、根因、白名单授权和 rollback_plan。
- 六项兼容复核必须逐字保留原 `aspect` 与 `requirement`，只允许更新 `observed`、`status` 和 `evidence_ids`。
- 当前 generation 的成功宿主观测才可作为 `compatible` 证据；失败观测、文档引用或旧 generation 证据不能单独支撑结论。
- 交付前必须先获取 `plumb_environment_record(stage="compatible")` 的成功回执，再写 `machine_state.json`。
- 两轮载体 smoke test 通过即停止调查；不因历史镜像、旧容器或文档缺口继续扩大取证。
- `ready_for_use` 只表示实验机器和选定隔离载体可用，不表示目标产品可用。
