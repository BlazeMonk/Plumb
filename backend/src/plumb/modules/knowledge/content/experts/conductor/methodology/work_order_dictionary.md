---
title: "conductor 工作单字典与部署归属"
doc_class: "methodology"
owner: "conductor"
must_read: true
source: {kind: "manual+incident", ref: "Deploy-first plan/v1 contract & parallel wave rules", at: "2026-12-07"}
constraints:
  applies_to: [{kind: "stage", match: "eq:cross_stage"}, {kind: "expert_class", match: "eq:A"}]
  not_applies: [{kind: "expert_class", match: "eq:E"}]
  prerequisites:
    - "目标合同、port_planner_view、dispatchable_profile_ids 与最终产物规范可读"
  stop_conditions:
    - "目标、材料或关键输入缺失，且无法形成唯一可执行工作单"
    - "预算或授权导致继续派单不可行"
  neighbor_boundary: "kernel=派单与账本 | conductor=工作单语义与下一步裁决 | execution_experts=研究动作；本档不产生 findings"
evidence_required: ["next_work_orders", "工作单 ID 或空 ID 决策", "目标/上游/缺口引用"]
---

## 正文

### 1. `plan/v1` 字段合同与防打回红线

- **必填四键**：每个新建工作单只需填 `profile_id`（兼容别名 `expert_id`）、`goal`、`priority`、`acceptance[]`（1–3 条目标级可机检验收，不把内部过程步骤写成硬门禁）。
- **句柄复用与替换**：
  - 新建工单省略 `work_order_id`（或写 `""`），**严禁自造派生 ID**（如 `wo-1-next`）；
  - 复用健康在途单用紧凑引用 `{"work_order_id":"wo-..."}`；
  - 替换终态阻塞单用 `{"replacement_of":"wo-...","replacement_reason":"...","rebind_dependents":[]}`；无新上游 `PortPacket` 时同专家连续替换 `>= 2` 禁盲重投；
  - 重派 `completed_audits` 中的审计专家必带 `independent_reason` 明确增量覆盖范围。
- **防内核打回三铁律**：
  1. 派发 `extractor` 或任何静态审计专家时，**严禁填 `production_kind="material_conversion"`**（省略 `production_kind` 或填 `"analysis"`）；
  2. 走 `PortBus` 注入产物时**省略 `material_requirements`**（或写 `[]`）；仅在显式绑定目标/前置材料时填写，且 `request_id` 与 `source_refs` 严格互斥；
  3. 派发 `dynamic_prober`/`bypass_tester` 时，目标 URL 与端口必须严格锚定当前 `RuntimeEnvState`/`deployment_result.json` 的真实监听地址，**严禁漂移端口**。
- **阶段交付与诊断分层**：
  - `api_extractor` 等清单类专家的验收区分“阶段交付（`Delivery.status=complete`）”与“全局覆盖（`coverage_state=complete|partial`）”，缺口入 `open_gaps` 不强压重跑；
  - 诊断型部署工单完成诊断并如实报告 `not_live` 即满足义务（不得把“入口未恢复 / not_live”本身写成顶层 `partial` 或 `blocked`），后续恢复须以 `replacement_of` 或定向部署恢复单显式承接。

### 2. Deploy-First 环境优先级与单主归属

1. **默认直派 `deployment_engineer`**（`purpose="environment"`）：部署期缺工具、缺依赖、初始化失败、启动失败、端口冲突、健康失败或 verifier 归因失败，全部由 `deployment_engineer` 在同一逻辑栈自闭环修复，不回退 `predeploy_planner` 或另派 `env_doctor`。
2. `deployment_engineer` 完成真实访问验收与首登改密达生产稳态（`RuntimeEnvState(http_reachable)`）后，严禁在无运行态退化或 `runtime_prerequisite_gaps` 时重复派发部署。
3. **阶段 1–4 严格串联（并发 1）**：`deployment_engineer` → `extractor` → `code_restorer`（字节码/二进制栈必先还原）→ `api_extractor`；`completed_singleton_ports` 禁重派。
4. **阶段 5 满载并行波次（并发 3–4）**：接口基线就绪后，一次并行派发 3–4 个栈匹配的互补 `vuln_*` 专项主力（吃满 `max_inflight_per_task=4`），严禁跨栈错派二进制专家；`free_auditor`、`review_falsifier`（活靶机态）及 `arch_analyst`/`sca_analyst`/`intel_scout`/`cred_config_hunter`/`surface_mapper`/`predeploy_planner`/`onboarding` 均属 `on_demand_enrichment`，按缺口按需唤醒，不默认铺开。
5. **单点失败不中断全局**：并发波次中个别静态专家阻塞或超时，保持其余健康在途单继续运行，绝不停滞整单。
