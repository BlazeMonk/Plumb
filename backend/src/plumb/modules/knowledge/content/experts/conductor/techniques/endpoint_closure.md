---
title: "conductor 终点校验技法"
doc_class: "technique"
owner: "conductor"
must_read: false
source: {kind: "manual", ref: "Steady-state unauth_rce & publication-grade closure checks", at: "2026-12-07"}
constraints:
  applies_to: [{kind: "stage", match: "eq:cross_stage"}, {kind: "expert_class", match: "eq:A"}]
  prerequisites:
    - "port_planner_view、verified_vuln_board、最终产物与验证结果可读"
  falsify_by: "任一成立即不适用：① 停机前未派 report_writer 收口；② 宣称 unauth_rce 但未通过生产稳态生存测试或无盲重放；③ 不可达结论未闭合核心栈攻击面"
  failure_modes:
    - "只看单点 sink 不组合多跳链"
    - "拿到 auth_rce 或首登强制改密即停手"
    - "多漏洞共用报告或 PoC 目录"
    - "动态验证 0 确诊后漏派 report_writer"
evidence_required: ["verified_vuln_board", "machine_verified_RCE_or_unreachable", "final_report_and_poc_index"]
---

## 正文

### 1. 结项前五查

1. **主干与核心栈覆盖**：十步主链路与目标技术栈匹配的核心 `vuln_*` 高危面是否均已闭合，未覆盖项是否写入 `coverage_gaps` / `open_items`。
2. **生产稳态 `unauth_rce` 核验**：是否确认该链在管理员完成正常首登改密后依然无凭据成立，且经过 `review_attack_validator` 洁净盲重放。
3. **未授权突破是否穷尽**：若目前仅有 `auth_rce`，是否已尝试 `vuln_route_bypass`、`vuln_authz_vertical`、`cred_config_hunter`、`auth_auditor`/`bypass_tester` 与链路组合。
4. **独立拆目录**：不同根因/入口/认证边界的漏洞是否各占独立 `chain_id`、`poc_id` 与独立 12 节分析报告。
5. **最终交付完备**：命中 `unauth_rce` 时 `poc_author` + `review_attack_validator` + `report_writer`（落盘 `~/.plumb/0day/`）均已验收；0 确诊闭合时已派 `report_writer` 走 no-chain fast path 交付收口报告。

### 2. 收口常见误区

- **首登强制改密当未授权**：依赖文档化初始密码或标准首次登录改密流程的链属 `auth_rce`，不得按 `unauth_rce` 提前结项。
- **0 确诊后空跑 `chain_analyst`**：无已验证漏洞时直接调度 `report_writer` 汇总已查面与缺口即可收口。
- **只留结论不留制品 / 只留脚本不留报告**：最终必须同时具备稳定 3-of-3 PoC、盲重放证据与出版级 12 节技术报告。
