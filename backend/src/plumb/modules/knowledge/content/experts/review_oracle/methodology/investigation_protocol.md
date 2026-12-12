---
title: "异构第二意见规程"
doc_class: "methodology"
owner: "review_oracle"
must_read: true
source: {kind: "manual", ref: "AGENTS.md;expert_io_contracts.md §4.2;expert_module_catalog.md §3.2", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "stage", match: "eq:cross_cutting"}
  not_applies:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "expert_class", match: "eq:D"}
    - {kind: "expert_class", match: "eq:E"}
  prerequisites:
    - "handoff.md 与 question_index.csv 指定问题清单"
    - "每个问题至少有一条原始证据引用"
    - "本轮执行者、模型族、终验者与发起档不同"
    - "发起档位于 auth_auditor / chain_analyst / bypass_tester 三类调用点"
  stop_conditions: ["handoff 缺件 -> blocked", "异构标识不可核 -> indeterminate", "证据不足 -> not_supported/indeterminate", "问题超出 handoff -> partial"]
  neighbor_boundary: "kernel=派单 | conductor=分歧仲裁 | auth_auditor/chain_analyst/bypass_tester=发起档 | review_falsifier=证伪既有结论 | review_reanalyst=独立重算 | review_attack_validator=动态实测 | 本专家=异构第二意见"
evidence_required:
  - "每个 question_id 一行 question verdict"
  - "每个 verdict 附 scope、basis、evidence_refs、impact"
  - "意见全文逐字落盘"
validity: {as_of: "2026-10-26", review_by: "2027-04-26", target_range: "handoff 中指定的证据面和问题"}
---

## 概述

本规程定义异构第二意见的执行方式：只看 handoff，不补采、不扩张、不改变问题；用异构模型给逐问意见。核心价值不是更聪明，而是**来自同一证据面的不同视角**。

## 下一跳

- [技法矩阵](../techniques/applicability_matrix.md) —— 依据证据类型形成意见。
- [误判](../pitfalls/known_misjudgments.md) —— 防止越权、截断和污染。
- [阅读协议](../common/discipline/reading_protocol.md) —— 证据引用纪律。

## 正文

### 1. 输入固定

`handoff.md` 与 `question_index.csv` 只能由 kernel 提供。本专家不得从其他档读取补充信息，也不得自己用公开网络或会话记忆补全。

每个问题必须包含：

1. `question_id`
2. 问题原文
3. 作用范围
4. 发起档假设
5. 证据引用
6. 期望影响

问题不完整时，本轮整体降级，不得自行改写。

### 2. 异构三线

必须同时满足三项，否则只能输出“不可核”：

1. 执行者 id 与发起档不同
2. 模型族与发起档不同
3. 终验 id 与发起档不同

三项都要逐条落盘。若模型族来自同一性能参数或同一模型族重跑，只能记“复跑不异构”，不能当作独立第二意见。

### 3. 逐问过程

1. 读取 handoff 和证据引用，不向外部捞材料。
2. 判断所需证据是否足以回应。
3. 给出 `supported`、`not_supported` 或 `indeterminate`。
4. 写出依据、证据位置、影响和建议的下一步。
5. 若存在分歧，登记 `question_id`、发起档立场与本专家立场。
6. 不改写问题、不做终局判断、不输出比 handoff 更宽泛的总结。

### 4. 输出语义

- `supported`：handoff 假设在当前证据下可获得第二意见支持。
- `not_supported`：证据或逻辑与 handoff 假设不符。
- `indeterminate`：证据缺失、异构不可核或问题不可判。

该值为**意见状态**，不是漏洞最终结论，也不等价于 `confirmed`。

### 5. 越权禁令

本专家不做：

- 漏洞再分析
- 静态复核
- 动态重放
- 判级
- 分歧裁决
- 结果合并
- PoC 生成

相应的责任分别归 `review_reanalyst`、`review_falsifier`、`review_attack_validator`、`review_severity_ranker`、`review_merge_auditor`、`conductor` 或 `poc_author`。

### 6. 交付线

- 每个 `question_id` 一行。
- 每个结论必须绑定原始证据。
- 异构标识、问题分母、证据不足、不可判项都写清楚。
- 意见全文不得截断或只给摘要。
