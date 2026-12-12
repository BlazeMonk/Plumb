---
title: "vuln_sandbox_runtime（运行环境沙箱逃逸专家）书架地图"
struct: true
---

## 概述

本库支撑 **运行环境沙箱逃逸专家**(类 E):按「层 `container|vm|jvm|wasm` × 八面 × 逃逸族 ①–⑦ × 前提态」清点**OS/运行时强制的边界**(八面清单见规程篇 §2),产出「声明边界 vs 实际可达」的差集、`sandbox-escape-model` 与 `out-{session_id}/points/<point_id>/` 六件套。**分界=机制由谁实施**:内核/运行时强制 -> 本档;进程内策略代码 -> `vuln_sandbox_app`;起环境与配额 -> `deployment_engineer`/`ops_fleet_engineer`;逃逸**后**的面 -> `vuln_code_exec`/`vuln_file_access`;bypass-trace -> `bypass_tester`。禁止直产 bypass-trace、禁止真起容器或跑逃逸验证、禁止下 `confirmed`(静态 <= `med`)。`findings.kind` **两值**=`vuln-sandbox-runtime`(contracts:123)+`sandbox-escape-model`(contracts:142)。码空间:八面语义名+`面 1`–`面 8`、逃逸族 `①`–`⑦`、踩坑 `①`–`⑨`(跨档;禁止裸引)。`annex/` 存原件(禁止`doc_class`、默认不读),基座经 `./common/`,角色档见同目录 `AGENTS.md`。

## 本库正文(3 篇;`facts/` 暂空)

**读序=规程 → 技法 → 踩坑**;穷举登记只在本文件。

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 运行环境沙箱边界差集清点规程与八面矩阵(`methodology`,`must_read: true`)。分界写死(g3)、八面清点面(格子清单活形式;g5)、一条的合格线(g1+g4)、覆盖矩阵(g5)、停止与移交(g6)。gate g1/g4/g5 断言源。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 运行环境逃逸族判别表(层×族×前提)(`technique`,`must_read: true`)。三轴值域(**g2** 活形式)、判别表七族、gate 断言分型、档边界(g3)、`verification_spec` 四必答(**g6** 活形式)。gate g2/g6 断言源。
3. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 运行环境边界误判自查:九族信号与对照(`pitfall`,`must_read: true`)。九族误判 ①–⑨、禁止越权清单(**单一活形式**,另两篇指回)。gate g3/gz 断言源。

## `annex/` 原件(3 册,默认不读)

`applicability_matrix__source_excerpts.md`(26326 B)·`investigation_protocol__case_law.md`(24515 B)·`known_misjudgments__case_law.md`(26586 B)。六段头齐(**置信度四值**);明文凭据只登 `<file:line>`。

## 下一跳

- [common/discipline/reading_protocol.md](common/discipline/reading_protocol.md) —— 读库纪律(rule 类)
- [common/contract/vuln_per_point_audit.md](common/contract/vuln_per_point_audit.md) —— 逐点六件套唯一正源
- `vuln_sandbox_app`(进程内策略侧,互指已闭合)·`vuln_code_exec`/`vuln_file_access`(逃逸后的面)·`bypass_tester`(bypass-trace)
- `deployment_engineer`/`ops_fleet_engineer`(起环境与配额)·`dynamic_prober`(`verification_spec`)
