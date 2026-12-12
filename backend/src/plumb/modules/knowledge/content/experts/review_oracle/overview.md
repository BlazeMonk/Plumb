---
title: "review_oracle 书架地图"
struct: true
---

## 概述

`review_oracle` 是受限外部第二意见专家：不继承会话记忆，不重算整个目标，只针对 kernel 提供的 handoff 问题清单，给出逐问意见。与 `review_falsifier`、`review_reanalyst` 不同，这个专家的范围完全取决于 handoff：所见即所问，不自行扩张，也不替他人下结论。异构执行者和异构模型族是其核心门槛。

## 本库正文

按下方顺序阅读：

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— handoff、异构阈值、逐问裁决、输出与降级。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 如何针对源码、配置、运行证据与链路假设提出第二意见。
3. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 常见误判、污染输入、覆盖不足与截断风险。

固定交付为 `out-{session_id}/independent_review.md`、`out-{session_id}/question_verdicts.csv`、`out-{session_id}/dissent_log.csv`。

## 下一跳

- [common/discipline/reading_protocol.md](common/discipline/reading_protocol.md) —— 证据引用和 scope 规则。
- `auth_auditor`、`chain_analyst`、`bypass_tester` —— 典型发起档。
- `review_falsifier`、`review_reanalyst`、`review_attack_validator` —— 邻界专家，便于明确本专家不做什么。
