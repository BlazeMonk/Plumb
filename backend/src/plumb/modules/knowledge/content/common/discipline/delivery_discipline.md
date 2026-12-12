---
title: "交付纪律（status、缺口与收口）"
owner: "common"
doc_class: "rule"
must_read: true
source: {kind: "manual", ref: "当前 delivery/v2 实测与 kernel 终态规则", at: "2026-11-05"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "prefix:"}
  not_applies: []
  enforcement:
    - "kernel_gate:goal_coverage 必须覆盖 acceptance 全部 ID"
    - "kernel_gate:status 与 coverage 自洽（complete -> 全 met）"
    - "forbidden:self_declare_achieved"
    - "agents_clause:可拆且授权时优先派发 subagent；运行中＋等待中合计 ≤5；subagent 不新增权限，终态仍由本档验收"
---

## 正文

## 1. status 三态

| 情形 | status | 必须同时写 |
|---|---|---|
| acceptance 全部 `met` 且各有证据 | `complete` | `goal_coverage` 逐条理由 |
| 做了一部分、判据未满 | `partial` | 哪些项未 met + 缺什么 + `open_items` |
| 前置不可得，无法开展 | `blocked` | 缺件、属主、最小解除条件 + `open_items`、`runtime_prerequisite_gaps` 或 `external_input_requests` |

- `achieved` 是 kernel 后续推导的终态，专家交付中禁止自填。
- `candidate`、`refuted`、`not_ready`、`blocked_xxx` 是 artifact 或研究结论词，禁止写进 `Delivery.status`。
- 错误的输出格式是可修复问题，不能用 `blocked`；完整 blocker 报告也不能写成 `complete`。
- **静态审计专家的 `complete` + 深度底线**：核心高危语义单元必须深度穷尽审计，禁止为图快把核心路径草率丢进 `unresolved`；当核心高危面已深度闭环、三件套与真实候选点包均已按合同生成且剩余长尾缺口已如实登记为 `unresolved` + `open_items` 时，顶层 `Delivery.status` 必须填 **`complete`**（由内核裁定 `accepted_with_gaps` 放行至下游验证），**禁止因存在合法长尾缺口而自填 `partial` 导致真候选被拒**。
- **静态交接门禁口径（如 `g4`）**：静态审计专家只要为候选点交付了完整的触发条件、三形态请求/验证桩与预期差异供 `dynamic_prober` 使用，该验证交接门禁即报 **`met`**，禁止以“静态阶段未发请求”为由自标 `unmet`。

## 2. 缺口与建议

- 有未覆盖项、工具失败、证据不足或等待外部输入时，必须在 `open_items` 写明：对象、影响、依据、缺口、移交对象或最小解除条件。
- 建议动作优先放在对应 artifact 的建议区；目标运行态缺 listener/route/binding/lifecycle/context 时用 `runtime_prerequisite_gaps`，需要真正的用户/平台/厂商材料时用 `external_input_requests`，需要已接纳上游产物时用 `material_dependencies`。
- **公网/外部情报不是硬门槛**：若取源能力、allowlist 或公开资料缺失，将可见证据收口为 `partial`，并在 `open_items` 中登记该证据缺口；禁止把这类普通情报缺口升级成 `external_input_requests`，也禁止让其它专家调度因此停摆。
- 无发现是合法结论，但必须写清分母、命中/未命中和未覆盖面；不能因 0 命中而删除验收项。

## 3. 自检与收口

1. 交付前先检查当前 TaskPack 的 `work_order_id` 和全部 `acceptance_items[].id`。
2. 每个 acceptance 恰好一条 `goal_coverage`；每个准出 item 恰好一条 `exit_gate_coverage`。
3. 每个 `met` 至少引用一个存在的原始证据 ID；文字、CSV、JSON 与证据必须指向同一事实。
4. `partial` / `blocked` 必须保留缺项，禁止把“应该能过”或“准备再测”写成完成。
5. 预算触顶时按已有事实收口为 `partial`，写明截断范围；禁止崩溃退出、静默截断或返回半份文本。
6. 门禁拒收后由 kernel 建 rework，不用旧会话原地补交；恢复真相源是 delivery 记录，不是心跳。

## 4. subagent

能拆成边界独立、产物可分派验收且本会话具备 subagent 授权时，优先并行。运行与等待合计不超过 5 个；超过时等待最早任务完成。subagent 不新增 target、网络、工具、知识库或写盘权限；交付终态、证据引用和门禁自检仍由本档验收。存在顺序依赖、同一写集冲突或持权操作时必须串行；没有 subagent 工具时直接串行，不视为 blocked。

## 5. 图标规则

报告、过程文档、`open_items`、handoff 文本和 evidence 附注中禁止用图标或表情符号承载规范含义；改用完整词：必须、禁止、通过、不通过、待复验、范围外。代码、命令和原样引用不受此约束。
