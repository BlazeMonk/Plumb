---
title: "来源身份与请求构造控制"
doc_class: "methodology"
owner: "vuln_ssrf"
must_read: true
source: {kind: "external", ref: "https://www.zerodayinitiative.com/blog/2026/10/20/cve-2026-35273-ssrf-to-rce-in-oracle-peoplesoft; generalized rules only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  not_applies:
    - {kind: "artifact_signal", match: "eq:no_outbound_target_control"}
  prerequisites:
    - "已定位可控的服务端出站请求候选"
    - "目标地址、请求构造和运行部署形态可回溯"
  stop_conditions:
    - "目标不读取来源身份 -> not_relevant"
    - "目标来源判断或同主机部署证据缺失 -> unknown"
    - "无法证明请求构造或控制点 -> 禁止报告赋能结论"
  neighbor_boundary: "auth_auditor=控制真伪 | bypass_tester=绕过三态 | dynamic_prober=动态观测 | chain_analyst=组合 | 本档=出站来源语义"
evidence_required:
  - "request_control_ref"
  - "initiator_and_target_addr_ref"
  - "target_source_identity_ref"
  - "same_host_or_trusted_zone_evidence"
  - "border_reason"
  - "verification_spec"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "存在服务端可控出站请求的目标"}
---

## 正文

### 1. 请求构造控制

URL 之外，逐项检查 method、header、content-type、body 和认证注入是否可控。至少一项可控时写入 `request_control`，并绑定来源行和构造行，不得把 URL 可控推断为完整请求可控。

### 2. 来源身份影响

对每个候选回答四项：

1. 发起组件是谁；
2. 目标地址进入哪个网络域；
3. 目标实际可见来源是什么；
4. 目标是否按 IP、主机名或 service mark 判断信任。

目标只按 loopback、内网或服务 ID 信任时，输出 `origin_identity_effect = same_host | trusted_zone`，并给同主机证据、目标身份读取行和 allowlist 配置行。目标不读取来源时写 `not_relevant`；关键证据缺失时写 `unknown`，不得因目标名为 internal 而直接写 `trusted_zone`。

### 3. 边界

本档只登记 SSRF 的来源语义和可观测差异，禁止直接写以下结论：

- 来源成本地默认 allowlist；
- allowlist 绕过成功；
- local-only 接口真实可达；
- 完整 RCE。

这些结论分别由 `auth_auditor`、`bypass_tester`、`dynamic_prober` 和 `chain_analyst` 闭合。

### 4. 交接

`verification_spec` 写明请求构造模式、目标地址、目标可见来源、身份读取点、对照请求和预期差异。缺任一项时写 `unknown`，并把所需环境或控制材料移交给对应专家。

### 5. 证据边界

本档只做静态取证，不发请求、不重放、不写 confirmed。来源身份影响是链路材料，不是利用结论；真实触发和三态判定分别由 `dynamic_prober`、`review_attack_validator` 和 `bypass_tester` 完成。
