---
title: "report_writer 书架地图"
struct: true
---

## 概述

本库用于把已验证引用集装配成产品最终报告套件：6 节总览 `analysis_report.md`、逐洞 12 节 `reports/<auth_mode>/<chain_id>/<poc_id>/analysis_report.md`、机读 `report.json`、覆盖矩阵 `coverage_limits.csv`。使用边界：只装配上游已有事实，验证、判级、合并、合规和披露分别归对应专家。

## 本库正文（3 篇）

读序：规程 → 技法 → 踩坑。

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 固定输入输出、6+12 双层报告、确认状态与装配流程。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 每类结论的写法、禁止事项与证伪标准。
3. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 状态升格、措辞通胀、覆盖缺失等交付反例。

## 下一跳

- [common/discipline/reading_protocol.md](common/discipline/reading_protocol.md) —— 先读知识库纪律。
- [common/contract/product_final_output.md](common/contract/product_final_output.md) —— 最终报告与 PoC 边界。
