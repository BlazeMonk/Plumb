---
title: "vuln_ssrf（服务端请求伪造专家）书架地图"
struct: true
---

## 概述

本库支撑 **服务端请求伪造专家**(类 E):静态清点出站 sink、判 sink+校验双证、回溯污点并按出站入口×协议面×校验点拆出 `out-{session_id}/points/<point_id>/` 六件套，交 `dynamic_prober`。禁止发请求或重放、禁止下 `confirmed`(纯静态置信 <= `med`)、禁止判绕过、禁止链组合、禁止固化脚本、禁止跨类判定。`annex/` 存原件(禁止`doc_class`、默认不读),基座经 `./common/`。

## 本库正文(4 篇;`facts/` 暂无种子文档)

按 **D26** 收敛:`taint_and_control_faces.md`(源面六类/`taint_path`/二阶四问/校验四查)→ 规程篇 §1/§2 与技法篇 §1;`protocol_faces_and_verification.md`(scheme 值域/登记三件/四必答/双类交界)→ 规程篇 §4;`verdict_faces_misjudgments.md`(结论面)→ 踩坑篇 §2 的 ⑥–⑨ 与 §4;两份误判 annex 按判例源合一册(`.A 取证／.B 结论` 并列,禁止竞争分类)。禁止当内容增量读。**读序=规程 → 技法 → 来源身份专项 → 踩坑**。

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 出站 sink 清点与覆盖矩阵规程(`methodology`,`must_read: true`)。§2 校验四查、§3 覆盖矩阵(义务①–⑤ 与格子清单活形式)、§4 protocol 面与交验(四必答)、§5 终态值域。gate g1/g3/g4 断言源。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 出站面技法矩阵(sink 形态 × 可控度 × 回显)(`technique`,`must_read: true`)。§1 三轴值域(A 六族/`L1`–`L5`/C 四级)、§2 判别表六招、§3 行式与 gate 断言形态、§4 档边界(活形式)。gate g2 断言源。
3. [methodology/origin_identity_effect.md](methodology/origin_identity_effect.md) —— 来源身份与请求构造控制。每个可控出站请求都要区分 URL 外的 method/header/body 控制、目标可见来源、目标身份读取点和同主机/内网信任证据；gate g6 断言源。
4. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 出站面误判自查:取证·结论·动作三面(`pitfall`,`must_read: true`)。§1 取证面五族、§2 结论面四族(⑥–⑨)、§3 动作面(越权=交付无效)、§4 终态与状态词。gate gz 断言源。

**出处**:规程篇与技法篇 `source.kind: "external"`(OWASP 支撑结论性判据,按 D20 取最低权威;正文逐条标 `**external**`+日期+置信度),踩坑篇 `vault`。母本 `S1`–`S12` 与 stage `S1`–`S16` 同名不同域。

## `annex/` 原件(3 册 172,663 B,默认不读)

`investigation_protocol__case_law.md`(§0 三表合一+§7–§14)·`applicability_matrix__payload_forms.md`·`known_misjudgments__case_law.md`(按判例源合册)。六段头齐(**置信度四值**);明文凭据只登 `<file:line>`。

## 下一跳

- [common/discipline/reading_protocol.md](common/discipline/reading_protocol.md) —— 怎么读知识库(必读)
- [common/contract/vuln_per_point_audit.md](common/contract/vuln_per_point_audit.md) —— 逐点六件套唯一正源
- `dynamic_prober`(`verification_spec` 承接)·`review_attack_validator`(`confirmed` 唯一通路)·`bypass_tester`(绕过三态)
- `vuln_crypto_misuse`(TLS trust-all 的归属)·`vuln_http_protocol`(redirect 与协议面交界)
