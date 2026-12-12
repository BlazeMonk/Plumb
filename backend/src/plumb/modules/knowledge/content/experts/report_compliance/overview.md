---
title: "report_compliance 书架地图"
struct: true
---

## 概述

本库用于审查最终报告与对外材料的合规边界，输出 `compliance_review.md` 和 `lint_results.csv`。使用边界：只检查、只定位、只给整改建议；不改报告、不代写终稿、不自动外发。

## 本库正文（3 篇）

读序：规程 → 技法 → 踩坑。

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 输入输出、六类规则、零命中验证和状态约束。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 每类规则的具体检查法、pass 条件与失败处置。
3. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 假 pass、静默放行、规则扩大化和敏感信息误写等反例。

## 下一跳

- [common/discipline/reading_protocol.md](common/discipline/reading_protocol.md) —— 先读知识库纪律。
- [common/discipline/delivery_discipline.md](common/discipline/delivery_discipline.md) —— 覆盖分母与零发现要求。
