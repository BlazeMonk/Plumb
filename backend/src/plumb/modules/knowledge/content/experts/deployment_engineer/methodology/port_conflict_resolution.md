---
title: "端口占用归因与复用"
doc_class: "methodology"
owner: "deployment_engineer"
must_read: false
source: {kind: "manual+incident", ref: "authorized deployment port incidents", at: "2026-11-04"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S3"}
    - {kind: "stage", match: "eq:S4"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
  prerequisites:
    - "目标载体已进入部署阶段，可在正确网络命名空间内执行只读观测"
  stop_conditions:
    - "监听无法归属且越界处理才能继续 -> blocked"
    - "同目标唯一逻辑栈修复重复失败且无新事实 -> partial/blocked"
  neighbor_boundary: "deployment_engineer=监听归因、唯一栈复用、公开端口映射与隔离网络修复；不动无关宿主服务"
evidence_required:
  - "listener_attribution"
  - "target_product_identity"
  - "port_class"
  - "host_port_binding_receipt"
  - "actual_entry"
  - "access_validation"
  - "reuse_or_remap_decision"
validity: {as_of: "2026-11-04", review_by: "2027-05-01"}
---

## 正文

## 1. 原则

端口占用不是固定的部署门，也不是服务可用证据。先在正确网络命名空间只读取证，再决定等待、复用、修复、改宿主映射或停止。宿主监听、Docker proxy、反向代理、TIME_WAIT 均不能证明目标健康。

## 2. 归因

1. 读取实例元数据：network、instance ID、image tag、挂载、entrypoint/cmd、映射和资源状态。
2. 在实例网络命名空间中的 `LISTEN` 记录协议、绑定地址、PID、UID、cmdline、socket inode；宿主端口另在宿主层读取。
3. 用材料路径、镜像、进程身份、配置、版本探针或产品响应交叉确认；端口或名称相同不等于同一目标。
4. 对每个端口标记 `public|internal|unknown`。public 是官方发布入口；internal 是 appserver、renderer、数据库、缓存、内部管理面等组件端口。
5. 复用前至少证明公开入口有目标产品语义；需要身份时优先复用或完成一次真实身份验证。额外功能探针仅用于入口语义不足或排障。

## 3. 处理

| 归因 | 处理 |
|---|---|
| 同目标且真实健康 | 复用唯一实例，保留实际入口和访问验收证据；额外功能探针仅在语义不足时执行 |
| 同目标但不健康 | 在同一逻辑栈内修复；禁止并行创建第二套目标 |
| 非目标占用公开宿主端口 | 不动该对象；为本实例改选空闲宿主端口并留存映射 |
| 目标自身 internal 组件 | 不视为异常，继续校验产品链路；不得映射或杀掉该组件 |
| 隔离网络内 internal 端口 bind 失败 | 先查该栈内残留进程、重复实例和状态污染 |
| 未归属 | 只登记，不启动、停止、删除或迁移 |

## 4. 修正边界

- 只允许修改本目标隔离实例及其发布地址；不修改宿主全局防火墙、路由、sysctl 或无关服务。
- 公开容器/guest 端口保持官方配置；宿主端口可替换。
- 绝对 Host/Base URL、重定向目标依赖替换后的宿主端口时，仅按官方配置修正该实例。
- 官方说明需要多个 public entry 时逐条映射，其余内部/管理端口不发布。
- 修复后从载体内部到授权宿主地址逐跳复验，并重跑受影响 `configure/start/verify` 段。
