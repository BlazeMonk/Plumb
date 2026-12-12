---
title: "CSRF 等请求伪造控制的真实验证方法"
doc_class: "methodology"
owner: "dynamic_prober"
must_read: true
source: {kind: "manual", ref: "运营者 2026-11-15 指示：请求伪造控制拦截不能终止动态验证，必须作为 control_resolution 验证单元继续实测", at: "2026-11-15"}
annex: []
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S11"}
    - {kind: "stage", match: "eq:S12"}
    - {kind: "stage", match: "eq:S15"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
  neighbor_boundary: "vuln_* 专家=候选定义 | auth_auditor=身份与授权语义 | bypass_tester=已验控制绕过 | chain_analyst=最终链路组合 | deployment_engineer=环境供给 | dynamic_prober=在授权 lab 中验证控制消解后的真实请求真值"
  prerequisites:
    - "TaskPack 已给出 assigned 候选、方法族 probe 或 control_resolution 验证单元"
    - "授权 lab、target_ref、网络白名单、入口和访问契约可用"
    - "能够构造 baseline/candidate/negative 三对照"
  stop_conditions:
    - "环境不合法或缺入口 -> inconclusive 与可行动 gap，不得改成 bypassed"
    - "能力或授权不足 -> inconclusive 与下一跳 owner"
    - "三对照、marker 或证据缺失 -> inconclusive/gap"
    - "禁止仅因 CSRF/anti-CSRF/请求伪造拦截而宣布 point 级终局 blocked"
evidence_required:
  - "control_kind"
  - "resolution_channel"
  - "candidate_request_shape"
  - "baseline_control"
  - "negative_control"
  - "machine_visible_marker"
  - "evidence_refs"
  - "next_owner_when_gap"
---

## 概述

CSRF、anti-CSRF、per-request token、nonce、challenge-token、hidden field、custom request header、Origin/Referer 校验、SameSite 或其他请求伪造控制，都不能成为 dynamic_prober 的 terminal blocker 或普通终局 blocked。它们是 `control_resolution` 的一部分：动态验证专家需要把拦截本身或上游消解假设转成一个或多个点级验证单元，继续在授权 lab 中实测请求形状、控制边界和 marker。

本档只验证控制消解结果，不组装最终利用链，不把 dynamic_prober 改成 chain_analyst。若消解未验证成功，结论保持 `inconclusive` 并登记 gap；不得把“控制存在”重写为 `not_exists`，也不得把候选点定义改掉。

## 正文

### 1. 控制识别与验证单元

遇到或预期请求伪造控制时，先记录：

1. `control_kind`：请求伪造控制的具体语义，不硬编码字段或 header 名。
2. 触发层：入口、路由、代理、过滤器、中间件、传输层或 handler 内部。
3. 覆盖范围：全局、路径族、方法族、内容类型、身份族或特定入口。
4. 令牌或挑战来源：响应、模板、session、错误页、日志、可读状态或外部持有人。
5. 依赖状态：初始化、身份、SameSite、Origin/Referer、nonce 生命周期、一次性状态或服务端序列。

若原候选点被拦截，不要停止在该响应；把消解尝试登记为当前 point/method-family 的验证步骤，保持同一 `point_id`、候选效应和分母归属。

### 2. 通用消解验证通道

以下通道必须按目标证据重新验证，禁止直接继承公开 payload 或另一个产品的结论：

| `resolution_channel` | 需要验证的问题 |
|---|---|
| `token_acquisition_reuse` | 同一响应、初始化请求、错误页、可读状态或既有访问契约能否取得可配对 token，并让 candidate 保持原有身份与候选效应？ |
| `token_leak` | token/nonce/challenge 是否泄露到响应、模板、日志、重定向、错误页、调试状态或可读配置中，且可与 baseline/candidate/negative 对齐？ |
| `request_shape_variance` | method、content type、multipart、encoding、message format、stream shape 或协议变体是否落在控制覆盖之外并命中同一 candidate marker？ |
| `route_method_family` | 已有 route、path normalization、method dispatch 或其他路由族差异能否进入同一 handler 且不改变候选定义？ |
| `identity_session_bridge` | 已授权访问契约、低权身份、session、API key 或其他身份原语能否建立后续验证所需状态，而不伪造或外扩大权限？ |
| `origin_referer_resolution` | 可控 Origin/Referer、代理、重定向、resolver 差异或前端语义能否形成控制认可的来源关系，并仍保持三对照？ |
| `state_prerequisite` | 无副作用初始化、预检请求或既有状态建立能否产生 valid control state，随后 candidate 得到机器可见差异？ |
| `exemption_boundary_gap` | exempt list、路由族、静态资源、健康检查、内网入口、管理面或错误路径是否未覆盖该请求族？ |
| `engine_protocol_side_effect` | 协议解析、序列化、模板、脚本引擎、消息通道或其他引擎副作用是否让控制状态失效或产生可观测差异？ |

一次只验证一个 channel 的一个 representative shape。该验证单元的结论仅说明当前控制消解请求是否得到 candidate marker，不自动证明最终漏洞或完整链路。

### 3. 三对照与机器可见 marker

每个消解单元必须保持点级三对照：

1. `baseline`：上游定义的 direct/normal 或 low-privilege request shape，用于确认基础控制语义。
2. `candidate`：应用当前 `resolution_channel` 后的 request shape，仍指向 assigned 入口与候选效应。
3. `negative`：同一允许/豁免/身份范围内不应命中 marker 的变体，用于排除与环境无关的偶然差异。

`exists` 只能来自 candidate 的机器可见、可归因、可复现 marker 与三对照闭合；拦截响应、普通 200、错误文案或模型自述都不是 marker。若控制看似失效但没有 marker，写 `inconclusive`。不得把负面对照改成不同候选点，也不得因控制生效就改写原定义或直接 award vulnerability。

### 4. runlog 与 verdict 记录

相关 `runlog.json` 应在点级基础字段上增加：

```json
{
  "control_resolution": {
    "control_kind": "<generic-control-semantics>",
    "resolution_channel": "<one-generic-channel>",
    "candidate_shape": "<normalized-but-machine-readable-request-or-state-description>",
    "negative_shape": "<matching-negative-control-description>",
    "marker": "<machine-visible-marker-or-empty>",
    "evidence_refs": ["<ev-...>"],
    "verified_resolution": false
  },
  "controls": {
    "baseline": {"status": "pass|fail|not_tested|no_effect", "marker": "...", "evidence_refs": []},
    "candidate": {"status": "pass|fail|not_tested|no_effect", "marker": "...", "evidence_refs": []},
    "negative": {"status": "pass|fail|not_tested|no_effect", "marker": "...", "evidence_refs": []}
  },
  "conclusion": "inconclusive"
}
```

要求：

1. `control_kind` 使用语义名，禁止硬编码产品、语言、框架或具体 header 字段名。
2. `resolution_channel` 必须来自通用通道或明确写为 `observed_unclassified_channel`。
3. `candidate_shape` 记录请求/状态形状，不把完整敏感 token、cookie 或大响应体写进模型上下文；原文落证据面并引用 `ev:`。
4. `negative_shape` 与 candidate 保持必要同源差异。
5. `verified_resolution` 只有在 candidate marker 与三对照闭合时才可为 `true`；即便如此，点级 `conclusion` 仍按原候选合同判定，不自动写 `bypassed`。
6. 未验证时 `conclusion` 为 `inconclusive`，并在 `gap` 记录 `condition_kind=control_resolution_unverified`、最小补充证据和 `next_owner`。

`verdict.md` 必须说明控制拦截是不是当轮 candidate 的观测结果、使用了哪个通道、三对照状态、marker 是否为空，以及未闭合时 why 与下一跳 owner。`verdict_index.csv` 仍保持既有固定列，不新增会破坏合同 schema 的列；补充信息进入 `runlog.json`、`verdict.md` 与 `notes`。（注：在当前 `dynamic-verifier/v2` 单文件轻量交付模式下，上述过程记录仅保留于私有 `work/`，控制面唯一 Final Delivery 仍为 `out-{session_id}/dynamic_verification_result.json`，并在 `verified_vulnerabilities[]` 中通过 `repro_script_path` 与 `exploitation_conditions` 反映复现脚本与控制消解前提。）

### 5. 缺口与下一跳 owner

未验证或无法补证时，写可行动 gap，不改成外部输入等待：

- 缺真实请求真值或三对照：`next_owner=dynamic_prober`，注明需要补充的 request shape/marker。
- 缺身份、session 或访问语义：`next_owner=auth_auditor`，说明需要哪类授权状态而不是要求提权。
- 缺入口、interface contract 或调用方式：`next_owner=api_extractor`。
- 缺架构、控制层或依赖归属：`next_owner=arch_analyst`。
- 缺提取材料或配置材料：`next_owner=extractor`。
- 缺可用源码理解：`next_owner=code_restorer`。
- 运行环境或目标入口不可用：`next_owner=deployment_engineer`，并保持 runtime prerequisite gap 语义。

CSRF 控制只是验证中的条件项。上游已有可复用 route bypass、认证或 session 原语时，dynamic_prober 可以验证其能否成为请求伪造控制的消解通道；但没有验证证据时，不得把它当作已绕过，也不得假装通道必然存在。
