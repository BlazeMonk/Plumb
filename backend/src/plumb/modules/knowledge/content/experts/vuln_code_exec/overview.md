---
title: "vuln_code_exec（代码与命令执行专家）书架地图"
struct: true
---

## 概述

本库支撑 **代码与命令执行专家**(类 E,探索者):静态清点本类 sink 与运行时 action/调度描述符、回答「入口/参数/执行原语/触发条件」四问、回溯污点、按入口/参数/sink 变体输出 `out-{session_id}/points/<point_id>/` 六件套、覆盖矩阵、`code_execution_inventory.csv` 与 `verification_spec`,交 `dynamic_prober`;权限只作为触发条件,不筛除候选。禁止证明漏洞成立、禁止发请求或重放、禁止判绕过成立、禁止固化脚本、禁止跨类判定。`annex/` 存原件(禁止`doc_class`、默认不读),基座经 `./common/`。

## 本库正文(5 篇;`facts/` 暂无种子文档)

按 **D26** 收敛:`taint_and_stop_selection.md` → 规程篇 §5/§6/§7;`engine_expression_matrix.md`(引擎面四招与归属三证据)→ 技法篇 §2/§3/§5;`scope_and_overreach_misjudgments.md`(作用域与越权族)→ 踩坑篇 §1 的 ⑥⑦⑧+§2。三册旧 annex 已并入核心三篇并册。禁止当内容增量读。**读序=规程 → 状态化命令源专项 → 技法 → 踩坑**。

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 代码/命令执行 sink 清点、能力四问合格线与停止判据(`methodology`,`must_read: true`)。§2 **18 个语义 sink 单元分母**、§3 覆盖义务、§5 能力四问合格线、§6 污点回溯与源面七类、§7 值域与 status selector。gate g1/g2/g3 断言源。
2. [methodology/semantic_sink_coverage.md](methodology/semantic_sink_coverage.md) —— 语言/框架无关的 semantic unit catalog 与 `Semantic sink coverage` 机器段(`methodology`,`must_read: true`)。gate g2/g3 语义分母与准出口径。
3. [methodology/stateful_shell_sources.md](methodology/stateful_shell_sources.md) —— 日志/审计二阶段解析、Web 服务器 map helper、配置 DSL、恢复脚本和递归 shell 求值(`methodology`,`must_read: true`)。gate g9 断言源。
4. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 代码执行技法矩阵(命令面 A1/A2+引擎面 A3–A6)(`technique`,`must_read: true`)。§1 三轴值域与 `ER1`–`ER4`、§2 九招判别表(每招四列)、§3 归属三证据与拦截器四分、§4 `MN1`–`MN4`、§5 引擎面停止与移交。gate g4/g6 断言源。
5. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 代码执行误判自查:证据面、作用域与越权(①–⑧)(`pitfall`,`must_read: true`)。§1 八族信号、§2 越权七条与 bypass 三态、收尾自查。gate g5/gz 断言源。

**码空间**:本档拥有 `ER1`–`ER4`/`MN1`–`MN4`(禁止新造 ER5/MN5);`G<n>` 引用必须带靶档/评分卡出处限定(上游三个不同码空间)。

## `annex/` 原件(3 册,默认不读)

`investigation_protocol__case_law.md`(§1–§8)·`applicability_matrix__case_law.md`(§1–§10)·`known_misjudgments__case_law.md`(A§1–A§10,含假 0 命中十五形态)。六段头齐(**置信度四值**);明文凭据只登 `<file:line>`。

## 下一跳

- [common/discipline/reading_protocol.md](common/discipline/reading_protocol.md) —— 怎么读知识库(必读)
- [common/contract/vuln_per_point_audit.md](common/contract/vuln_per_point_audit.md) —— 逐点六件套唯一正源
- `dynamic_prober`(`verification_spec` 承接)·`review_attack_validator`(`confirmed` 唯一通路)·`bypass_tester`(绕过三态)
- `chain_analyst`(链组合)·`poc_author`(脚本固化)·`extractor`/`code_restorer`(墙=`packing｜encryption｜obfuscation` 时的还原承接)
