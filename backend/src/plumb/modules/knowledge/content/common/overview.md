---
title: "基座（common）书架地图"
struct: true
---

## 概述

**核心目标(全项目唯一,全专家共用)**:把目标产品的服务真搭起来,在**网络层面**挖到**未授权 RCE**;不可达则降级为**授权后 RCE**。基座每篇都为此服务:判据要能机器核对,结论要能被复现,够不着目标的不计入。

基座=**全专家共用**的纪律与契约层,`doc_class` 一律 `rule`(全专家必读),不属于任何单档。现 **15 篇**:`discipline/` 7+`contract/` 8。**不设 `annex/`**(本层无需另存的原件,2026-10-19 裁掉空目录);**没有 `safety/`**:授权边界不以安全散文存在,机读强制在 `TaskPack.target`+kernel 门禁+角色档 `forbidden`。

## 下一跳

- [discipline/reading_protocol.md](discipline/reading_protocol.md) —— 怎么读知识库:读序、必读逐条处置、12.5% 上限、KB 缺口公网补源
- [discipline/research_scope_redlines.md](discipline/research_scope_redlines.md) —— 动手前过一遍:范围红线(`红线·××` 短名引用,可增补)与后果三级
- [discipline/premise_legality.md](discipline/premise_legality.md) —— 拼链或写 PoC 前:前提须**出厂默认成立**,禁止自建触发端点
- [discipline/evidence_externalization.md](discipline/evidence_externalization.md) —— 什么才算证据、我方凭据不入库、目标秘密按原值记
- [discipline/citation_format.md](discipline/citation_format.md) —— 六类前缀各指什么、`kb:<doc_id>` 怎样才合法
- [discipline/delivery_discipline.md](discipline/delivery_discipline.md) —— `status` 三态 selector、禁止自封 achieved、缺口怎么写、subagent 并发≤5、报告禁图标
- [discipline/lab_repro_banner.md](discipline/lab_repro_banner.md) —— 下「真打通了」这类结论时:`confirmed` 的唯一门槛
- [contract/product_final_output.md](contract/product_final_output.md) —— 结项两件:**技术分析文档+PoC**(入参只有 ip 与 shell 指令);过程写 `work-{session_id}/`、成品写 `out-{session_id}/`
- [contract/delivery_schema_usage.md](contract/delivery_schema_usage.md) —— 十二键冻结骨架、数组形状、证据与产物边界、v2 暂存 ID 和交付前自检
- [contract/exit_review_delivery.md](contract/exit_review_delivery.md) —— 独立准出核验也必须返回完整 Delivery；review 下 `findings` 与各类新增产物字段为空数组
- [contract/gate_semantics.md](contract/gate_semantics.md) —— 三类门禁的所有者/执行者/能判与不能判,加裁决权优先级
- [contract/technical_boundary_semantics.md](contract/technical_boundary_semantics.md) —— 目标不可变/网络默认拒绝/只在 lab 执行/靶场权限真实性
- [contract/vuln_per_point_audit.md](contract/vuln_per_point_audit.md) —— `vuln_*` 逐点六件套：审计报告、Burp 请求、触发链、响应差与 point.json
- [contract/dynamic_vulnerability_verdict.md](contract/dynamic_vulnerability_verdict.md) —— dynamic_prober 逐实测点目录、exploit.py、verdict.md 与 runlog.json
