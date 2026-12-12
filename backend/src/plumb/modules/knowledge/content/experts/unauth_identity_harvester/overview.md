---
title: "unauth_identity_harvester（未授权身份收割专家）书架地图"
struct: true
---

## 概述

本库支撑未授权身份收割专家：把全部已验漏洞与攻击链拼成「服务端未授权边界→一个真正能被服务接受的身份」的最短闭环，并交付可复现脚本、完整分析和证据包。

## 必读正文（3 篇）

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 输入口径、身份判定、输出结构、证据阈值。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 能力分解、判定链、脚本契约与验收方法。
3. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 空口结论、前端伪身份、离线 token-only、缺证据。
