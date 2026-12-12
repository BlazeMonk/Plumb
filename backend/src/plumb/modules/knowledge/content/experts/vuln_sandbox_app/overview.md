---
title: "vuln_sandbox_app（应用层沙箱逃逸专家）书架地图"
struct: true
---

## 概述

本库支撑 **应用层沙箱逃逸专家**(类 E):静态清点**「声明的可达集」vs「实际可达集」的差集**——受限模式与自定义 AST 限制、沙箱 API 与宿主对象泄漏、限额可绕过位、子进程与 FFI、配置的加载点与生效阶段,并按边界族×调用点×逃逸族×差集成员输出 `out-{session_id}/points/<point_id>/` 六件套。**分界**:容器/VM/内核/seccomp/cgroup → `vuln_sandbox_runtime`;「能否执行任意代码」与引擎归属三证据 → `vuln_code_exec`;模板串内嵌注入的字符集 → `vuln_server_injection`;同位置双类双登记、`conductor` 仲裁。禁止产 bypass-trace(`bypass_tester`)、禁止发请求或重放、禁止下 `confirmed`(静态 <= `med`)。**码空间**:未造字母数字码,逃逸族 `1–14`/误判族 `①–⑦` 是档内局部族序(跨档;禁止裸引)。`findings.kind=vuln-sandbox-app`;`source.kind`=`external`(官方文档 9 源,2026-10-18、置信中;3 条未复核只列 URL)。`annex/` 存原件(禁止`doc_class`、默认不读),基座经 `./common/`,角色档见同目录 `AGENTS.md`。

## 本库正文(3 篇;`facts/` 暂空)

**读序=规程 → 技法 → 踩坑**;穷举登记只在本文件。

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 应用层沙箱边界清点与差集矩阵规程(`methodology`,`must_read: true`)。分界写死、差集矩阵(**g5** 工件+格子清单活形式)、清点通式(**g4** 四件)、0 命中两件套、status 选择器。gate g4/g5 断言源。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 沙箱可达集技法矩阵(边界取证四问+逃逸族)(`technique`,`must_read: true`)。逃逸族 1–14(**g2** 活形式)、边界取证四问(**g1**)、判别表(`falsify_by`)、档边界、`verification_spec`(**g6**)。gate g1/g2/g6 断言源。
3. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 沙箱差集研判误判自查:七族信号与正反对照(`pitfall`,`must_read: true`)。七族误判 ①–⑦、禁止越权清单(**单一活形式**,另两篇指回)、收束。gate g3/gz 断言源。

## `annex/` 原件(3 册,默认不读)

`applicability_matrix__source_excerpts.md`(33525 B)·`investigation_protocol__case_law.md`(44127 B)·`known_misjudgments__case_law.md`(26042 B)。六段头齐(**置信度四值**);明文凭据只登 `<file:line>`。

## 下一跳

- [common/discipline/reading_protocol.md](common/discipline/reading_protocol.md) —— 读库纪律(rule 类)
- [common/contract/vuln_per_point_audit.md](common/contract/vuln_per_point_audit.md) —— 逐点六件套唯一正源
- `vuln_sandbox_runtime`(宿主/内核侧)·`vuln_code_exec`(能否执行任意代码)·`vuln_server_injection`(字符集侧)
- `dynamic_prober`·`bypass_tester`·`review_attack_validator`(`confirmed` 唯一通路)
