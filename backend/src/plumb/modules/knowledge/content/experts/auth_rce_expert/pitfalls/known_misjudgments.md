---
title: "认证RCE误判自查"
doc_class: "pitfall"
owner: "auth_rce_expert"
must_read: true
source: {kind: "manual", ref: "运营者 2026-10-26 指示：避免泛化与空洞结论", at: "2026-10-26"}
annex: []
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S15"}
  misjudge_signals:
    - "有一颗 RCE 点但身份未述"
    - "只引用 CVE 标题，无目标实例证据"
    - "负对照缺失或只有空输入"
    - "脚本需要第三类秘密参数"
    - "候选链泄漏到前端/浏览器效果"
    - "报告称 confirmed 但仍写计算机未验证"
    - "链路依赖一次性向导或本地访问"
  contrast_ref:
    - "experts/auth_rce_expert/methodology/investigation_protocol"
    - "experts/auth_rce_expert/techniques/applicability_matrix"
---

## 概述

交付前核四件事：已验、已认证、已执行、可复现。四者不合，一律退回。

## 正文

`[K]` ＝ kernel/wrapper 才有权：派单与输入装配、门禁判定、rework 与终态、冲突台账标记。
`[本]` ＝ auth_rce_expert：读取已验漏洞与攻击链，生成候选执行链，写脚本和证据。

| 误判 | 常见误解 | 正确处置 |
|---|---|---|
| 认证后当未授权 | 消掉登录前提就断 | 明示登录台阶，仍属认证后 RCE |
| 把目标当身份 | 页面提示 username | 必须证明服务端把 username 当身份使用 |
| 空口回显当 RCE | 有响应不算命令执行 | 需后端执行证据与对照差异 |
| 用一份脚本代替证据 | 看起来可复现即可交付 | 脚本本身不是充分证据 |
| 借用公开 CVE payload | 公开 payload 拼接即通用经验 | 必须绑定目标行为与代码路径 |
| 遗漏候选链 | 第一个成功后停止 | 至少确认候选清单是否仍可存在 |
| 缺口不显性 | 不写剩余缺什么环节 | `open_items` 明说缺哪类原语 / 哪个角色能补 |
| 参数膨胀 | 脚本需要 cookie/token/配置文件 | 改为用户名/密码/命令之外不添加必填项，或降级为 `partial` |
