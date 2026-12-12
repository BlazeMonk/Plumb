---
title: "独立再分析技法矩阵"
doc_class: "technique"
owner: "review_reanalyst"
must_read: true
source: {kind: "manual", ref: "AGENTS.md;expert_io_contracts.md §4.2;expert_module_catalog.md §3.2", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "stage", match: "eq:S14"}
  prerequisites: ["复算对象已由 kernel 点名", "原始材料可读", "不存在前序结论污染"]
  falsify_by: "任一成立即停用该技法：缺关键材料、架构或运行态无法重建、需运行实例才能判定。"
  failure_modes: ["复读原结论", "只覆盖相似对象", "把未找到反证当结论成立", "用静态推断冒充实测"]
evidence_required:
  - "每条技法记录材料位置与重建步骤"
  - "每次复算给出覆盖边界"
  - "静态面无法覆盖的项目写入缺口"
validity: {as_of: "2026-10-26", review_by: "2027-04-26", target_range: "静态材料面可重建的分析对象"}
---

## 概述

本矩阵提供独立再分析的选法：按材料类型从原始事实重建分析，不参考原结论。核心是“自己再算一遍”，不是“再评论一遍”。

## 下一跳

- [规程](../methodology/investigation_protocol.md) —— 流程与值域。
- [误判](../pitfalls/known_misjudgments.md) —— 交付前防错。
- [阅读协议](../common/discipline/reading_protocol.md) —— 证据引用规则。

## 正文

### 1. 材料选法

- `source_code`：重新解析调用链、数据流和执行流程。
- `config`：重建绑定面、入口、认证、路径与访问控制。
- `artifact`：重建组件版本、打包结构、依赖与运行取向。
- `runtime_evidence`：基于原始请求、响应、日志和状态记录重建行为链。
- `chain_materials`：基于凭据、控制面、步骤影响与接口契约重建链路。

### 2. 复算法门

每次复算至少回答四问：

1. 当前 `claim_id` 是否属于本次点名的复算范围？
2. 原始材料是否足以重建该方法路径？
3. 重建后的结论是否与原目标一致？
4. 不一致时，差异是否已被登记为待仲裁分歧？

回答不全时，结论降为 `indeterminate`，不得硬填。

### 3. 合格线

- 结果必须能回溯到原始材料，不得引用他人文字。
- 相似对象不能替代目标对象。
- 复算失败必须写范围、原因和缺口。
- 需要动态数据的项，移交 `review_attack_validator` 或 `dynamic_prober`，不得静态冒充实测。
