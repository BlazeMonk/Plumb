---
title: "内部依赖就绪恢复"
doc_class: "methodology"
owner: "deployment_engineer"
must_read: false
source: {kind: "manual", ref: "internal dependency readiness incidents", at: "2026-11-02"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S3"}
    - {kind: "stage", match: "eq:S4"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
  prerequisites:
    - "载体运行，但数据库、缓存、队列、身份或文件服务阻塞服务可用性"
  stop_conditions:
    - "修复需触碰非本任务对象或宿主全局状态 -> blocked"
    - "同一最小修复两轮失败且无新事实 -> blocked"
  neighbor_boundary: "deployment_engineer=载体、内部依赖、产品初始化和目标服务恢复；不转交其他专家"
evidence_required:
  - "dependency_identity"
  - "first_fatal_signal"
  - "effective_identity"
  - "dependency_readiness_probe"
  - "target_service_probe"
  - "full_rerun_ref"
validity: {as_of: "2026-11-02", review_by: "2027-05-01"}
---

## 正文


## 四层判定

已运行但不可用时，区分四层并分别诊断：载体是否运行、内部依赖是否语义 ready、目标服务是否监听并响应、外部授权路径是否指向目标。四层缺口均在本单位内修复，并复测被阻断的入口/依赖能力。

## 归因证据

读取产品 launcher、service 定义、配置和日志，为每个依赖记录组件名/版本、启动用户、数据目录、socket/端口、预期就绪方式、首个 fatal 和实际探针。禁止把“依赖启动失败”作为根因；必须有组件身份、失败族和证据 ID。

数据库不能只用 TCP 判 ready，需验证产品实际连接、默认库和认证；缓存/队列需执行相应操作；身份/文件服务需验证产品实际身份模型或访问路径。

## 修复族

- **状态残留**：stale PID/lock/socket 只在目标实例 namespace 内归档后清理；核验 PID 不存在、未被当前依赖复用，且无真实监听。不确定或活跃 lock 不删除，走官方 recovery。
- **身份/权限**：拒绝 root、permission denied、目录 UID/GID 不匹配时，按官方定义修正实例内服务用户和属主；禁止 chmod 777。
- **配置/资源/版本**：按模板修正配置；OOM、只读挂载、inode/磁盘不足时调整实例或证据化基础载体；库/ABI 不匹配时优先产品内嵌 runtime或兼容镜像，禁止符号链接伪装。
- **legacy 引擎按物理内存误配**：老版本数据库/缓存引擎在容器内可能按宿主物理内存而不是 cgroup 逻辑预算来计算连接池、哈希表、tmp table 或缓冲区，首次初始化时表现为远超预算的 RSS/virtual memory 后 OOM。这类 OOM 先按当前逻辑栈预算设置官方支持的保守启动参数或配置文件（如关闭 performance_schema、限制 connections、buffer pool、tmp/cache/open table 等资源相关参数），然后重跑初始化并记录 RSS 增长曲线；不得反复给容器加大内存或直接跳出兼容版本线。
- **初始化被打断**：连接提示库/schema/租户不存在、迁移停留或父级在目标监听前周期重启时，暂停打断性 supervisor，执行官方初始化/迁移，再恢复完整生命周期。
- **半初始化**：优先官方恢复入口；仅实验环境且有 pristine 恢复点时重建自身状态。

## stale socket/lock 精则

1. 读取、校验、归档、删除都必须发生在目标实例 namespace；宿主同名路径不是证据。
2. lock 指向不存在 PID 且无 real listener 时，仅移除该依赖自己的 lock/socket，保留数据目录和日志。
3. PID 存在但命令行、数据目录或监听不属于当前依赖时，判 stale 并留证；证据写入失败不得删除。
4. 清理后不新起第二套依赖，也给官方 supervisor 一次有界恢复窗口；确无自动重试时只执行一次该依赖官方 start/recovery。不得用重启整个载体替代根因修复。
5. 只有依赖仍不可恢复、数据目录证明半损坏且存在 pristine 恢复点时，才重建。

## 交付

每个依赖记录身份、修复动作、官方语义 ready 证据和目标服务连接结果。依赖 ready 后按产品语义重启目标并复测实际入口/功能；仅在目标服务可真实使用后才可 `achieved`。
