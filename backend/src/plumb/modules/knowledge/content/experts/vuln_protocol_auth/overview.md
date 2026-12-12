---
title: "vuln_protocol_auth 书架地图"
struct: true
---

## 概述

本库支撑协议认证与握手专家：从非 HTTP 与自定义协议的入口、状态机、能力协商、服务端策略、身份映射和验证结果消费中，定位客户端可控状态导致认证降级或验证跳过的静态候选。

## 本库正文

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 输入、协议认证分母、点拆分、覆盖声明和移交。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 能力协商、策略差异、传输 fallback、身份映射和验证短路的判定表。
3. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 端口即协议、远端字段即证据、单传输漏测、验证结果未消费等反例。

## 输出

```text
out-{session_id}/points/<point_id>/{audit_report.md,request.burp,trigger.md,chain.md,expected_response.md,point.json}
```

## 下一跳

- `dynamic_prober` —— 逐点实测认证差异。
- `auth_auditor` / `bypass_tester` —— 安全控制定性、绕过方案与运行验证。
- `chain_analyst` —— 把可接受身份与后续后端漏洞族组合。
