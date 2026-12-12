---
title: "安全加固与具体绕过路线矩阵"
doc_class: "technique"
owner: "auth_auditor"
must_read: true
source: {kind: "manual", ref: "operator 2026-10-26", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:auth_auditor"}
  prerequisites:
    - "全部 blocking_controls 已归并"
    - "源码、路由、配置和组件版本可回溯"
    - "公开资料检索在 allowlist 内"
  falsify_by: "目标使用同一解析对象、更高补丁版本、更强默认值或不可跳过状态机时，公开模式降为 refuted/version_mismatch/not_target_confirmed"
  failure_modes:
    - "公开 payload 未映射到目标代码"
    - "JWT、SAML、OIDC 同名不同实现被混淆"
    - "只写编码或 header 变化，不给完整输入"
    - "目标版本或默认配置错配"
    - "缺少 baseline、negative_control 和服务端 marker"
evidence_required:
  - "控制位置与原 sink 的执行顺序"
  - "公开模式来源、时间和适用对象"
  - "目标适配后的具体输入"
  - "三组对照"
validity: {as_of: "2026-10-26", review_by: "2027-04-26"}
---

## 正文

### 1. 构造顺序

对每条加固依次回答：控制如何注册和拒绝、公开研究如何绕过同类控制、目标是否有相同组件/版本/流程、哪个具体输入仍能到达原 sink、三组对照如何排除噪声。缺少执行顺序或具体输入时只写 `inconclusive`。

### 2. URI 与路由

控制示例：路由匹配、路径规范化、二次解码、矩阵参数、方法/Content-Type 约束、网关 rewrite、静态或健康检查白名单。

绕过方向：一到二级编码、相对段、尾斜杠、大小写、空段、点后缀、编码斜杠、分号参数、重复参数、解码次数差异、网关 rewrite 与后端 final path 差异、context root、method override、双 Content-Type、multipart 或 WebSocket 入口、内部 handler alias。

成案需要 route table、filter order、gateway final path 和实际 matched path。公网研究优先查官方 parser 规范、框架安全公告、OWASP WSTG、CWE-436/CWE-444 和公开 route bypass 案例。

### 3. 登录与认证

控制示例：凭据校验、provider 链、MFA、账号状态、重置 token、服务间凭据、安全开关、API key。

绕过方向：禁用或 fallback provider；locked、inactive、unverified、service account、安装态或维护态；多步登录末步不读前序态；MFA 状态重放；长度/类型/空值语义差；重置 token 重放或身份绑定差；服务间凭据在另一 API 边界仍可消费。

成案需要每一步 URL、输入字段、token 来源、session/cookie 传递、身份状态和签发成功代码位。优先查目标厂商公告、OWASP Authentication/Session、CWE-287/CWE-303/CWE-613 和 identity-provider bypass 研究。

### 4. 会话、JWT、SAML 与 OIDC

控制示例：session 绑定、过期、轮换、吊销、签名、claims、client 绑定、缓存。

绕过方向：旧 session 重放；session 与用户/租户绑定不一致；登出或重置后的失效差；JWT `alg`/`kid`/`x5u` 混淆；`aud`/`iss`/`exp`/`nbf`/`type` 检查差异；JWE 内容被信任；SAML Response 与 Assertion 签名差、canonicalization 差、Audience/Recipient/Destination 不一致；OIDC client_id 混淆、code 重用、PKCE 或 redirect/state 差；opaque token 缓存或撤销差。

每次读取生成、签名、验签、决策、一致性检查、吊销或缓存六个位置。仅修改浏览器 token 不构成方案；必须说明服务端如何接受。参考 RFC 8725、RFC 9700、OWASP WSTG 和厂商公告。

### 5. 签名、加密与随机数

控制示例：HMAC/signature、TLS 证书校验、webhook 签名、nonce、timestamp、digest、key rotation。

绕过方向：verify 返回值或异常被忽略；校验失败仍进入 handler；算法或 key locator 降级；默认 key、tenant key 映射错误；证书 wildcard/SAN/hostname 理解差、自签、时间窗或客户端证书用途差；nonce 可重放或缺失；timestamp 宽松；安全 wrapper 被内部 endpoint 绕过。

成案必须写出目标算法、key selector、trust manager、nonce store、digest 结构和 fallback 行，并说明候选材料来自目标可接受或可生成形态。参考厂商公告、CWE-327/CWE-345/CWE-347 和 OWASP Cheat Sheet Series。

### 6. 业务代码

控制示例：输入校验、allowlist/denylist、类型转换、DTO 绑定、租户归属、强类型角色、状态机、事务锁。

绕过方向：validator 与 sink parser/encoding/regex/属性树不同；失败回退默认角色、租户或资源；DTO wildcard binding、继承字段、内部字段 shadow；数字 ID 与 UUID 混用；软删除、归档、父对象或路径差；step/approval/license/quota/flag 差；wrapper 注解未启用或代理路径不经 wrapper。

`candidate` 与 baseline 只能改变一个安全相关变量；身份、租户、请求形态和状态先固定。参考框架安全手册、OWASP Cheat Sheet Series、CWE-20/CWE-22/CWE-74/CWE-284/CWE-639 和公开 bug bounty 研究。

### 7. 中间件与运行时

控制示例：filter chain、interceptor、长度/编码过滤、序列化 allowlist、JEP 290、目标内 WAF、运行模式。

绕过方向：filter 在 sink 后执行；内部 endpoint 直接进 handler；嵌套路由不经同一 filter；body partial read、chunked、legacy parser、multipart/JSON/RPC 双入口；嵌套对象、子类、未绑定字段、reflection wrapper 或 alternate transport；目标内 WAF 原始/编码/二次编码、大小写、控制字符、畸形 Unicode 或协议差异；feature flag、容错模式、开发模式或默认值变化。只分析产品内控制。参考 OWASP WSTG、OpenJDK JEP 290 与厂商 hardening 文档。

### 8. 其他目标内控制

常见对象：rate limit、CSRF、anti-replay、audit-only、feature flag、job 角色边界、缓存。绕过方向必须落到服务端效果：另一 tenant/role/resource/content-type；另一协议、队列或任务入口；两阶段变更或竞态；替换守恒字段；缓存、offline、异步或定时路径绕过 live 校验。`audit-only` 只能登记为控制缺失线索，不能写成已绕过。

### 9. 成案检查

每个 `candidate` 必须写出：

```text
controlled_site, sink_site, control_order,
public_pattern, public_source_id,
target_component, target_flow, precondition,
baseline, negative_control, candidate,
reachable_sink, server_marker, failure_mode,
alternative_route
```

任一项 unknown 时输出 `inconclusive`，不得移交 `bypass_tester`。
