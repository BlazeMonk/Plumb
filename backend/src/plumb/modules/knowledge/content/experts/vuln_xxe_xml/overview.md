---
title: "vuln_xxe_xml（XML 处理专家）书架地图"
struct: true
---

## 概述

本库支撑 **XML 处理专家**(类 E,探索者)的工作:在源码工作目录内做本类 parser sink 的静态清点、配置面硬化研判与污点分析,按解析调用点×配置层×取源路径拆出 `out-{session_id}/points/<point_id>/` 六件套，交 `dynamic_prober`;禁止证明漏洞成立、禁止写利用脚本、禁止跨类判定。四类知识文档按 `doc_class` 分(`annex/` **禁止`doc_class`**,只存原件):`methodology/` 调查规程、`techniques/` 技法族、`pitfalls/` 误判负样本、`facts/` 客观情报、`annex/` 原件(默认不读)。基座纪律经 `./common/` 可达。角色档(你是谁、可用工具、准出门禁)见同目录 `AGENTS.md`。

## 本库正文(3 篇;`facts/` 暂空)

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— XML 解析面清点与覆盖矩阵规程(`methodology`,`must_read: true`)。**读序第一篇**:去哪找 sink、找到什么算一条、记哪些字段,本类 sink 覆盖矩阵的格子清单与 0 命中(含作用域写死 + 阳性对照),可判定的停止条件与交档归属。gate g2/g3 断言源于此篇。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— XML 解析面技法矩阵(配置面+视图差分面)(`technique`,`must_read: true`)。**读序第二篇**:按「sink 形态 × 配置层 × 输入可控度」定格选招,每招四列(适用信号/前置/`falsify_by`/`failure_modes`),`verification_spec` 四必答在此篇为单一活形式。gate g1/g4 断言源于此篇。
3. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— XML 解析面研判误判自查:六族信号与正反对照(`pitfall`,`must_read: true`)。**读序第三篇**:每条误判给「怎么知道自己正踩在里面」的可观察信号 + 正反对照;禁止越权清单在此篇为单一活形式。gate gz 断言源于此篇。

三篇互指只在**判据依赖**处连边;穷举登记只在本文件(各篇「下一跳」禁止复列本库全部篇目)。

## `annex/` 原件(3 册,默认不读;仅在 owning 篇指路时按需翻)

| 册 | owner(正文篇) |
|---|---|
| `investigation_protocol__case_law.md` | 规程篇 |
| `applicability_matrix__source_excerpts.md` | 技法篇 |
| `known_misjudgments__case_law.md` | 踩坑篇 |

每册六段头齐(归属/读取纪律/内容性质/**置信度四值**/凭据纪律/路径基准);明文凭据;禁止抄录,只登 `<file:line>`。

## 下一跳

- [common/discipline/reading_protocol.md](common/discipline/reading_protocol.md) —— 开工第一件事:怎么读知识库(rule 类,必读)
- [common/contract/vuln_per_point_audit.md](common/contract/vuln_per_point_audit.md) —— 逐点六件套唯一正源
- `dynamic_prober` —— `verification_spec` 的承接档(行为证明与重放归它,本档只登记设计)
- `extractor`/`code_restorer` —— 源码不可读(加壳/加密/混淆墙)时的还原承接档(本档只登记 `NEED_RESTORATION` + 墙类型)
