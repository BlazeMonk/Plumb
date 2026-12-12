---
title: "CSRF 等请求伪造控制的链路消解方法"
doc_class: "methodology"
owner: "chain_analyst"
must_read: true
source: {kind: "manual", ref: "运营者 2026-11-15 指示：CSRF/请求伪造控制不能作为链路终点，必须转入通用的拦截消解与授权验证方法", at: "2026-11-15"}
annex: []
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S15"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
  neighbor_boundary: "api_extractor=入口与调用契约 | auth_auditor=身份、session/token 与角色 | bypass_tester=已验控制绕过 | chain_analyst=在授权 lab 内直接完成控制消解与链路验证闭环（不再回调 dynamic_prober） | kernel=派发终态"
  prerequisites:
    - "存在真实入口、认证语义和授权运行态绑定"
    - "只允许在授权 lab 中做非破坏性验证"
    - "不能把 CSRF/请求伪造拦截写成外部输入等待"
  stop_conditions:
    - "无入口或无授权目标绑定 -> gap"
    - "在授权 lab 自测后仍无法取得可复核的请求真值 -> 登记 gap（owner 指向 chain_analyst/auth_auditor，不再回调 dynamic_prober）"
    - "禁止在未验证时把拦截视为已绕过"
evidence_required:
  - "interface_contract"
  - "control_semantics"
  - "candidate_bypass_request"
  - "negative_control"
  - "validated_chain_step"
---

## 概述

CSRF、anti-CSRF guard、same-origin token、per-request token、hidden field、Referer/Origin 校验、nonce、challenge-token、custom request header 等请求伪造控制，只是链路中的一个**可消解控制项**。chain_analyst 不得把这类拦截写成流程终点或外部 blocker；它必须构造下一步、交给可验证的 owner，并继续组合既有原语。
把它写成 terminal blocker 是交付错误；无验证证据时只能登记可行动 gap 并指向验证 owner。

## 正文

### 1. 需要建立的控制语义

遇到任何请求伪造控制时，先从源代码、配置、接口契约和运行态中回答：

1. 控制发生在哪个入口、路由、代理、过滤器、中间件或传输层？
2. 校验的是全局请求、路径族、方法族、浏览器表单，还是特定 handler？
3. Token、nonce、challenge 来自哪里？是否可读、可预测、可复用或可从响应中获得？
4. 校验的字段名、header 名、cookie、Referer/Origin、SameSite、session 或自定义值是什么？
5. 绕过后剩余哪些真实控制？不能变成“认证完全失效”的推断。
6. Target 中是否已有被验证的 route/controller、auth、session、protocol 或 method 差异可复用？

### 2. 通用消解通道

不要把注意力绑死在某个框架或产品上。所有通道都必须重新绑定目标证据，禁止直接继承公网 payload：

| 通道 | 要回答的问题 |
|---|---|
| token 获取与复用 | 是否已有匿名/低权响应、同 session 页面、错误页、API 响应、日志或文件读取能取得 token？token 是否可与当前 session 配对？ |
| token 泄露 | token 是否出现在响应、模板、日志、重定向、错误页、调试端点、配置或可读文件中？ |
| 请求形状差异 | 是否存在 POST/PUT/DELETE/OPTIONS、XML/JSON/text、multipart、SOAP 或 non-browser content-type 未纳入校验？ |
| 路由与方法族绕过 | 已验 route bypass、path normalization、suffix handler、custom header route 或 method dispatch 是否能进入同一 handler？ |
| 认证/身份桥 | target 中已有的 session、API key、token 或凭据能否牵引到同控制面？ |
| Origin/Referer 消解 | origin 和 target 之间可否由 SSRF、代理、自定义 host、redirect、TLS 重定向或解析差异制造可验证的 same-origin 关系？ |
| 状态前置 | 是否可先由 GET/HEAD/OPTIONS 或初始化接口建立 session、cookie、CSRF guard 状态，再进入受控请求？ |
| 控制边界缺口 | exempt list、静态规则、内网路径、健康检查、管理 test servlet 或 debugger 是否未覆盖该请求族？ |
| 引擎/协议副作用 | token 是否被脚本引擎、模板、message channel、RPC extension 或 resolver 消费后产生可观测差异？ |

### 3. 证据与 owner 规则

1. CSRF/anti-CSRF 拦截不得写成 `runtime_prerequisite_gaps` 里的“等待用户”或不可行动 blocker。
2. chain_analyst 必须把拦截至少转成一个 `control_resolution` 步骤：要使用什么已有原语、可能产出什么新 token、作用于哪个入口、剩余控制是什么。
3. 若源码和配置可确定但缺真实请求验证，由 `chain_analyst` 直接在授权 lab 内部实跑验证闭环（不再回调 `dynamic_prober`）；若涉认证语义缺口，owner 指向 `auth_auditor`。
4. 若缺入口、接口、路由形状或 token 来源信息，owner 指向 `api_extractor`、`arch_analyst`、`extractor` 或 `code_restorer`。
5. 若已有可信 route bypass 或身份原语，优先把它作为链路桥；若尚未验证，禁止当作已验绕过。
6. 输出仍需三对照：normal/low privilege baseline、candidate、negative。candidate 只有在授权 lab 得到机器可观测差异时才能标为 bypassed。
7. 禁止把“请求被 CSRF guard 拦截”重新解释成“无漏洞”；也禁止在没有任何验证证据时把 CSRF 视为必然可绕过。

### 4. 链路文档与脚本落盘要求

在 `chains/<chain_id>/exploit.py` 与 `chains/<chain_id>/chain_summary.md`（及私有 `work/` 过程记录）中必须明确写出控制消解的核心要素：

- `control_kind`、`target_interface_ref`、`control_evidence_refs`、`reuse_input_refs`
- `candidate_request_contract`、`negative_control_contract`、`remaining_controls`、`owner_experts`、`validation_step_refs`

对应消解步骤不得只有 "CSRF blocked"，必须是可执行的实际动作：从哪个入口/页面/Cookie 取得什么 token、如何带入后续请求、在授权 lab 实跑验证结果如何支持端到端链路闭环。
