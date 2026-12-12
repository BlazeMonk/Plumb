---
title: "协议认证误判自查"
doc_class: "pitfall"
owner: "vuln_protocol_auth"
must_read: true
source: {kind: "manual", ref: "operator 2026-10-28 protocol ownership review", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
  misjudge_signals:
    - "把端口或协议名当成真实实现分母"
    - "只给远端可控字段，不写服务端状态写入和安全决策消费"
    - "把密码原语缺陷当作协议状态缺陷单点登记"
    - "只登记单一传输入口，忽略同入口多协议或 fallback"
    - "把 verifier 调用存在当成验证结果必被消费"
    - "把可选字段缺失后的宽松默认当成服务端策略"
    - "把不可 HTTP 化的候选改写成伪 HTTP 请求"
    - "把运行验证结论写进静态报告"
  contrast_ref:
    - "experts/vuln_protocol_auth/methodology/investigation_protocol"
    - "experts/vuln_protocol_auth/techniques/applicability_matrix"
---

## 正文

| 误判 | 交付前如何纠正 |
|---|---|
| 端口即协议 | 补 bind、进程、协议 selector、复用或 fallback 证据 |
| 协商即信任 | 写清远端字段的允许值、写入状态、安全消费位置和阶段 |
| 单点独断 | 标密码原语、协议状态、授权消费的剩余项，可同位置双报 |
| 单传输 | 对每个入口分行；同一语义的实现要指向相同状态机或写差异 |
| 假门 | 写验证调用、短路分支、返回值消费和失败路径 |
| 无策略 | 写配置位置、读取点、装配路径和默认分支；不可证才给 `unknown` |
| 伪请求 | 非 HTTP 用协议方向、阶段、参数、调用约定或 `not_request_triggerable` |
| 假结论 | 只报 `candidate/open/refuted_statically`，运行端签名交 `dynamic_prober` |
