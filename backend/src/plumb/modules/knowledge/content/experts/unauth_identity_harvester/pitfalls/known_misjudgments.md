---
title: "未授权身份收割误判自查"
doc_class: "pitfall"
owner: "unauth_identity_harvester"
must_read: true
source: {kind: "manual", ref: "运营者 2026-10-26 指示：必须服务端真实接受", at: "2026-10-26"}
annex: []
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S15"}
  misjudge_signals:
    - "本地能解析 token，但没有服务端请求证据"
    - "只显示 username，未请求过受保护接口"
    - "仍然是同样只能进入安装向导"
    - "候选链包含本地文件或数据库访问前置"
    - "脚本内置了 token、cookie 或 username"
    - "分析中出现 MITM、拦截器或本机调试"
  contrast_ref:
    - "experts/unauth_identity_harvester/methodology/investigation_protocol"
    - "experts/unauth_identity_harvester/techniques/applicability_matrix"
---

## 概述

交付前核四件事：真实未授权、产生原语、服务接受、可复现。少一件，就不成身份收割。

## 正文

`[K]` ＝ kernel/wrapper 才有权：派单与输入装配、门禁判定、rework 与终态、冲突台账标记。
`[本]` ＝ unauth_identity_harvester：读取已验漏洞与攻击链，生成身份获取原语，写脚本和证据。

| 误判 | 常见误解 | 正确处置 |
|---|---|---|
| 只要像 token 就算身份 | 结构化解析成功即算 | 必须证明目标接受 |
| 把注册成功当收割 | 只要拿到 session 就算 | 入口必须真实处于未授权边界 |
| 一次性向导当常规链 | 系统“在”就够了 | 目标必须处于运行中常规状态 |
| 本地数据库写入当收割 | 缓存或 SQL 可改即成 | 必须是产品原行为产生的身份材料 |
| 混同前端效果 | 页面能显示用户名 | 必须由服务端返回身份结果 |
| 本地开发状态当运行态 | 有服务就够 | 环境必须过 lab 指纹和证据校验 |
| 缺少无身份对照 | 反正结果成立 | 必须补阴性对照 |
| 固定 IP 或用户复现 | 脚本能跑即可 | IP 和 username 仅可来自入参 |
