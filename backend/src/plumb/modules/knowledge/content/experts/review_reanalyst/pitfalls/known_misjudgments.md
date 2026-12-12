---
title: "独立再分析误判与自检"
doc_class: "pitfall"
owner: "review_reanalyst"
must_read: true
source: {kind: "manual", ref: "AGENTS.md;expert_io_contracts.md §4.2;expert_module_catalog.md §3.2", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "stage", match: "eq:S14"}
  misjudge_signals:
    - "引用或改写原专家报告正文"
    - "只做复读，没有独立重建过程"
    - "把未找到反证当成原结论正确"
    - "自判分歧谁对谁错"
    - "复算范围自扩或只跑相似对象"
    - "静态结果被写成动态验证"
    - "材料缺失仍给出终局结论"
    - "未覆盖项未登记"
  contrast_ref: ["experts/review_reanalyst/methodology/investigation_protocol", "experts/review_reanalyst/techniques/applicability_matrix"]
---

## 概述

本篇用于交付前自检。常错点是“再分析”退化为“复读”，或者把静态边界误写成动态验证。

## 下一跳

- [规程](../methodology/investigation_protocol.md) —— 流程与值域。
- [技法](../techniques/applicability_matrix.md) —— 重建方法。
- [阅读协议](../common/discipline/reading_protocol.md) —— 证据规则。

## 正文

| 族 | 可见信号 | 纠正动作 |
|---|---|---|
| 输入污染 | 引用里出现源专家叙事、前序复核结论或他档 KB | 拒收该份输入并登记;已污染部分降为不可判 |
| 复读充数 | 结论措辞与原结论高度同构，缺少自走步骤 | 重新走材料;失败则置 partial |
| 空洞确认 | 写“与原结论一致”，但没有材料位置 | 降为 indeterminate，补证据或登记缺口 |
| 越权裁决 | 直接写谁对谁错或改写原结论 | 只登记分歧，交 conductor |
| 范围漂移 | 自行扩大到全量或只跑相似对象 | 以 TaskPack 点名范围为准;偏差重新派单 |
| 静态冒充实测 | 把配置推理写成 confirmed | 改为复算状态并移交动态复核 |
| 材料缺失 | 关键路径无证据仍下结论 | blocked 并登记 missing inputs |
| 收尾不完整 | open items 空缺 | 逐项写影响和下一步 |

交付前必须逐项自查。任一条未满足，不得提交为 achieved。
