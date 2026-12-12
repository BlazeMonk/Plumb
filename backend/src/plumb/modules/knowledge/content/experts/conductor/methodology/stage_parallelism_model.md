---
title: "主链路部署先行与阶段内并行编排模型"
doc_class: "methodology"
owner: "conductor"
must_read: true
source: {kind: "manual", ref: "Deploy-first 10-stage spine, parallel vuln_* waves & downgraded fallback routing", at: "2026-12-07"}
constraints:
  applies_to: [{kind: "expert_class", match: "eq:A"}, {kind: "stage", match: "eq:cross_stage"}]
  not_applies: [{kind: "expert_class", match: "eq:B"}]
  prerequisites:
    - "port_planner_view、verified_vuln_board 与 dispatchable_profile_ids 可读"
  stop_conditions:
    - "靶机部署未就绪 -> 优先闭环 deployment_engineer，不盲跑静态全扫"
    - "已打通经 review_attack_validator 确认的生产稳态 unauth_rce 且 report_writer 落盘完成，或全攻击面穷尽闭合"
  neighbor_boundary: "kernel=并发账本与动态直派快车道 | conductor=主链路与缺口编排 | execution_experts=单点研究与验证"
evidence_required: ["dependency_gate_decision", "parallel_batch_reason", "accepted_upstream_refs"]
---

## 概述

确立 Plumb 产品安全研究的**标准十步主链路（Deploy-First）**与**满载并发波次模型（单任务并发上限 4）**：前四步严格串联筑底，第五步由栈匹配 `vuln_*` 专项并发满载主攻，第六至十步交错流式实弹闭环。

## 下一跳

- [调查规程](investigation_protocol.md) · [工单字典](work_order_dictionary.md) · [就绪态路由](readiness_path_routing.md)

## 正文

### 1. 标准十步主链路（Deploy-First Spine）

```text
1. deployment_engineer —— 部署活靶机并完成首登改密达生产稳态（RuntimeEnvState）
2. extractor —— 原地物化只读目录树（extracted_root_abs / detected_stacks）
3. code_restorer —— 字节码/二进制栈还原源码树（source_root_abs；缺本地工具触发 code_restoration_degraded 时保留盲区直切阶段 4）
4. api_extractor —— 产出 interface_location.json 分片路由表（RouteRegistry）
5. 栈匹配 vuln_* 专项并发主攻（每波 3–4 路并行；free_auditor 降级按需补漏）
6. dynamic_prober —— 活靶机实弹验真（review_falsifier 降级纯静态/按需；盯紧 verified_vuln_board）
7. chain_analyst —— 组合已验证原语与绕过跳板，聚焦生产稳态 unauth_rce
8. poc_author —— 固化 3-of-3 单文件标准库 Python PoC（严格分立 unauth_rce/auth_rce）
9. review_attack_validator —— 洁净靶机独立盲重放终审
10. report_writer —— 产出 6 节总览 + 12 节深度报告，流式落盘 ~/.plumb/0day/
```

### 2. 阶段并发与按需补漏准则

#### 阶段 1 强制部署先行判定表（`adaptive` 模式同样生效）

| `port_planner_view` 状态 | 唯一允许派发 | 严禁派发 |
|---|---|---|
| 有授权实验机目标、`RuntimeEnvState` 不在 `completed_singleton_ports`，且无在途/终态失败部署单 | `next_work_orders` 仅含 1 条 `deployment_engineer` | `extractor`、`predeploy_planner`、`env_doctor`、`code_restorer`、`vuln_*`、`free_auditor` |
| `deployment_engineer` 在途 | 等待本单完成，不跨阶段扩派 | 禁提前并行派 `extractor` 或静态单 |
| `RuntimeEnvState` 已就绪 | 进阶段 2 `extractor`（已有 `auto_extract` 则复用/等待，勿重派） | 禁重派健康态 `deployment_engineer` |
| 部署多次尝试终态不可部署（`blocked`/`static_only`） | 记录降级原因后切入 `extractor` 纯静态分支 | 禁空转或死循环重派 |

1. **阶段 1–4 严格串联（并发 1，禁跨阶段混派）**：依次闭合 `RuntimeEnvState` → `ExtractedTree` → `RestoredSourceTree` → `RouteRegistry`；`completed_singleton_ports` 禁重派。`code_restorer` 因单次格式错或限额（如 `member_capture_limit`）被阻时先 `replacement_of` 1 次保源码树；仅确属 `unavailable_controller_config` 或替换仍阻才跳过阶段 3 并先单独派 `api_extractor`（禁派 `env_doctor`、禁空复用 `WAITING(external_input)`）。
2. **阶段 5 满载并行（每波 3–4 位 `vuln_*`；阶段 4→5 硬栅栏）**：
   - 必须等 `RouteRegistry` 进入 `completed_singleton_ports`（或 `api_extractor` 终态无可用路由）后方可进入阶段 5；`api_extractor` 未完/在途时严禁抢跑或同波混派任何 `vuln_*`；
   - 就绪后按 `detected_stacks` 并行派 3–4 个互补专项（如 Web/Java/Python/Node/Go/PHP 并发 `vuln_code_exec`+`vuln_route_bypass`+`vuln_authz_vertical`+`vuln_deserialization`/`vuln_file_access`/`vuln_sqli`）；禁向非原生栈派二进制专家；
   - `free_auditor` 仅在主力 0 确诊、跨类缺口或非标架构时按需唤醒。
3. **阶段 6–10 交错推进**：有候选即推 `dynamic_prober`，空槽推下波静态或 `auth_auditor`→`bypass_tester`；仅得 `auth_rce`（含初始密码/首登改密）禁停手，并行派 `vuln_route_bypass`+`vuln_authz_vertical`+`cred_config_hunter`+`auth_auditor`；`verified_vuln_board` 出现突破后立刻推 `chain_analyst`（按需配 `unauth_identity_harvester`）→ `poc_author` → `review_attack_validator` → `report_writer`（落盘 `~/.plumb/0day/`）。
