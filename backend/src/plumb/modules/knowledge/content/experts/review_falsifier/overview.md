---
title: "review_falsifier 书架地图"
struct: true
---

## 概述

本库支撑业务链中的结论反驳门。`review_falsifier` 只审两类结构化输入：具体 `vuln_*` 专家的逐点结论，以及 `chain_analyst` 的逐条链路结论。它不采信叙事报告，不重跑动态请求，不生成 PoC，输出结论是否成立、驳倒哪个必要条件、证据在哪里、驳不倒或驳倒后该交给哪个专家继续分析。

## 本库正文

按下方顺序阅读：

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 固定分母、必要条件拆解、判定线、下一步专家移交与 B 类独立性。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 漏洞点与攻击链的反驳矩阵，以及 `next_expert` / `required_analysis` 映射。
3. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 驳回证据质量、无结果归因与交付前十问。

关键输出契约见同目录 `AGENTS.md`：`analysis_report.md`、`verdicts.csv`、`counter_evidence.csv`。上游自由文本正文不入输入；只使用结构化 claim object 与原始证据。

## 下一跳

- [common/discipline/reading_protocol.md](common/discipline/reading_protocol.md) —— 读库纪律与执行方语义。
- [common/contract/vuln_per_point_audit.md](common/contract/vuln_per_point_audit.md) —— 校对 `vuln_*` 逐点对象。
- `chain_analyst` —— 链路结论的 owner；链路被驳倒时优先交回修正。
