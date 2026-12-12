---
title: "隔离载体基础前提恢复流程"
doc_class: "methodology"
owner: "env_doctor"
must_read: true
source: {kind: "manual+incident", ref: "通用实验环境修复规程;载体级前提/产品级依赖边界", at: "2026-11-01"}
constraints:
  applies_to:
    - {kind: "stage", match: "eq:platform_ops"}
    - {kind: "expert_class", match: "eq:C"}
  not_applies: []
  prerequisites:
    - "predeploy_planner 已选定机器和 carrier"
    - "deployment_engineer 提供 root fatal 原文，证明缺失的是通用载体前提，而不是产品自带组件"
  stop_conditions:
    - "根因落在产品文件、产品配置、产品数据或产品启动语义"
    - "修复需要越出选定 carrier 或任务授权"
    - "同一最小动作两轮未恢复且无新证据"
  neighbor_boundary: "env_doctor=机器与载体能力 | deployment_engineer=产品安装、产品自带依赖、实际服务身份、目标服务恢复和验收 | predeploy_planner=更换机器/载体/系统蓝图"
evidence_required:
  - "root_fatal_excerpt"
  - "base_capability_identity"
  - "before_after"
  - "carrier_smoke_rounds"
  - "environment_record"
---

## 正文

## 1. 责任边界

不能把“产品启动失败”变成环境修复工单。先读 root fatal，再分类：

- **本专家修复**：通用 OS 工具或库、locale/collation、内核与 namespace 能力、安全上下文、包管理、服务管理入口、QEMU/容器运行工具等载体前提。
- **退回 deployment_engineer**：产品自带数据库、缓存、队列、文件/身份服务，以及这些组件的配置、数据、权限、锁、启动身份、进程和最终健康。
- **回 predeploy_planner**：根因证明选错 OS、架构、guest 或 carrier，或能力无法在当前蓝图中满足。

边界不确定时只做只读取证，不改 carrier、产品文件或服务。

## 2. 诊断顺序

1. 记录 root fatal 原文、调用路径、期望能力和实例引用。
2. 只读检查目标载体里的相应工具、库版本、locale、内核参数或安全上下文。
3. 确认缺失能力被安装器、launcher、兼容矩阵或官方文档要求，不凭猜测补装。
4. 记录操作前后版本、路径、状态、CPU 架构和可用命令。
5. 做一次最小、可回滚、只作用于选定载体的准备动作。

## 3. 常见修复族

| 现象 | 先检查 | 最小动作 |
|---|---|---|
| 系统工具缺失 | launcher 调用名、bin 路径、官方支持证据 | 在同一 carrier 内安装该必备工具；不改宿主全局包 |
| locale/collation 无效 | 需求值、可用值、官方文档 | 在同一 carrier 内准备官方要求的 locale；不改产品配置 |
| 运行库或内核能力缺失 | 版本矩阵、镜像来源、可加载能力 | 换证据化镜像/guest，或在限定载体内修复可回滚能力 |
| 包管理不可达 | 配置源、网络边界、只读性 | 修实验载体源或改用官方可验证镜像来源 |
| 生命周期工具无效 | 服务管理器、init 脚本入口 | 只修选定载体的服务管理能力，不改宿主 service |

## 4. 修复后交回

1. 用同一工具至少两轮 smoke test 证明载体能力稳定。
2. `plumb_environment_record(stage="compatible")` 成功后按失败根因交接：`probe_path_unsupported`、产品服务启动、内部依赖、首次初始化、实际服务身份或功能未就绪均写入 `open_items`，`next_expert="deployment_engineer"`；只有证据要求更换机器/载体/系统蓝图才写 `predeploy_planner`。
3. 不启动产品、不做产品 HTTP 或数据库验收、不把服务状态写成环境结论。
4. 交付 root fatal、能力判定、动作、after、rollback 和证据 ID。
