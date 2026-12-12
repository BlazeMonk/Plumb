---
title: "vuln_authz_vertical（垂直越权专家）书架地图"
struct: true
---

## 概述

本库支撑垂直越权专家对照特权能力、角色模型、断言位与实际判定链，产出跨角色访问候选。接口、断言位和变体拆点；本档不发请求、不下 `confirmed`、不判水平越权或认证缺陷。

## 下一跳

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 特权面清点、断言位、20 格覆盖矩阵与验证规格。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 暴露面 × 断言位 × 可跨形态。
3. [methodology/credential_state_transition_audit.md](methodology/credential_state_transition_audit.md) —— 凭据、OTP、API key 与设备绑定的状态迁移授权。
4. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 交付前误判自查。

`annex/investigation_protocol__case_law.md` 只保存原件，默认不读。

## 邻档

- `auth_auditor`：认证、会话与 token 语义。
- `vuln_authz_horizontal`：同权级对象归属。
- `cred_config_hunter`：硬编码秘密本体。
- [common/contract/vuln_per_point_audit.md](common/contract/vuln_per_point_audit.md)：逐点六件套。
