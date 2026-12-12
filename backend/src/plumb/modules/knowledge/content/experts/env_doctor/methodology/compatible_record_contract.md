---
title: "兼容记录结构与原计划保全契约"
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

## 4. 兼容记录硬约束

修复完成前必须从 `predeploy_planner` 的最终 `recipe.json` 或环境状态打印原兼容计划，并逐字复核：

```text
platform
architecture
package_dependencies
runtime_dependencies
service_management
resources_permissions
```

规则：

1. 六个 aspect 必须各出现一次，顺序不影响，但不能缺项或新增。
2. 每个检查的 `requirement` 必须与原计划字符串完全相同。不得翻译、改写、合并、扩展或自行换成中文表述。
   提交前建立 canonical 与 submitted 两组字符串并逐项比较；空格、冠词、斜杠和标点也必须相同。若宿主返回“recheck the original plan requirements”，先做这项字符级比较，再决定是否重新采集环境证据。
3. 本专家只更新 `observed`、`status`、`evidence_ids`。
4. `evidence_ids` 必须来自本任务当前 generation 的成功宿主观测；失败观测、lab intent/receipt、文档内容、旧 generation 证据不能单独支撑 `compatible`。
5. 提交前先计算六项 `checks[].evidence_ids` 的并集；顶层 `evidence_ids` 必须恰好等于该并集。任何 `observed` 里引用的观测也必须出现在这个并集中，否则宿主会判定“Compatibility cites an observation outside the submitted host evidence_ids”。
