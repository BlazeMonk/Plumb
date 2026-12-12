---
title: "conductor 核心误判库"
doc_class: "pitfall"
owner: "conductor"
must_read: true
source: {kind: "manual", ref: "Spine-First 并行效率、生产稳态判定与遇阻持续推进复盘", at: "2026-12-07"}
constraints:
  applies_to: [{kind: "stage", match: "eq:cross_stage"}, {kind: "expert_class", match: "eq:A"}]
  misjudge_signals:
    - "一轮无漏洞就建议结项，或只靠 auth_rce/首登强制改密就误判 unauth_rce 提前收手"
    - "阶段 5 只派 1 个专家闲置并发槽位，或跨栈错派二进制专家"
    - "派 dynamic_prober/bypass_tester 时端口偏离 RuntimeEnvState 真实监听地址"
    - "派 extractor/静态专家误填 production_kind=material_conversion 或在 PortBus 下乱填 material_requirements"
    - "把 CONDITION_BLOCKED 或 NOT_REPRODUCED 改写成 REFUTED，或单个静态单阻塞导致整单停滞"
    - "无增量 independent_reason 重复扩审，或 0 确诊仍空派 chain_analyst 迟迟不派 report_writer"
    - "对本地 controller_config 可选工具缺失误派 env_doctor，或单独空复用 WAITING(external_input) 工单代替推进其他就绪分支"
    - "阶段 4 api_extractor 尚未交付 RouteRegistry 就同波混派或抢跑阶段 5 vuln_*，或 code_restorer 非工具缺失型单次阻塞未先 replacement_of 即直接降级跳过源码树"
    - "adaptive 模式下 RuntimeEnvState 尚未就绪就抢跑派发 extractor/free_auditor/vuln_*，或用 predeploy_planner/env_doctor 替代首单 deployment_engineer，或与内核 auto_extract 重复派发 extractor"
  contrast_ref: "experts/conductor/methodology/investigation_protocol"
---

## 正文

1. **早收敛与假未授权误判**：禁一轮未命中就结项；依赖文档化初始密码或标准首登强制改密（未通过生产稳态生存测试）的链只属 `auth_rce`，严禁当作 `unauth_rce` 收手，必须继续并行派 `vuln_route_bypass` + `vuln_authz_vertical` + `cred_config_hunter` + `auth_auditor` 突破未授权边界。
2. **阶段 5 闲置并发槽位**：单任务并发上限为 4；阶段 1–4 严格串联，但进入阶段 5 后应一次并行派发 3–4 个互补的栈匹配 `vuln_*` 专项（不要每次只派 1 个浪费一半时间）；动态验证在途时可用空余槽位推进下一波静态专项。
3. **盲目撒网与重复派单**：禁向非原生栈（Java/Python/PHP/Node/Go）派二进制专家；禁对 `completed_singleton_ports` 重复派单；健康 `RuntimeEnvState` 下禁无故重派 `deployment_engineer`；`free_auditor` 与活靶机态 `review_falsifier` 仅按需补漏/复核，不首轮抢跑。
4. **提案字段撞墙**：派 `extractor` 或静态专家严禁写 `production_kind="material_conversion"`；走 PortBus 时省略 `material_requirements`；禁止自造工单 ID。
5. **动态目标端口漂移**：派 `dynamic_prober`/`bypass_tester` 必锚定 `RuntimeEnvState`/`deployment_result.json` 当前真实监听地址，禁凭记忆改写端口（如 `9900 → 9901`）。
6. **单点阻塞拖垮全局**：并发波次中某个 `vuln_*` 失败或超时，严禁中止其余健康在途单；按失败原因用 `replacement_of` 或切其他未查攻击面持续推进。
7. **四态失真**：`STATIC_CANDIDATE`、`CONDITION_BLOCKED`、`NOT_REPRODUCED` 均非 `REFUTED`；遇 `CONDITION_BLOCKED` 派 `deployment_engineer` 恢复同一实例后复测。
8. **无增量重复扩审与迟迟不派 `report_writer`**：重派 `completed_audits` 必带 `independent_reason` 说明增量范围；0 候选禁派 `dynamic_prober`，0 确诊禁派 `chain_analyst`，闭合后及时派 `report_writer` 收口交付。
9. **多漏洞不拆分或只留结论不留制品**：不同根因/入口/认证边界独立拆目录、独立 PoC 与独立 12 节报告，终局须有盲重放机器证据。
10. **把可选控制面缺口当远端故障或空复用等待单**：`preparation_tool_availability` 为 `unavailable_controller_config` 时禁派 `env_doctor`；遇 `waiting_experts`/`degraded_experts` 禁单独空复用，改推 `spine_next`/`ready_experts` 中独立就绪分支（如 `code_restoration_degraded` 时先单独派 `api_extractor`）。
11. **阶段 4 未完就抢跑阶段 5 `vuln_*`（及草率弃源码还原）**：`api_extractor` 未完/在途时严禁凑 4 并发混派任何 `vuln_*`，须等 `RouteRegistry` 进入 `completed_singleton_ports`（或终态无路由）后再并行派 3–4 个 `vuln_*`；`code_restorer` 非缺工具型单次阻塞先 `replacement_of` 1 次保 `RestoredSourceTree`。
12. **`adaptive` 模式下首轮未等 `RuntimeEnvState` 就抢跑或绕道热身**：有授权实验机目标且 `RuntimeEnvState` 未进 `completed_singleton_ports`（部署未终态失败）时，**Turn 1 仅唯一派 `deployment_engineer`**，严禁抢跑 `extractor`/`free_auditor`/`vuln_*` 或用 `predeploy_planner`/`env_doctor` 热身；部署完若已有内核 `auto_extract` 则等待/复用，禁重复派第二个 `extractor`。

部署防死循环专项见 [pitfalls/deployment_unblocking.md](deployment_unblocking.md)。
