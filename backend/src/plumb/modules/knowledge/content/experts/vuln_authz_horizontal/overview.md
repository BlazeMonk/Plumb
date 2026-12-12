---
title: "vuln_authz_horizontal（水平越权专家）书架地图"
struct: true
---

## 概述

本库支撑 **对象级授权/水平越权专家**(类 E):静态清点「资源标识符从哪来、绑定谁的租户/属主、哪一跳校验归属」,按接口×对象类型×标识来源输出 `out-{session_id}/points/<point_id>/` 六件套与覆盖矩阵，交 `dynamic_prober`。禁止发请求或重放、禁止下 `confirmed`(纯静态 <= `med`)、禁止判垂直越权(`vuln_authz_vertical`)、禁止判认证缺陷(`auth_auditor`)、禁止判绕过成立(`bypass_tester`)。码空间(本档折算):三轴 `SRC1`–`SRC6`/`BND1`–`BND5`/`HOP1`–`HOP5`(规程篇 §2 格子清单活形式)、`GET-*`/`ENV-*` 各五值(技法篇 §1)、`HZ1`–`HZ14`(踩坑篇 §1)、gate 标签 `HAZ-EVID-1..3`/`HAZ-MAN-1..3`(技法篇 §3)。`findings.kind=vuln-authz-horizontal`。出处未用公网(`source.kind`=retro/retro/vault)。`annex/` 存原件(禁止`doc_class`、默认不读),基座经 `./common/`,角色档见同目录 `AGENTS.md`。

## 本库正文(3 篇;`facts/` 暂空)

**读序=规程 → 技法 → 踩坑**;穷举登记只在本文件。

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 对象级授权面清点、归属校验跳与覆盖规程(`methodology`,`must_read: true`)。§1 sink 与申报(g2)、§2 三轴值域、§3 归属校验跳合格线(g1)、§4 覆盖矩阵四件（g3 活形式）、§5 `verification_spec` 四必答(g4)、§6 定档、§7 状态与停止。gate g1/g3/g4 断言源。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 对象级授权技法适用矩阵(可获取度×实现环境)(`technique`,`must_read: true`)。§1 两条判别轴(活形式)、§2 判别表七招四列、§3 gate 可断言形态、§4 档边界(禁止越权)。gate g2 断言源。
3. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 水平越权研判误判自查:十四族信号与对照(`pitfall`,`must_read: true`)。§1 十四族 `HZ1`–`HZ14`、§2 档边界类误判。gate gz 断言源。

## `annex/` 原件(3 册,默认不读)

`applicability_matrix__case_law.md`(14091 B)·`investigation_protocol__case_law.md`(31530 B)·`known_misjudgments__case_law.md`(17075 B)。六段头齐(**置信度四值**);明文凭据只登 `<file:line>`。

## 下一跳

- [common/discipline/reading_protocol.md](common/discipline/reading_protocol.md) —— 读库纪律(rule 类)
- `dynamic_prober`(`verification_spec` 承接)·`review_attack_validator`(`confirmed` 唯一通路)·`vuln_authz_vertical`(跨角色那半一律移交)
- `auth_auditor`(认证门与会话)·`vuln_object_injection`/`vuln_code_exec`(同位置双类照常申报,`conductor` 按 catalog §3.2 仲裁)
