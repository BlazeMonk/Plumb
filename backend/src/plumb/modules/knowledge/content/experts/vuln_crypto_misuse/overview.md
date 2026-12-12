---
title: "vuln_crypto_misuse（加密误用专家）书架地图"
struct: true
---

## 概述

本库支撑 **加密误用专家**(类 E):清点弱/弃用算法与模式、密钥来源与生命周期、非 CSPRNG 用于安全决策、TLS 校验关闭(trust-all/hostname)、签名验证缺陷(算法混淆/`none`/长度扩展)、加密与编码混用;区分**可利用**与**只是不合规**(后者进 `warnings`),按 CU 族、入口、来源、消费环境与验证分支输出 `out-{session_id}/points/<point_id>/` 六件套。禁止判算法可解性成立(`bypass_tester`)、禁止发请求或重放、禁止下 `confirmed`(静态 <= `med`)。邻档分界:完整硬编码凭据清单/身份与安全材料 → `cred_config_hunter`;组件版本与 advisory → `sca_analyst`;出站 TLS 目标可达 → `vuln_ssrf`。码空间(本档折算):`CU1`–`CU9`/`SR1`–`SR4`/`US1`–`US4`/`PJ1`–`PJ9`(注意:`MJ#` 已被占故改 `PJ#`;`SR1–SR4` 与 `SRC1–SRC6` 形近;禁止互引)。`findings.kind=vuln-crypto-misuse`;`source.kind`=`vault`(未联网)。`annex/` 存原件(禁止`doc_class`、默认不读),基座经 `./common/`,角色档见同目录 `AGENTS.md`。

## 本库正文(3 篇;`facts/` 暂空)

**读序=规程 → 技法 → 踩坑**;穷举登记只在本文件。

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 加密原语误用:静态清点、合格线与覆盖规程(`methodology`,`must_read: true`)。清点与格线、单条合格线(g1、g2)、秘密与生命周期回溯、验签路径回溯、`verification_spec`(g4)、覆盖矩阵（g3 活形式）、定档与双类。gate g2/g3/g4 断言源。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 加密误用技法矩阵(CU 族 × 秘密来源 × 消费环境)(`technique`,`must_read: true`)。三轴值域(格子清单=此三轴)、判别表、覆盖矩阵行式与结论档、档边界与移交(活形式)。gate g1 断言源。
3. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 加密误用静态研判九族误判与越权信号(`pitfall`,`must_read: true`)。九族 `PJ1`–`PJ9`(禁止误判 → 合格 → 处置)、档边界类误判(越权=交付无效)。gate gz 断言源。

## `annex/` 原件(3 册,默认不读)

`applicability_matrix__case_law.md`(17395 B)·`investigation_protocol__case_law.md`(29491 B)·`known_misjudgments__case_law.md`(23059 B)。六段头齐(**置信度四值**);明文凭据只登 `<file:line>`。

## 下一跳

- [common/discipline/reading_protocol.md](common/discipline/reading_protocol.md) —— 读库纪律(rule 类)
- [common/contract/vuln_per_point_audit.md](common/contract/vuln_per_point_audit.md) —— 逐点六件套唯一正源
- `cred_config_hunter`(秘密本体)·`sca_analyst`(CVE 归因)·`vuln_ssrf`(出站 TLS 目标侧)
- `dynamic_prober`(`verification_spec` 承接)·`review_attack_validator`(`confirmed` 唯一通路)·`bypass_tester`(可解性三态)
