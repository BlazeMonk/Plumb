---
title: "部署后运行态退化恢复"
doc_class: "methodology"
owner: "deployment_engineer"
must_read: false
source: {kind: "incident", ref: "onboarding observes a previously deployed target becoming unavailable", at: "2026-11-07"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:deployment_engineer"}
  not_applies:
    - {kind: "expert_id", match: "eq:onboarding"}
  prerequisites:
    - "存在已部署、已可访问或已验收过的目标实例/回执"
    - "当前观测显示目标运行态退化或主入口不可用"
    - "机器、载体、实例和制品仍在任务授权内"
  stop_conditions:
    - "目标实例或制品无法从任务材料回溯 -> blocked"
    - "授权、平台资源或物理前提缺失 -> blocked 或移交外部输入"
    - "同一证据化假设两轮失败且无新事实 -> partial/blocked，不得盲试"
  neighbor_boundary: "onboarding=发现并裁决当前 not_ready | deployment_engineer=产品实例、进程、生命周期、端口映射、初始化和运行态恢复 | env_doctor=Docker/QEMU 载体工具能力 | 本专家不生产漏洞结论"
evidence_required:
  - "current_target_identity"
  - "before_unavailable_evidence"
  - "failure_class_or_hypothesis"
  - "minimal_repair"
  - "current_access_validation"
  - "rollback_or_recovery_point"
  - "post_state"
validity: {as_of: "2026-11-07", review_by: "2027-05-01"}
---

## 正文

## 1. 定位

本方法处理**已经完成过部署或验收的目标发生运行态退化**，例如容器/进程退出、主入口 refused、端口映射失效、初始化状态回退或服务无法访问。它是一个能力与判断框架，不是固定流水线：一次 transient 退出可以做最小恢复；持续崩溃先找根因；载体工具缺失交 `env_doctor`；缺授权或制品保留 blocked；静态研究不依赖运行态时不需要等待本方法完成。

## 2. 观测优先

先证明**当前事实**，不外推历史成功。最小取证应包含当前实例/镜像身份、生命周期状态、退出或错误信号、最近启动/日志片段、端口映射和部署登记的主入口实测。只选择最能解释失败的一组观测，不做全端口扫描、日志全量倒出或资源巡检。

## 3. 分支判断

| 当前证据 | 倾向处置 |
|---|---|
| 一次退出、无持续 fatal、同一实例仍可回溯 | 最小恢复后复测真实入口 |
| 启动后立即退出或重复崩溃 | 先取首个 fatal 与配置/依赖归因，禁止重复同一恢复命令 |
| 入口 refused 但实例 running | 实例内监听、协议身份、映射与启动完成度对账 |
| 载体 daemon/工具缺失或损坏 | 保持在授权范围内恢复；属于载体能力缺口时按任务能力移交 `env_doctor` |
| 授权、平台资源、制品或 license 官方输入缺失 | 写明确 blocked/外部条件，不以重启替代 |
| 研究不依赖运行态 | 记录 open condition；是否阻塞静态工作由 conductor 按目标决定 |

## 4. 恢复原则

1. 优先保存现场证据与可回滚点，再修改。
2. 优先恢复**同一逻辑栈**；仅当同一栈不可恢复且有证据化分支依据时才重建。
3. 只做最小、可解释、可回滚变更；不改宿主全局配置、不动无关对象。
4. 同一假设最多有界尝试；第二次失败必须携带新事实或升级根因，不允许盲启循环。
5. 修复后必须晚于修复动作重新取得当前入口/协议证据，不能引用历史 `access_validation` 代替本轮结果。

## 5. 交付

成功时更新轻量运行态恢复记录：初始不可用观测、根因或最小假设、修复动作、范围、回滚点、当前实例身份、当前真实入口访问和 `access_validation`。失败时保留失败事实、已尝试动作、不可修复边界和唯一解除条件。本方法不生成漏洞结论，也不代替 `onboarding` 判断 `ready_for_research`。
