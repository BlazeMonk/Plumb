---
title: "lab/repro 标签纪律（confirmed 的唯一门槛）"
owner: "common"
doc_class: "rule"
must_read: false
source: {kind: "manual", ref: "运营者裁定与本机实测（坐标与理由在项目台账，运行态不需要）", at: "2026-10-17"}
evidence_required: ["env:", "ev:"]
validity: {as_of: "2026-10-17", review_by: "2027-04-17"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "prefix:"}
  not_applies: []
  enforcement:
    - "kernel_gate:报告缺 lab/repro banner 或 coverage_limits 即 fail"
    - "forbidden:self_declare_achieved"
    - "agents_clause:结论分级只能取 candidate / confirmed / unresolved"
---

## 概述

适用:任何**声称某个行为在目标上真的发生了**的产物(findings、PoC、原语、利用链、绕过演示、报告章节)。不适用:纯静态候选(那本来就只能叫 candidate)。一句话判据:**没有 `env:` + 三对照 runlog,就禁止写 `confirmed`**——写成 `candidate` 或 `unresolved`,并把缺什么写进 `open_items`。

## 下一跳

- [evidence_externalization.md](evidence_externalization.md) —— 想知道 runlog 该以什么形态落库(`ev:` 而非贴在交付正文)时
- [delivery_discipline.md](delivery_discipline.md) —— 想知道 partial/blocked 该怎么写才不被判自封时

## 正文

**1. 每条产物必须带的标签四件**:① `lab_instance_ref`(哪一台/哪个实例,`env:` 引用);② **环境指纹**(版本、构建号、部署形态、关键配置项——指纹对不上就等于换了目标);③ **三对照 runlog**(默认配置 / 施加条件 / 复原,三份原始输出);④ 结论分级词。缺任一件 -> 只能是 `candidate`。

**2. 结论只有三档**:
- `candidate` = 静态推断或少量观察,尚未在 lab 里跑通;
- `confirmed` = **`machine_observed` 且 repro 通过**(`review_attack_validator` 的重放拿到三对照 runlog)——这是唯一通往 confirmed 的路,禁止由发现者自己宣布,禁止由多数票或高置信度替代;
- `unresolved` = 判不出真伪(证据不足、环境不可得、判别实验无法构造)。

**3. 报告层的硬性栏位**:报告必含 lab/repro banner(实例 + 环境指纹)、**coverage_limits**(未覆盖面与原因)、未决清单、停止原因分类;`candidate` 与 `confirmed` **分栏**,禁止混排。缺 banner 或缺 coverage 栏 -> 门禁直接 fail(不是警告)。

**4. 常见违例(都会被拒)**:把"payload 打过去返回 500"当成利用成功(无差异对照);把 lab 里的成功写成"该产品存在漏洞"而环境指纹缺失;用 `poc_author` 的脚本跑通一次就标 confirmed 而不做复原对照;把 `partial` 交付里的推测句写成断定句。

**5. 与靶场权限真实性的关系**:lab 内被测系统按其**原生完整权限**运行(见 `../contract/technical_boundary_semantics.md` 与靶场纪律条),所以"在 lab 里跑通"是有意义的证据;反过来,**人为降权或阉割配置后跑出来的结果不得当 confirmed**,因为那既不是产品的真实形态,也无法说明真实影响。
