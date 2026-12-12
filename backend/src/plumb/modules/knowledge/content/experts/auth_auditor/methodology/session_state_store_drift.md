---
title: "会话状态存储与缓存漂移审计"
doc_class: "methodology"
owner: "auth_auditor"
must_read: true
source: {kind: "external", ref: "public technical reports reviewed 2026-10-28; generalized root-cause patterns only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:auth_auditor"}
    - {kind: "artifact_signal", match: "eq:session_file_cache_or_composite_token_state"}
  not_applies:
    - {kind: "artifact_signal", match: "eq:stateless_token_without_server_side_store"}
  prerequisites:
    - "认证请求、会话创建/保存/读取、缓存/恢复路径和状态消费点可定位"
    - "会话标识及相关字段在目标内可形成 baseline、negative_control 和 candidate"
  stop_conditions:
    - "同一会话对象始终经单一校验层读写且解析器拒绝元字符 -> 记排除证据"
    - "无服务器端存储、缓存或外部状态消费 -> 本方法不适用"
    - "无法证明身份状态被目标服务消费 -> candidate/inconclusive"
  neighbor_boundary: "vuln_server_injection=持久格式注入 | api_extractor=入口 | cred_config_hunter=凭据材料 | bypass_tester=执行验证 | dynamic_prober=行为实测 | 本档=目标专属身份状态链"
evidence_required:
  - "session_identifier_grammar"
  - "auth_input_to_state_field_ref"
  - "save_parse_and_load_ref"
  - "canonical_and_cache_view_ref"
  - "identity_decisions_and_priority"
  - "refresh_or_reparse_path_ref"
  - "control_triplet_design"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "存在登录、重登、MFA、恢复、缓存或多进程共享会话的目标"}
---

## 正文

### 1. 会话标识语法

复合 cookie 或会话 token 必须拆开审计：

- 主体 ID、签名/校验段、加密/编码段、计数器、租户、JSON/字节数组和分隔符；
- 服务端对各段的复用、忽略、剥离、路径化和查找逻辑；
- 分隔段缺失、为空、重复、不合法或被替换时，分别影响文件名查找、加解密、签名判断还是仅日志；
- session ID 与 client ID、会话文件、缓存键和远程 cache 的绑定。

输入改变 token 结构时，要保留原 target 和同一会话生命周期，避免把新会话误判为重用。

### 2. 身份字段链

对登录、Basic/Digest/SSO、重登、改密、MFA、保存设备、循环 refresh 和登出建立字段表：

```text
外部认证值
│ 认证器解码、清洗、归一化
├ 写入 session 字段/持久文件/缓存/数据库
│ load、refresh、cache priority、fallback、重验证
└ user、role、needs_auth、2FA、成功时间、tenant、授权扩展被消费
```

每跳登记元字符处理、编码开关、默认值、缺失值、字段.encode/.decode、重复键 winner 和异常处理。

### 3. 双表示与读取顺序

若同一会话存在原始文件、序列化缓存、数据库或集群副本，必须记录：

1. 保存与更新分别写哪个表示；
2. 读取优先级、缓存失效、mtime 比较、回退和版本协商；
3. 每种格式的边界符、记录符和转义规则；
4. 让另一个表示被解析或重写的路径。
5. 单字段注入是否能升级成另一表示中的顶层身份字段；
6. 多进程/节点之间是否存在旧表示同步、copy、rewrite 或 expiration。
日志或系统配置中被捕获的字段不自动等于认证状态提升；需要有消费行。

### 4. 三组对照

每条方案固定 baseline、negative_control 和 candidate：

1. baseline：正常登录成功；
2. negative_control：无效身份/错误口令，保留同形字段与长度；
3. candidate：只改变与身份状态提升相关的会话字段或 token 分段。

结果以 `needs_auth=False`、用户/角色查询成功、会话升级标志、后端接口服务端响应或目标日志行作为预期证据，不以 302/200 为准。若需要触发目标自身的 cache refresh 或会话修改路径，方案必须写具体动作和前置；禁止直接改文件或缓存。

### 5. 收口

按既有 `bypass_plans/<plan_id>/` 输出。no match 时登记全部读/写/refresh/invalidations 与语法组件，说明哪类没有找；不能只写“无 session 漏洞”。

