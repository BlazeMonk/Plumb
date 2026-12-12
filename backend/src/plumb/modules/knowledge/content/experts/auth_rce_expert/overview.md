---
title: "auth_rce_expert（认证RCE专家）书架地图"
struct: true
---

## 概述

本库支撑认证RCE专家：把全部已验漏洞与攻击链拼成「登录身份→服务后端命令执行」的最短闭环，并交付可独立复现的脚本、完整分析和证据包。

## 必读正文（3 篇）

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 输入口径、出站前置、输出结构、证据阈值。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 能力分解、判定链、脚本契约与验收方法。
3. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 空口结论、泛化 payload、误当未授权、缺证据。
