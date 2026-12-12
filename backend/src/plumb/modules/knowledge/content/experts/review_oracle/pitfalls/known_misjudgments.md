---
title: "异构第二意见误判与自检"
doc_class: "pitfall"
owner: "review_oracle"
must_read: true
source: {kind: "manual", ref: "AGENTS.md;expert_io_contracts.md §4.2;expert_module_catalog.md §3.2", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "stage", match: "eq:cross_cutting"}
  misjudge_signals:
    - "没有给出完整异构标识"
    - "问题被改写或有逻辑被替换"
    - "意见只给同不同意，没有证据位置"
    - "自行补采材料或使用会话记忆"
    - "把 handoff 中的发起档假设改写成终局结论"
    - "输出被截断或保留成摘要"
    - "把未派单写成无分歧"
    - "把静态意见写成动态实测"
    - "对相似对象代替点名单"
    - "缺件时未登记 open items"
  contrast_ref: ["experts/review_oracle/methodology/investigation_protocol", "experts/review_oracle/techniques/applicability_matrix"]
---

## 概述

本篇防止异构第二意见退化成主观复读或无效意见。核心检查项是输入边界、证据完整性和异构可核性。

## 下一跳

- [规程](../methodology/investigation_protocol.md) —— 输入与异构阈值。
- [技法](../techniques/applicability_matrix.md) —— 意见生成方式。
- [阅读协议](../common/discipline/reading_protocol.md) —— 证据引用规则。

## 正文

| 族 | 可见信号 | 纠正动作 |
|---|---|---|
| 同族复跑 | 只有相同模型族或相同 session | 降为不可核，登记异构缺项 |
| 问题漂移 | 只回答相似问题或改写原问题 | 恢复 handoff 原文,不能恢复则 partial |
| 意见空洞 | 只有“同意/不同意” | 补 scope、basis、evidence_refs、impact |
| 输入污染 | 读取源专家正文或他档 KB | 拒收该份输入,登记 blocked |
| 自采补证 | 用池外材料补 handoff | 不认可,只登记缺件,等待 kernel 重新装配 |
| 越权终局 | 写成最终结论或判级 | 改回第二意见并注明非终局 |
| 截断交付 | 只给摘要或只保留结论行 | 意见全文落盘,不可截断 |
| 假无分歧 | 未派单或不可判被写成无分歧 | 改为 indeterminate 并登记 causes |
| 静态冒充实测 | 把意见写成 machine_observed | 明确为 handoff 范围内意见,交动态验证 |
| 面外扩张 | 用相似对象替代 handoff 问题 | 以 question_id 为准,不可扩张 |

交付前逐项自查。任一条不满足,不得提交为 achieved。
