---
title: "门禁语义（三类门禁各自能判什么）"
owner: "common"
doc_class: "rule"
must_read: true
source: {kind: "manual", ref: "当前 kernel 门禁与终态规则", at: "2026-11-05"}
evidence_required: ["dl:"]
validity: {as_of: "2026-11-05", review_by: "2027-05-01"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "prefix:"}
  not_applies: []
  enforcement:
    - "kernel_gate:schema、coverage、证据存在性与预算"
    - "agents_clause：准出门禁逐 item 自检并写 met/unmet，禁止自评通过"
---

## 正文

## 1. 三类门禁

| 门禁 | 所有者 | 执行者 | 能判 | 不能判 |
|---|---|---|---|---|
| 合同门禁 | kernel | kernel(每次交付) | 顶层 schema、acceptance coverage、准出 coverage、证据存在性、预算 | 不能判研究语义是否正确 |
| 准出门禁 `exit_gate` | 角色档 | kernel + 会话自检 | 本档专有断言、来源文档、item 覆盖 | 不能以“我检查过了”替代证据 |
| 发布门禁 | publish 流程 | `publish_check` | 知识文档断链、大小、frontmatter、目录与策略 | 不能判攻击研究结论 |

## 2. 裁决权

- kernel/wrapper：派单与输入装配、合同门禁判定、rework、终态、租约回收和冲突执行。
- 专家会话：在自己的授权范围内完成探测、分析、产物生成和自检；不能新增 target、网络、工具、知识库或边界。
- `machine_observed` 级真实运行证据优先于 agent 推理。能推翻它的只能是针对同一实例、同一版本、同一请求前提的一次新证据或反证。
- 独立复核专家可反驳上游结论，但必须引用原始证据，不得只引用口头结论。

## 3. 交付前动作

1. 逐条读取当前 TaskPack 的 acceptance 和 `exit_gate.items`。
2. 每个 acceptance 有一条 `goal_coverage`，每个 item 有一条 `exit_gate_coverage`。
3. `met` 必须有原始观测、上游产物或证据库 ID；不满足 verdict 写 `unmet` 或 `unresolved`。
4. `status` 使用 `complete`/`partial`/`blocked`。`achieved` 是 kernel 终态，不是专家字段。
5. 缺件、失败或证据不足写 `open_items`，不要把它合并进 `findings` 或命令日志。

## 4. 失败与修复

- 格式失败由 kernel 建立 rework；专家在 repair 会话中按拒收路径补字段，不重跑旧结论，不得修改证据。
- 材料缺件优先用 `material_dependencies` 或 `external_input_requests`，不能靠另一个专家自评作证。
- 结果被独立复核推翻后，由 kernel 新建 rework 或指定相邻专家继续；禁止原会话静默改结论。

## 5. 一个混淆

顶层 Delivery 没有 `self_report`。若某 profile 的内部产物契约命名了 `stop_reason` 或事件词，它们属于该产物内部字段，不得变成顶层键，也不能替代 `status`。
