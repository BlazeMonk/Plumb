---
title: "异构第二意见技法矩阵"
doc_class: "technique"
owner: "review_oracle"
must_read: true
source: {kind: "manual", ref: "AGENTS.md;expert_io_contracts.md §4.2;expert_module_catalog.md §3.2", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "stage", match: "eq:cross_cutting"}
  prerequisites: ["handoff 问题清单可读", "原始证据引用可回溯", "异构标识可核"]
  falsify_by: "任一成立即不得作为独立意见：同一模型族重跑、同一 session 复用、证据超出 handoff 或问题被改写。"
  failure_modes: ["改写原问题", "意见空洞", "证据引用不可回溯", "越权改判"]
evidence_required:
  - "每问一条 verdict"
  - "每条 verdict 有独立证据位置"
  - "若分歧，写清两侧立场与影响"
validity: {as_of: "2026-10-26", review_by: "2027-04-26", target_range: "handoff 可支撑的问题面"}
---

## 概述

本矩阵说明异构第二意见应如何依据源码、配置、制品和运行证据判断问题。它不重算整个链路，只回答 handoff 中的具体问题。

## 下一跳

- [规程](../methodology/investigation_protocol.md) —— 异构阈值和输出语义。
- [误判](../pitfalls/known_misjudgments.md) —— 关注截断和越权。
- [阅读协议](../common/discipline/reading_protocol.md) —— 证据引用规则。

## 正文

### 1. 问题类型与意见面

- 源码问题：核对调用关系、数据流、控制点或执行路径。
- 配置问题：核对绑定面、认证面、网关路径或组件开关。
- 运行证据问题：核对响应、状态、日志和控制组的一致性。
- 链路假设问题：核对步骤、材料、接口、副作用和最终影响。
- 法规或披露问题：核对标签、适用范围与风险表述。

### 2. 意见写法

每问固定写四件事：

1. 结论：`supported`、`not_supported` 或 `indeterminate`
2. 依据：逻辑链或证据面
3. 证据：`file:line`、配置键或原始证据引用
4. 影响：该问题是否支撑发起档的下一步动作

如果无法回答，必须写“不可判原因”和“缺少什么”，不得用泛化描述替代。

### 3. 边界

- 不改写 handoff 问题
- 不补佐证
- 不对相似问题扩张
- 不用摘要替代全文
- 不输出比问题更高的终局结论
