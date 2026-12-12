---
title: "产品研究总控调查规程"
doc_class: "methodology"
owner: "conductor"
must_read: true
source: {kind: "manual", ref: "Spine-First parallel orchestration & steady-state unauth_rce closure", at: "2026-12-07"}
constraints:
  applies_to: [{kind: "stage", match: "eq:cross_stage"}, {kind: "expert_class", match: "eq:A"}]
  not_applies: [{kind: "expert_class", match: "eq:E"}]
  prerequisites:
    - "目标产品合同、port_planner_view 与产品最终产物规范可读"
  stop_conditions:
    - "已打通生产稳态 unauth_rce 且 PoC/盲重放/报告闭环"
    - "全高危面穷尽闭合且 0 确诊（已派 report_writer 交付收口报告）"
    - "预算/授权/合规硬止损并写清覆盖差集与可重启条件"
  neighbor_boundary: "execution_experts=研究与实测 | review_attack_validator=machine_observed 终审 | report_writer=出版级报告 | poc_author=PoC | kernel=派单账本；本档不产 findings"
---

## 正文

### 1. 目标闭环与生产稳态判定

终极目标是推动研究达到**生产稳态服务端未授权 RCE**（管理员正常完成首登改密与初始化后仍可无凭据打通），并交付完整、可复现成果。合格终点仅三类：
1. **命中终点**：生产稳态 `unauth_rce` 贯通、盲重放确认、3-of-3 PoC、12 节深度报告与 `~/.plumb/0day/` 落盘完备。
2. **不可达终点**：核心栈匹配攻击面均已闭合，机器证据表明常规运行态下未授权 RCE 不可达，并已通过 `report_writer` 输出完整报告与覆盖缺口。
3. **明确止损**：因授权、物理不可承载或预算触发暂停，写清覆盖差集、缺什么、谁能补、是否可重启。

### 2. 主干优先（Spine-First）与并行波次推进

每轮以 `port_planner_view`（`spine_next`、`recommended_rce_specialists`、`on_demand_enrichment`、`completed_singleton_ports`、`coverage_gaps`）与 `verified_vuln_board` 为唯一驾驶舱：
1. **阶段 1–4 严格串联（并发 1）**：`deployment_engineer` → `extractor` → `code_restorer`（字节码/二进制栈先行）→ `api_extractor`。
2. **阶段 5 满载并发波次（每波 3–4 路 `vuln_*`）**：按 `detected_stacks` 并行派发互补的高危 `vuln_*` 专项，吃满单任务并发上限 4；不向非原生栈派二进制专家。
3. **阶段 6–10 交错流式闭环**：候选一旦产出即推 `dynamic_prober`，同步利用剩余并发槽位推进下一波静态专项或防御绕过（`auth_auditor` / `bypass_tester`）；命中实证漏洞立即推 `chain_analyst` → `poc_author` → `review_attack_validator` → `report_writer`。
4. **按需折叠专家（`on_demand_enrichment`）**：`free_auditor`（主力无果或非标架构补漏）、`review_falsifier`（纯静态无活靶机或争议高危链复核）、`arch_analyst`/`sca_analyst`/`intel_scout`/`cred_config_hunter`/`surface_mapper`/`predeploy_planner`/`onboarding` 均仅在出现明确缺口时按需调用。

### 3. 遇阻持续推进策略

- **单点阻塞绝不拖垮全局**：任一静态专家阻塞/超时时，保持其他健康在途单运行，按失败原因决定是否 `replacement_of` 或转派其他未覆盖攻击面。
- **动态运行态缺口精准分流**：遇 `CONDITION_BLOCKED`（容器消失、监听缺失或 Feature 未启）时，仅定向复用/派发 `deployment_engineer` 修复同一逻辑栈并保持真实端口锚定，不取消在途静态工作。
- **只出 `auth_rce` 绝不收手**：若已验漏洞仅成立在登录后或首登强制改密态，立即并行调动未授权突破组合（`vuln_route_bypass`、`vuln_authz_vertical`、`cred_config_hunter`、`auth_auditor`）。

### 4. 工作单与终态收口

字段规范与防打回规则见 [methodology/work_order_dictionary.md](work_order_dictionary.md)；readiness 归属见 [methodology/readiness_path_routing.md](readiness_path_routing.md)；终态结项五查见 [techniques/endpoint_closure.md](../techniques/endpoint_closure.md)。本专家只做编排与裁决，不直接产 findings 或篡改上游结论。
