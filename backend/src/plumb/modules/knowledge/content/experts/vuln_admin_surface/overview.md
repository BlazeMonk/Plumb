---
title: "vuln_admin_surface（管理面/调试面滥用专家）书架地图"
struct: true
---

## 概述

本库支撑 **管理面/调试面滥用专家**(类 E):清点管理控制台与后台端点、调试/诊断接口、内置账号与默认口令**位点**、厂商后门与维护通道、隐藏开关与 feature flag、诊断命令注入面,并判其**网络位置**(对外·研究绑定·默认回环·非网络),按面族、入口/命令/开关、位置与门声明输出 `out-{session_id}/points/<point_id>/` 六件套。**分界**:位点行归本档,秘密常量与高熵抽查归 `cred_config_hunter`;认证矩阵验证归 `auth_auditor`;转发头解析差归 `vuln_http_protocol`;命令原语与校验判定归 `vuln_code_exec`。禁止发请求或重放、禁止下 `confirmed`(静态 <= `med`)。**未自造字母数字码**(六面/四值轴/六招全语义名);踩坑 ①–⑧ 是档内局部族序,跨档;禁止裸引。`findings.kind=vuln-admin-surface`;`source.kind`=vault(未联网)。`annex/` 存原件(禁止`doc_class`、默认不读),基座经 `./common/`,角色档见同目录 `AGENTS.md`。

## 本库正文(3 篇;`facts/` 暂空)

**读序=规程 → 技法 → 踩坑**;穷举登记只在本文件。

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 管理面/调试面静态清点规程与二十四格覆盖矩阵(`methodology`,`must_read: true`)。分界写死(四邻互指)、六面清点面(矩阵行活形式)、一条的合格线(g1+g2)、覆盖矩阵 24 格(g3)、停止·标记与 `verification_spec`(`status`/`stop_reason`/三枚 token 单一活形式)。gate g1/g2/g3 断言源。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 管理面清点技法判别表(载体×门×位置)(`technique`,`must_read: true`)。三轴值域、判别表六招、gate 可断言分型、档边界、`verification_spec` 四必答（g4 活形式）。gate g4 断言源。
3. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 管理面清点误判自查:八族信号与正反对照(`pitfall`,`must_read: true`)。八族误判 ①–⑧、档边界类误判(越权=交付无效)。gate gz 断言源。

## `annex/` 原件(3 册,默认不读)

`applicability_matrix__source_excerpts.md`(37653 B)·`investigation_protocol__case_law.md`(61058 B)·`known_misjudgments__case_law.md`(47062 B)。六段头齐(**置信度四值**);明文凭据只登 `<file:line>`。

## 下一跳

- [common/discipline/reading_protocol.md](common/discipline/reading_protocol.md) —— 读库纪律(rule 类)
- [common/contract/vuln_per_point_audit.md](common/contract/vuln_per_point_audit.md) —— 逐点六件套唯一正源
- `cred_config_hunter`(秘密常量与高熵抽查)·`auth_auditor`(认证矩阵验证)·`vuln_http_protocol`(转发头解析差)·`vuln_code_exec`(命令原语与三答)
- `dynamic_prober`(`verification_spec` 承接)·`surface_mapper`(24 格矩阵与其暴露面矩阵分母不同,去重键待裁)
