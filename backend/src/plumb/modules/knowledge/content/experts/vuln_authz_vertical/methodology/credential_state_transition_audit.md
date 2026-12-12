---
title: "凭据状态迁移授权审计"
doc_class: "methodology"
owner: "vuln_authz_vertical"
must_read: true
source: {kind: "manual", ref: "2026-10-29 authorization boundary review; generalized state-transition rules only", at: "2026-10-29"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  not_applies:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "expert_class", match: "eq:B"}
  prerequisites:
    - "账号、登录、恢复、API key、OTP/PIN 或设备绑定相关代码可读"
    - "角色模型、身份来源与请求入口已可定位"
  stop_conditions:
    - "身份源或状态迁移实现不可读 -> blocked 并登记 extractor/code_restorer 缺口"
    - "迁移是否生效需要真实认证状态或第二请求观测 -> partial，交 dynamic_prober"
    - "仅密码强度、哈希算法或会话生命周期问题 -> 按邻档移交，不记本类候选"
  neighbor_boundary: "auth_auditor=认证与会话语义 | vuln_authz_horizontal=同权限对象归属 | cred_config_hunter=硬编码秘密本体 | crypto_misuse=签名与密码学实现 | dynamic_prober=状态变化观测 | 本档=谁有权触发凭据状态迁移"
evidence_required:
  - "transition_ref"
  - "actor_and_target_identity_pairing"
  - "required_role_or_authentication_assertion"
  - "old_credential_or_control_proof"
  - "identity_source_and_user_binding_ref"
  - "post_transition_effect_ref"
  - "verification_spec"
validity: {as_of: "2026-10-29", review_by: "2027-04-29", target_range: "任意本地账号、OIDC/SAML 衔接、密钥、PIN、OTP 或设备绑定状态迁移面"}
---

## 正文

### 1. 状态迁移分母

凭据状态迁移是账号权限的动态边界，必须列入 `EX4` 清点，不能只查普通 CRUD 角色门。分母包括：

- 密码、PIN、OTP/MFA secret、恢复问题的创建与重置；
- 新设备绑定、旧设备解绑、会话撤销、信任标记更新；
- API key、service account token、证书指纹轮换；
- 首次登录、自助注册、邀请接受、从外部目录导入账号；
- 用户名、邮箱、手机号或 UPN 变更后的身份重新绑定；
- 管理员重置、强制下线、解锁、启用、提权或降权；
- 外部身份源与本地影子账号之间的绑定。

### 2. 三个身份坐标

每次迁移必须登记三个坐标：

```text
actor：谁触发这次请求
target：谁的凭据或身份绑定被改变
authority：谁给 target 授权或负责校验迁移
```

期望位是 `actor == target` 或 `actor` 拥有管理该 `target` 的角色；实际位可能被请求参数、token claim、header、路径、模板、工单、设备 ID 或 admin-only 恢复通道改写。逐跳记录断言行。

### 3. 授权证据链

每个候选至少闭合五件事：

1. **请求身份**：未认证、普通用户、管理员、初始化态或内部服务身份。
2. **目标身份绑定**：target 用户来自 actor claim、认证后 lookup、body/header 参数、URL、recovery token、tenant 字段还是管理员输入；两侧不同来源必须分行。
3. **旧凭据/控制权证明**：是否要求旧密码、当前 PIN、管理员权限、邮箱/短信验证、恢复 token、设备私钥或服务端引信；核对取值时关闭。
4. **操作范围**：仅本账户、仅本地账号、仅管理员、外部身份可否被修改；`local auth`、LDAP、AD、OIDC、SAML、RADIUS、BI 目录必须区分。
5. **迁移后效果**：能否产生登录、会话、长期 token、管理状态、MFA 豁免、锁定解除或集群权限。

### 4. 隐蔽授权开关

以下形态不属于普通登录参数，必须单独清点：

- 硬编码内部操作字、产品维护 token、默认请求中的特殊控制参数；
- 由特定路径、客户端版本、阶段字段或恢复 mode 触发的旁路；
- token claim 中允许指定 subject、账号名或新凭据的字段；
- “忘记密码”中没有绑定关系的 `next`/`redirect`/`username` 组合；
- API key 轮换或设备注册中没有绑定旧控制权的字段；
- 管理员 helper、collector、agent 或安装向导复用同一迁移逻辑。

这些开关只登记断言与调用链；其硬编码值本体归 `cred_config_hunter`，认证 token 语义归 `auth_auditor`。

### 5. 证伪

- target 只能从已认证 subject 派生，并给绑定行；
- target 可指定但断言要求 actor 对该目标有所有权或管理角色；
- 迁移只生成一次性、短有效期、强绑定的 challenge，未改变长期凭据；
- 目标是外部身份源且本地逻辑没有写权限；
- required assertion失效或 fail-closed，不会在缺件时继续迁移。

### 6. 交付

每个入口 × actor 形态 × target 来源 × 状态迁移类型拆点。`request_01` 使用 actor 定义中的目标账号或普通用户，`request_02` 给同形高权对照；非 HTTP 面保留状态序列。`verification_spec` 必须写迁移前后登录或授权状态、恢复步骤和观测点。
