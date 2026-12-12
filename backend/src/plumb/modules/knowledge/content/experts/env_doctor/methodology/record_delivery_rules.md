---
title: "兼容记录收口与交付边界"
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


## 兼容记录收口规则

6. 诊断命令返回非零但 stdout 已包含关键观测时，不得把全部兼容项判为失败；按项登记可用输出，仅重测缺失或失败的条件。避免用一条无关的末尾失败 `&&` 掩盖全部成功观测。
7. `details` 只允许包含 `compatibility`；环境模式、产品、版本、健康检查等属于原计划，不在 compatible 阶段重复提交。
8. 全部六项 `compatible` 且当前证据可支撑时，顶层 compatibility status 写 `compatible`。
9. 如果原计划 requirement 越界到产品安装、产品服务启动或产品健康验证，本专家不得重写该字符串来“凑通过”。保留实际观测，把计划缺陷写为缺口并请求 `predeploy_planner` 修订；不要在环境阶段代替产品部署专家做事。

成功收口使用且只使用：

```json
{"stage":"compatible","summary":"...","evidence_ids":[],"details":{"compatibility":{"status":"compatible","checks":[{"aspect":"...","requirement":"原 requirement 原文","observed":"...","status":"compatible","evidence_ids":[]}]}}}
```

`machine_state.json` 只有在环境记录成功后才可写 `ready_for_use`。产品尚未安装、服务尚未启动、端口尚未监听、HTTP 未验证都不是环境 blocked 的理由。若这些未闭合事项的上游回执已分类为 `probe_path_unsupported`，`next_expert` 也必须写 `deployment_engineer`，由其完成载体原生等价归因；不得送回同一宿主视角路径反复验证，也不得回 `predeploy_planner` 循环。
