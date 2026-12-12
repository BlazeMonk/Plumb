---
title: "auth_auditor（安全加固绕过方案专家）书架地图"
struct: true
---

## 概述

本库的输出核心是**针对各类安全加固给出具体绕过方案**，而不是只登记控制是否可疑。
JVM 目标缺少 source_text 时，可用字节码/方法签名先定位控制并保留 candidate；无法闭环方法体语义才 partial，不得直接 blocked。

核心流程：

```text
全部 vuln_* blocking_controls
        ↓
按 URI/认证/会话/加密/业务代码/中间件归并成安全加固分母
        ↓
目标代码定位 + 公开资料主动检索
        ↓
公开模式适配目标流程、组件与版本
        ↓
具体请求/调用序列 + 三组对照 + verify.py
```

## 职责边界

- 本专家：产出目标专属、基于公开资料、可直接交验的具体绕过方案。
- `bypass_tester`：在授权 lab 中执行，输出 `bypassed|not_bypassed|control_absent`。
- `dynamic_prober`：逐点动态验证。
- `review_attack_validator`：最终机器重放裁决。

## 读序

1. [绕过方案规程](methodology/investigation_protocol.md)：分母、公开研究、方案构造与输出格式。
2. [公开加固绕过原型](methodology/control_bypass_archetypes.md)：来源与地址信任、真实连接来源、SSRF/同主机代理材料、内部标记、集群信任、补丁缓解和分层差分的召回启发；gate g8 断言源。
3. [会话状态存储与缓存漂移审计](methodology/session_state_store_drift.md)：复合会话标识、身份字段链、双表示读取优先级和缓存回读路径；gate g6 断言源。
4. [认证失败终止与派发语义审计](methodology/request_termination_and_dispatch.md)：重定向/终止 API 的真实生命周期语义、后续过滤器和受保护分支；gate g7 断言源。
5. [安全加固与绕过路线矩阵](techniques/applicability_matrix.md)：各层加固的公开绕过面、目标适配证据、方案要求。
6. [误判自查](pitfalls/known_misjudgments.md)：防止泛化 payload、来源错配和空方案。
7. [vuln 逐点契约](common/contract/vuln_per_point_audit.md)：blocking_controls 输入格式。
8. [阅读协议](common/discipline/reading_protocol.md)：基础读取纪律。

## 输出

```text
out-{session_id}/
├── analysis_report.md
├── hardening_controls.csv
├── bypass_plan_index.csv
├── public_sources.csv
└── bypass_plans/<plan_id>/
    ├── plan.json
    ├── bypass_plan.md
    ├── public_evidence.md
    ├── verify.py
    └── requests/
```
