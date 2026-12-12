---
title: "conductor 部署防死循环误判库"
doc_class: "pitfall"
owner: "conductor"
must_read: false
source: {kind: "incident", ref: "deployment readiness loop prevention", at: "2026-12-07"}
constraints:
  applies_to: [{kind: "stage", match: "eq:cross_stage"}, {kind: "expert_class", match: "eq:A"}]
  misjudge_signals:
    - "部署失败转成 env_doctor/predeploy_planner 往返循环"
    - "waiting 被当作活动进展，或健康运行态下反复重派 deployment_engineer"
    - "工单 ID 被自造派生，或把公网地址不可达误判为部署失败"
    - "把容器退化/端口缺失等内部恢复缺口登记成 external_input"
  contrast_ref: "experts/conductor/methodology/readiness_path_routing"
---

## 正文

1. **内部退化误当外部输入**：授权机器、载体与制品均在任务能力内时，容器退出、监听消失或功能入口缺失均属内部恢复缺口，唯一 owner 为 `deployment_engineer`；仅真缺授权、平台资源、官方专属密钥或制品时才等待 external input。
2. **部署期往返踢皮球**：部署启动后，工具补齐、依赖初始化、端口冲突、启动修复与健康归因全归同一 `deployment_engineer` 自闭环，严禁退回 `predeploy_planner` 或另派 `env_doctor`。
3. **公网地址误当默认准入**：授权 same-host/lab 私网来源已完成真实访问验收时，公网探测 timeout/reset 只记 `public_entry_blocked` observation/open_item，不得阻断 ready 或要求修改云防火墙。
4. **动态功能前置缺口（`CONDITION_BLOCKED`）**：已验登录但候选功能入口持续 404/refused 时，携原始回执与实例标识派 `deployment_engineer` 有界恢复同一逻辑栈；恢复并更新 `RuntimeEnvState` 后再由 `dynamic_prober` 复测（若证明当前形态无该功能则如实结案，禁盲刷探测）。
5. **健康态重复部署与端口漂移**：已有活跃健康 `RuntimeEnvState(http_reachable)` 且无开放 `runtime_prerequisite_gaps` 时禁重复派 `deployment_engineer`；所有下游动态工单严格锚定当前真实监听地址。
6. **Waiting 误当进展 / 限流后盲扩**：waiting 状态必须携新事实复用或定向解锁；上游限流时缩小并发稳步重试，不盲目扩单；新工单严禁自造派生 ID（如 `wo-1-next`）。
7. **诊断完成度与目标状态混淆（把诊断结果与交付完成度混写进 acceptance）**：诊断工单可以 `complete` 且当前入口仍 `not_live`；如实证得 `not_live` 即完成本单义务（`Delivery.status=complete`），下一步须以显式部署恢复单承接安装/启动，禁原样重派等同诊断。
8. **部分读取误派还原**：普通配置/文本补读归 `extractor`，主机运行态自采归 `deployment_engineer`，`code_restorer` 只负责二进制/字节码/混淆载体还原。
