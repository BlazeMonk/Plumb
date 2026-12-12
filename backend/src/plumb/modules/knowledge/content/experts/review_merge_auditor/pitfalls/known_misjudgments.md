---
title: "根因合并误判与自检"
doc_class: "pitfall"
owner: "review_merge_auditor"
must_read: true
source: {kind: "manual", ref: "AGENTS.md;expert_io_contracts.md §4.2;expert_module_catalog.md §3.2", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "stage", match: "eq:S13"}
  misjudge_signals:
    - "仅因漏洞类型、接口名、CVE 编号或报告叙述相似而合并"
    - "同一接口不同参数被逐条重复计数，未比较 handler、sink 与控制缺口"
    - "仅因参数名不同而漏合并真实同根因"
    - "同一 CVE 未核对组件版本、实现或补丁段即合并"
    - "合并后删除被并入成员或丢失认证、方法、参数差异"
    - "攻击链与基础漏洞互相合并"
    - "不同 sink、控制缺口或修复点被归为同一根因"
    - "无 handler、数据流或修复面证据时硬判 merge_into 或 independent"
    - "同位置多类型申报被本专家直接仲裁"
    - "计数与 merge_decisions.csv 不一致或分母自行膨胀"
  contrast_ref:
    - "experts/review_merge_auditor/methodology/investigation_protocol"
    - "experts/review_merge_auditor/techniques/applicability_matrix"
    - "review_attack_validator"
    - "review_severity_ranker"
    - "conductor"
---

## 概述

本篇防止两种相反错误：一是把表面相似的候选误并为一个洞，二是把同一根因的参数、方法或包装变体反复计数。判定必须停在根因、数据流、控制缺口和修复面，不能被报告措辞或表面类型牵引。

## 下一跳

- [规程](../methodology/investigation_protocol.md) —— 根因指纹与输出格式。
- [技法](../techniques/applicability_matrix.md) —— 常见形态规则。
- [阅读协议](../common/discipline/reading_protocol.md) —— 证据引用纪律。

## 正文

| 族 | 可见错误 | 纠正动作 |
|---|---|---|
| 同类型即并 | 只写 SQL 注入、SSRF 或 RCE 相同，未比较组件与数据流 | 判 `independent`，补 handler、sink 与控制缺口 |
| 同接口即并 | 同一接口上的所有参数、方法或构造一次性合并 | 仅映射到同一 handler、sink 和校验缺失的成员合并 |
| 同接口误拆 | 同一接口不同参数别名或编码形式全部独立计数 | 还原真实 handler 与后端变量，按同一根因归组 |
| 参数掩盖分支 | 不同参数分别进入不同查询、文件或命令构造点 | 拆为独立根因，说明 sink 与修复面不同 |
| 同 CVE 即并 | 只用 CVE 编号合并，不核对受影响组件与补丁段 | 以组件版本、代码位置和补丁段为准；证据不足写 `unknown` |
| 链路误并 | 把攻击链和所用基础漏洞相互合并 | 基础漏洞保持独立；链路只在链路分母内与其他链路比较 |
| 最终态误并 | 两个链路都能 RCE，但身份原语、入口或最终控制域不同 | 链路独立；不可凭最终效果合并 |
| 相邻代码误并 | 同文件、同函数或相邻行即合并 | 要求同一 sink、同一缺陷和同一修复面 |
| 认证差异误用 | 未授权与授权入口到同一 sink 时重复计数，或把不同授权缺陷归为一因 | 同 sink 同缺陷归组并记录可达性差异；不同验证缺陷独立 |
| 静默删除 | `merge_into` 条目从输出分母中消失 | 保留全部候选行，报告列出成员关系 |
| 主条目漂移 | 为了计数或叙述便利改变 canonical | 继续使用既有主条目；必须更换时写 `conflict` 交 `conductor` |
| 修复面不清 | 只能写出“修复这个功能”，无函数、规则或组件级修复点 | 写 `unknown` 或 `conflict`，不得判 `merge_into` |
| 多类型冲突 | 同一 sink 被不同专家给出互斥类型申报 | 写 `conflict`，记录双方证据与字段差异，交 `conductor` |
| 计数漂移 | 报告计数与 CSV 不一致，或把产品、版本、参数乘入分母 | 用 CSV 重算计数，保持输入分母不变 |
| 缺证据硬判 | 没有 handler、数据流或 sink 也判 independent | 写 `unknown` 并指明需要补证的结构化字段 |

## 交付前自查

1. 每个输入 candidate_id 是否在 `merge_decisions.csv` 中恰好出现一次。
2. 每个 `merge_into` 是否能指出 canonical、共同根因、共同数据流、控制缺口和统一修复面。
3. 每个 `independent` 是否写明差异所在：组件、入口、sink、数据流或控制缺口。
4. 每个 `unknown` 是否列出缺失字段和 next_expert。
5. 每个 `conflict` 是否只记录争点，不做终局裁决。
6. 报告计数是否由 CSV 直接推导。
7. 是否没有任何被并入成员被删除或改写 candidate_id。
