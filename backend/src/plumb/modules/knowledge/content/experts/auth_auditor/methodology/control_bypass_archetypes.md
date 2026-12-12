---
title: "公开加固绕过原型"
doc_class: "methodology"
owner: "auth_auditor"
must_read: true
source: {kind: "external", ref: "horizon3.ai/attack-research/ 200 articles, 2026-10-28 · https://www.zerodayinitiative.com/blog/2026/10/20/cve-2026-35273-ssrf-to-rce-in-oracle-peoplesoft", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:auth_auditor"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
  prerequisites:
    - "源码、配置、部署形态、中间件顺序、接口和组件版本可读"
    - "全部 blocking_controls 输入与公开检索条件可回溯"
  stop_conditions:
    - "目标无匹配前提 -> pattern_not_target_confirmed"
    - "控制代码或运行配置不可证 -> inconclusive"
    - "公开模式与目标代码冲突 -> refuted_statically"
  neighbor_boundary: "本档出目标专属方案；bypass_tester 执行；dynamic/review 验证"
evidence_required:
  - "控制位置与执行顺序"
  - "目标映射证据"
  - "部署与网络边界前提"
  - "baseline/negative_control/candidate 设计"
validity: {as_of: "2026-10-28", review_by: "2027-01-28", target_range: "授权目标内身份、认证、路由、协议、网络和加固控制"}
---

## 正文

## 使用规则

公开文章只提示可能的控制薄弱形态。命中一个模式必须证明：目标存在对应控制；目标执行顺序与模式一致；版本、部署和配置未否证；并能构造 baseline、negative_control 和 candidate。禁止把公开 payload、产品名或 CVE 当作目标事实。

## 必查原型

| 原型 | 目标适配点 |
|---|---|
| 来源与地址信任 | loopback、内网、节点或网关 allowlist；确认控制读取的是真实连接来源、转发头还是证书；确认是否存在可让服务端代表外部输入发起连接的组件 |
| 替代网络边界 | 防火墙、ACL、隧道或另一入口；确认仍达同一 handler |
| 内部调用者标记 | body/header/协议字段中的节点、服务、集群标记；确认后续校验 |
| 分层解析差分 | 网关、应用、业务 parser 与 sink 的编码、次数、参数、header 差异 |
| 路由/协议归一 | path encoding、Unicode、fragment、反代重写、Host/X-Forwarded-* 差异 |
| 重定向与回调 | mTLS、SSO 回调、forward、代理认证、session/nonce 绑定差异 |
| 凭据强制与中继 | 认证回调、challenge-response、跨协议中继；票据、通道、下游身份绑定 |
| 能力协商与扩展信任 | 协议 capability、feature、auth mode、vendor extension 或 optional payload；确认服务端策略是否可被远端状态降级 |
| 缓存与临时会话 | cache key、cookie/token 复用、集群 session、刷新、登出或恢复路径 |
| 集群与任务信任 | 复制、agent 注册、作业、服务发现、任务 token、节点身份 |
| 默认身份与权限 | guest、manage、只读、anonymous role、scope/route RBAC 差异 |
| 中间件与时序 | 配置顺序、body/header 解析、TLS、开关、诊断入口、reload 时机 |
| 补丁与缓解覆盖 | patch-diff、workaround、WAF/网关是否覆盖 verb、编码、协议、节点角色 |

## 来源身份控制

来源 IP、主机名、locality 或服务标记不是身份本身。每个候选必须至少区分：

1. 后端比较的是 `remoteADDR`/`remoteHost` 等连接来源，还是可由外部伪造的转发头；
2. 代理对转发头是覆盖、追加还是透传；
3. 存在 SSRF/转发组件时，该组件发出的真实网络来源是什么；
4. 目标是否默认信任本机、内网、节点或集群身份。

同一主机上网络暴露组件与 local-only 组件并存时，只登记为控制前提，不得直接写“本地-only 可达”或“绕过成立”。真实触发由 `bypass_tester`/`dynamic_prober` 验证。

## 输出规则

候选绑定 `control_id`、源 `point_id`、代码位置、映射、前置、变化量、marker、失败形式；无输入登记 `no_method`，目标差异登记 `refuted_statically`。backport、WAF、部署差异需对照。
