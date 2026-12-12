---
title: "引用格式纪律（六类前缀与 kb 引用）"
owner: "common"
doc_class: "rule"
must_read: true
source: {kind: "manual", ref: "运营者裁定与本机实测（坐标与理由在项目台账，运行态不需要）", at: "2026-10-17"}
evidence_required: ["ev:", "dl:", "wo:", "ar:", "env:", "ctl:"]
validity: {as_of: "2026-10-17", review_by: "2027-04-17"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "prefix:"}
  not_applies: []
  enforcement:
    - "kernel_gate:kb_cites 存在性（kb:<doc_id> 必须在任务 MANIFEST 的可见集内）"
    - "kernel_gate:constraints_match 相符性核对"
    - "agents_clause:引用写全称前缀，禁止自由文本转述当引用"
---

## 概述

适用:任何交付里指回"某个既有物"的地方(证据、他人交付、工作单、工件、环境、控制项、知识文档)。不适用:本档自己新产出的东西(那要新建 `ev:`/`ar:`,不是引用)。判据:**引用 = 能被机器解析并核对存在的标识符**;写成"如前所述""见上文""据分析"一律不算引用。

## 下一跳

- [evidence_externalization.md](evidence_externalization.md) —— 想知道什么才有资格被引(原始观察 vs 加工产物)时
- [reading_protocol.md](reading_protocol.md) —— 想知道引知识文档前为什么要先核 constraints 时

## 正文

> **Delivery JSON 协议硬约束（最高优先级）**：在结构化 Delivery JSON 的 `evidence_ref`、`evidence_refs`、`artifact_refs` 字段中，**必须直接填写宿主或输入清单提供的真实原始 ID**（例如 `host-observation-123`、`lab-4485-receipt`、`staged-artifact-...`），**严禁自行添加 `ev:`、`dl:`、`wo:`、`ar:`、`env:`、`ctl:` 等冒号前缀**（加前缀会导致 `missing_evidence_reference` 校验失败）。下表六类概念仅用于 Markdown 报告正文分类说明与知识文档规范。

**1. 六类引用概念(正源 `contracts §1`)**

| 前缀 | 指什么 | 典型用法 |
|---|---|---|
| `ev:` | 证据(原始观察) | 每条 claim 的支撑;`refuted` 的反证 |
| `dl:` | 交付(他人已过门禁的 Delivery) | 引上游结论而非复述其正文 |
| `wo:` | 工作单 | 说明某产物是哪一单的产出、rework 溯源 |
| `ar:` | 工件(结构化产物) | 模型、清单、矩阵、台账、报告 |
| `env:` | 环境引用 | lab 实例、恢复点、部署形态 |
| `ctl:` | 控制项 | 加固/安全机制条目(绕过测试的分母) |

禁止自造第七类前缀、禁止把两类混写(如用 `ar:` 指原始 log)。

**2. 引知识文档写 `kb:<doc_id>`**,`doc_id` = 相对 `kb/` 根的路径去扩展名(例:`experts/vuln_sqli/techniques/second_order_concat`、`common/discipline/evidence_externalization`)。kernel 会核它是否在**本单 MANIFEST 的可见集**内:写了不存在或本单不可见的 doc_id = gate fail。结构件(`overview.md`)、角色档(`AGENTS.md`)、`benchmark/**`;禁止入 doc_id 空间,禁止引用。

**3. 引知识结论必须同时给 `constraints_match`**:`matched`(本文档的 `applies_to` 与本任务信号相符)或 `deviated` + `reason`(不符但仍要用,说明为什么)。kernel 会对结构化 `applies_to` 与任务信号做机械核对,**不匹配又未声明偏离 = gate fail**。

**4. 引用禁止替代为转述**:`dl:` 引的是他人交付的**存在与结论**,禁止把对方正文抄进自己的交付(会破坏 B 类的输入隔离,也让谱系不可审计)。对抗档(B 类)尤其:禁止读发现者正文后再"凭记忆"写结论。

**5. 引用的可复现要求**:给出 id 之外,涉及文件级证据时补 `file:line`(或配置键),让他人用同一条 grep/read 能复现;引外部素材(历史资料、公网方案)必须带**路径或 URL + 检索日期 + 来源等级**(官方/社区),禁止只写"据某博客"。

**6. 逐字与折算的区分**:「」内必须是**逐字原文**;改写或换算过的数字要写「（折算，出处:行）」。把折算数冠上原文出处的名字(例如自称"七项"而上游实为八行)属编造,评审按 blocker 处理。
