---
title: "研究缺口调度矩阵"
doc_class: "technique"
owner: "conductor"
must_read: true
source: {kind: "manual", ref: "Spine-First parallel wave dispatch & gap-driven routing", at: "2026-12-07"}
constraints:
  applies_to: [{kind: "stage", match: "eq:cross_stage"}, {kind: "expert_class", match: "eq:A"}]
  prerequisites:
    - "port_planner_view、verified_vuln_board 与最终产物规范可读"
  falsify_by: "任一成立即不适用：① 有未探索高危面却反复派已闭合专家；② 停止建议无覆盖差集；③ 终稿缺报告或脚本；④ 阶段 5 长期只派 1 个专家闲置并发槽位"
  failure_modes:
    - "阶段 5 只派单专家拖慢整体耗时"
    - "过早结项或把 auth_rce/首登改密误当 unauth_rce"
    - "动态工单端口漂移或重复派发健康部署"
    - "跨技术栈错派二进制专家"
evidence_required: ["plan/v1", "覆盖差集", "machine_observed引用", "最终报告与PoC目录"]
---

## 正文

### 1. 主干优先（Spine-First）与并发波次总纲

```text
阶段 1–4（严格串联，并发 1）：deployment_engineer -> extractor -> code_restorer（字节码/二进制栈）-> api_extractor
阶段 5（满载并发，并发 3–4）：一次并行派发 3–4 个按 detected_stacks 匹配的互补 vuln_* 专项主力
阶段 6–10（交错流式闭环）：dynamic_prober -> chain_analyst -> poc_author -> review_attack_validator -> report_writer
按需折叠（gap_only）：free_auditor / review_falsifier（活靶机态）/ cred_config_hunter / auth_auditor / bypass_tester / arch_analyst / sca_analyst / surface_mapper / intel_scout
```

### 2. 场景化缺口调度矩阵

| 当前缺口 / 阻塞场景 | 精准调度策略 | 合格产出 |
|---|---|---|
| 未部署 / 容器退化 / `CONDITION_BLOCKED` 缺监听 | 唯一派发/复用 `deployment_engineer`（锚定同一实例，健康态禁重派） | `RuntimeEnvState(http_reachable)` |
| 源码未物化 | `extractor`（严禁填 `production_kind="material_conversion"`） | 只读 `ExtractedTree` + `detected_stacks` |
| 字节码/二进制未还原 | `code_restorer` | 多文件 `RestoredSourceTree` |
| 接口基线未建 | `api_extractor` | 分片 `RouteRegistry` |
| 首波高危原语挖掘（Web/托管栈） | **并行 3–4 路**：`vuln_code_exec` + `vuln_route_bypass` + `vuln_authz_vertical` + (`vuln_deserialization`/`vuln_file_access`/`vuln_sqli`/`vuln_server_injection`) | 多份 `StaticCandidateBundle` |
| 首波高危原语挖掘（原生 ELF/PE/C/C++） | **并行**：`vuln_mem_primitive` + `vuln_rop_chain` + `vuln_code_exec`（非原生栈禁派二进制专家） | 原生候选与利用前置 |
| 候选未实弹验真 | `dynamic_prober`（严格锚定 `RuntimeEnvState` 真实端口；0 候选禁派） | `DynamicVerificationSet` / `ValidatedVulnRegistry` |
| 仅拿到 `auth_rce` 或首登改密态，缺未授权起点 | 并行派 `vuln_route_bypass` + `vuln_authz_vertical` + `cred_config_hunter` + `auth_auditor` | 真实未授权突破原语 |
| 高危链被代码级过滤/沙箱/鉴权拦住 | `auth_auditor`（方案设计）→ `bypass_tester`（本地白盒成对实测） | `bypassed/not_bypassed/control_absent` Dossier |
| 主力 `vuln_*` 0 确诊或遇非标/自研协议架构 | 按需唤醒 `free_auditor` 跨类补漏（写明增量盲区） | 跨类增量 `StaticCandidateBundle` |
| 已验漏洞待拼端到端链 | `chain_analyst`（0 确诊禁派；缺未授权身份按需配 `unauth_identity_harvester`） | `AttackChainSet`（严格区分 `unauth_rce`/`auth_rce`） |
| 成链待固化 / 终审 / 报告 | `poc_author` → `review_attack_validator` → `report_writer`（0 确诊直接派 `report_writer` 收口） | 3-of-3 PoC + 12 节深度报告 + `~/.plumb/0day/` |
| 纯静态无活靶机 / 争议高危链盲审 | 按需派 `review_falsifier`（活靶机常规候选直接走 `dynamic_prober`） | `ClaimFalsificationSet` |

### 3. 前沿优先级与并发纪律

```text
已验证漏洞成链/PoC/盲重放/报告 > 活靶机动态验真 > 阶段 5 并行 vuln_* 波次（吃满并发 4） > 按需补漏与绕过
```

- 单任务默认并发上限 4；有在途 `dynamic_prober` 时，剩余槽位可并发推进下一波未覆盖 `vuln_*`，避免串行空等；
- `completed_singleton_ports` 禁重派；重派 `completed_audits` 必带 `independent_reason` 写清增量范围；同专家无新上游 `PortPacket` 连环 `replacement_of >= 2` 禁盲目重试。
- 终点收口五查见 [techniques/endpoint_closure.md](endpoint_closure.md)。
