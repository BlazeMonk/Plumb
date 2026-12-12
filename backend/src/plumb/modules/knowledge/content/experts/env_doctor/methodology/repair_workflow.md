---
title: "实验环境修复执行与验证流程"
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

## 3. 修复流程

1. 固定输入分母，读取 machine_ref、issue、阈值和蓝图。
2. 采集 before 证据：工具/服务状态、版本、架构、资源、进程或连接读数、错误原文。
3. 判断根因对象；禁止只靠退出码或日志文本定因。
4. 确认动作在 `runner.tool_whitelist` 内，并写 rollback_plan。
5. 执行一次最小修复；同一根因无新证据不得改用更激进方案。
6. 用同机、同 issue、同指标、同阈值复测；载体类至少两轮 smoke test，两轮之间有实际间隔。
7. 成功后在同工单调用 `plumb_environment_record(stage="compatible")`。
8. 把开放事项写入 `open_items` 并按根因交接：`probe_path_unsupported` 与产品安装、启动、依赖、首次初始化、实际服务身份、健康或功能缺口交给 `deployment_engineer`；机器资源缺口交给 `ops_fleet_engineer`；只有必须更换机器/载体/系统蓝图才交给 `predeploy_planner`。

资源读数至少两轮；不用单次采样替代。
