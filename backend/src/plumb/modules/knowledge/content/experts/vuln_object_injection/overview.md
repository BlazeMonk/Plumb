---
title: "vuln_object_injection（对象注入与动态派发专家）书架地图"
struct: true
---

## 概述

本库支撑 **对象注入与动态派发专家**(类 E,探索者)的工作:在源码工作目录内做对象绑定与动态派发 sink 的五通道清点、覆盖矩阵与 0 命中归因、注入点/属性/副作用**三证**研判与登记项路由,按通道×属性×副作用拆出 `out-{session_id}/points/<point_id>/` 六件套，交 `dynamic_prober`;禁止证明漏洞成立、禁止写利用脚本、禁止跨类判定。`doc_class` 四类:规程/技法/误判/情报;`annex/` 存原件(**禁止`doc_class`**、默认不读);基座纪律经 `./common/` 可达;角色档见同目录 `AGENTS.md`。

## 本库正文(4 篇;`facts/` 暂无种子文档)

本库为“核心三篇＋动态派发专项”四篇正文:D23 期拆出的 `methodology/three_proofs_and_side_effects.md`(三证与合格线/四形态/母本 V1–V4·C10–C13·E8 登记项/`verification_spec` 与前置)已并入规程篇 §4/§5/§6 后**删除**,其 annex 判例册并入规程篇册;禁止把拆分史当内容增量读。**读序=规程 → 动态派发专项 → 技法 → 踩坑**;三篇互指只在判据依赖处连边,穷举登记只在本文件(各篇「下一跳」;禁止复列本库全部篇目)。

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 对象绑定 sink 清点、覆盖与三证交验(`methodology`,`must_read: true`)。五通道清点(g2)、覆盖矩阵(g3)、三证合格线与登记项(g1)、交验与前置(g4)、`status`;gate g2/g3/g4 断言源。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 对象注入技法适用矩阵(通道×控度×净化态)(`technique`,`must_read: true`)。判别轴值域活形式+判别表(每招四列)+gate 可断言形态与等价关系;gate g1 的 `已否证` 侧断言源(每条须引 §2 招名+该招 `falsify_by`+行号)。
3. [methodology/dynamic_dispatch_and_reflection.md](methodology/dynamic_dispatch_and_reflection.md) —— 外部 token 到类型、类、方法、构造器、模块、控制器、事件或处理器的运行时派发(`methodology`,`must_read: true`)。gate g6 断言源。
4. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 对象注入静态研判误判自查:十一族信号与对照(`pitfall`,`must_read: true`)。十一族误判+档边界与范围类误判(越权=交付无效);gate gz 断言源。

## `annex/` 原件(3 册,默认不读)

`investigation_protocol__case_law.md`(规程篇)·`applicability_matrix__channel_forms.md`(技法篇)·`known_misjudgments__case_law.md`(踩坑篇)。每册六段头齐(归属/读取纪律/内容性质/**置信度四值**/凭据纪律/路径基准);明文凭据;禁止抄录,只登 `<file:line>`。

## 下一跳

- [common/discipline/reading_protocol.md](common/discipline/reading_protocol.md) —— 开工第一件事:怎么读知识库(rule 类,必读)
- [common/contract/vuln_per_point_audit.md](common/contract/vuln_per_point_audit.md) —— 逐点六件套唯一正源
- `dynamic_prober` —— `verification_spec` 的承接档(行为证明与重放归它,本档只登记设计)
- `extractor`/`code_restorer` —— 制品不可读(墙=`packing｜encryption｜obfuscation`)时的还原承接档(本档只登记 `NEED_RESTORATION` + 墙类型)
