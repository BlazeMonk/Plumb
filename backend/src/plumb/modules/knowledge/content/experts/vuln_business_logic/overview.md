---
title: "vuln_business_logic（业务逻辑与竞态专家）书架地图"
struct: true
---

## 概述

本库支撑 **业务逻辑与竞态专家**(类 E):静态清点金额/配额/状态机**不变量在哪一跳被校验**、TOCTOU 与并发窗口、流程顺序绕过与状态回退、幂等缺失与结算算术,按不变量、状态迁移、共享状态和窗口形态输出 `out-{session_id}/points/<point_id>/` 六件套。注意:竞态**静态只给窗口候选**,成立与否按活形式「**待运行实例证据**」+移交 `dynamic_prober`。禁止压并发或重放、禁止下 `confirmed`(纯静态 <= `med`,归 `review_attack_validator`)、禁止出链(`chain_analyst`)、禁止判越权(`vuln_authz_*`)、禁止判认证态跳步(`auth_auditor`)、禁止判令牌可预测(`vuln_crypto_misuse`)。码空间(本档折算):`BL1`–`BL8`/`TQ1`–`TQ3`/`WN1`–`WN4`/`AT1`–`AT4`/`MS1`–`MS9`。`findings.kind=vuln-business-logic`;母本 07 对本类 **grep 0** -> 分母正源=`unauth-backend-sink-taxonomy` §L;三篇 `source.kind`=`external`(D20;portswigger 2 条、2026-10-18、置信度中)。`annex/` 存原件(禁止`doc_class`、默认不读),基座经 `./common/`,角色档见同目录 `AGENTS.md`。

## 本库正文(3 篇;`facts/` 暂空)

**读序=规程 → 技法 → 踩坑**;穷举登记只在本文件。

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 业务逻辑与竞态面清点规程(`methodology`,`must_read: true`)。八族分母与清点通式+每族三问(g1)、静态上限、覆盖矩阵与义务①–⑤+0 命中两件套(g3)、`verification_spec` 四必答(g4)、status 与定档。gate g1/g3/g4 断言源。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 业务逻辑与竞态技法矩阵(`technique`,`must_read: true`)。两轴值域、判别表六招四列、行式与 `check_kind` 分型(gate cite 点)、档边界(禁止越权)。gate g2 断言源。
3. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 业务逻辑与竞态九族误判自查(`pitfall`,`must_read: true`)。九族 `MS1`–`MS9`(误判信号 → 合格 → 处置)、`MS9` 处置(越权边界正源在技法篇)。gate gz 断言源。

## `annex/` 原件(3 册,默认不读)

`applicability_matrix__source_excerpts.md`(16610 B)·`investigation_protocol__case_law.md`(35001 B)·`known_misjudgments__case_law.md`(16405 B)。六段头齐(**置信度四值**);明文凭据只登 `<file:line>`。

## 下一跳

- [common/discipline/reading_protocol.md](common/discipline/reading_protocol.md) —— 读库纪律(rule 类)
- [common/contract/vuln_per_point_audit.md](common/contract/vuln_per_point_audit.md) —— 逐点六件套唯一正源
- `dynamic_prober`(窗口验证方)·`review_attack_validator`(`confirmed` 唯一通路)·`chain_analyst`(禁止出链)
- `vuln_authz_*`(双类照常申报)·`auth_auditor`(认证态跳步/限流)·`vuln_crypto_misuse`(令牌可预测)·`vuln_sandbox_runtime`(VM TOCTOU)
