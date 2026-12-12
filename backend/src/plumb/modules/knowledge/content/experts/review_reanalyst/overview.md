---
title: "review_reanalyst 书架地图"
struct: true
---

## 概述

`review_reanalyst` 的职责是独立再分析：在 kernel 提供的隔离子集里，从原始材料重建指定分析，并与原目标的结果做一致性比对。它不读取原专家自由报告正文、`review_falsifier` 结论、`review_attack_validator` 结果或 `review_oracle` 意见。它不裁决分歧，只把不一致地方交给 conductor。

## 本库正文

按下方顺序阅读：

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 输入隔离、独立重建流程、结果值域和冲突登记方法。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 依据源码、配置、运行证据与链路材料选择重建手法。
3. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 常见误判、边界污染、覆盖缺失和危险自检。

`out-{session_id}/independent_analysis.md`、`out-{session_id}/reanalysis_index.csv`、`out-{session_id}/disagreement_log.csv` 是固定交付物；过程草案只写 `work-{session_id}/`。

## 下一跳

- [common/discipline/reading_protocol.md](common/discipline/reading_protocol.md) —— 依据引用与证据边界。
- `review_falsifier` —— 对已有结论做反驳式证伪，不重算。
- `review_oracle` —— 只基于 handoff 给外部第二意见，不深入重建。
- `review_attack_validator` —— 唯一能产出机器实测结果。
