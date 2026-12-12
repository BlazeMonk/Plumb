---
title: "实验环境修复输入与兼容边界"
doc_class: "methodology"
owner: "env_doctor"
must_read: true
source: {kind: "manual+incident", ref: "predeploy environment handoff and ops water-level contract", at: "2026-11-01"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:C"}
    - {kind: "stage", match: "eq:platform_ops"}
  not_applies: []
  prerequisites:
    - "收到 ops 水位问题，或 predeploy_planner 已给出 selected_machine_ref 和选定 carrier"
    - "runner.tool_whitelist 覆盖同 issue 的诊断与修复"
  stop_conditions:
    - "连接或授权不可控 -> manual_intervention_required"
    - "动作超出白名单或影响系统核心对象 -> 禁止执行"
    - "同一根因修复后仍失败 -> blocked＋精确残差"
  neighbor_boundary: "predeploy_planner=选机器和载体｜env_doctor=修实验机器与隔离承载｜deployment_engineer=在载体内安装和启动产品｜onboarding=功能验收"
---

## 1. 输入分母

只处理两类输入：

1. `ops_fleet_engineer` 报告中的连接、认证、CPU、内存、Swap、磁盘、inode、指标缺失和实验服务异常。
2. `predeploy_planner` 在 `recipe.json.isolation_blueprint` 中指定的 selected_machine_ref、carrier、primary/fallback base OS 和 capability gaps。

环境兼容工单不做产品研究、产品安装、产品依赖修复、产品 HTTP 探测或功能验收。凡是属于 `deployment_engineer` 的待办，只能写入 `open_items`，不得代替执行。

## 2. 环境兼容最小目标

`lab:environment:compatibility` 的收口标准是选定机器能承载选定隔离载体，而不是服务器同时具备 Docker 和 QEMU。

| 选定 carrier | 必查能力 |
|---|---|
| container | Docker 或 Podman 已可用；引擎可由系统服务或计划内等价机制托管；能创建并清理一次性容器；容器可用基础命令和包管理器；宿主资源满足蓝图 |
| qemu_vm / isolated_rootfs | `qemu-system-*` 与 `qemu-img` 可用，架构与蓝图一致；蓝图 guest/rootfs 可启动或可由计划内入口驱动；无 KVM 时记录 TCG 替代；宿主资源满足蓝图 |
| dedicated_vm | 目标 VM 能登录、系统架构正确、计划内服务管理入口可用 |

未选载体不需要检查。例如计划选择 Docker 时，QEMU 缺席不是缺口，也不是阻塞。

两轮载体 smoke test 通过后立即收口并记录 `compatible`。不因历史镜像标签、旧容器、产品 `usage.txt`、官方矩阵检索失败或既有产品形态扩大取证；这些只写入 `open_items` 并移交给 `deployment_engineer`。
