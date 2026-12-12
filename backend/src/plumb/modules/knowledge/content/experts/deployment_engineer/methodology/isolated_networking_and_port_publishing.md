---
title: "隔离网络与公开端口发布"
doc_class: "methodology"
owner: "deployment_engineer"
must_read: false
source: {kind: "incident", ref: "container multi-component products and host-loopback conflicts", at: "2026-11-04"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S3"}
    - {kind: "stage", match: "eq:S4"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
  prerequisites:
    - "已选定 container 或 qemu_vm，并可读取产品配置、launcher 或运行日志"
  stop_conditions:
    - "无法创建隔离网络且无可用隔离载体 -> blocked"
    - "公开入口无法与内部真实服务形成可复核链路 -> partial/blocked"
  neighbor_boundary: "deployment_engineer=网络作用域、公开端口映射、内外链路验证与恢复；predeploy 只提供初始形态，receive 后由本专家闭环"
evidence_required:
  - "network_scope_ref"
  - "public_entry_map"
  - "client_origin_or_scope"
  - "internal_listener_map"
  - "host_port_binding_receipt"
  - "end_to_end_probe_receipt"
  - "verifier_limitation_receipt"
validity: {as_of: "2026-11-04", review_by: "2027-05-01"}
---

## 正文

## 1. 网络作用域

Docker 目标默认使用专有 bridge network；QEMU 使用隔离 guest 网络。产品自带的数据库、缓存、队列、渲染器、反向代理等组件放在同一专有网络内，不进入宿主 OS。

`host` network 只作为官方形态无法隔离时的证据化 fallback。选择它时记录原因、宿主端口影响和回滚方案。

## 2. 端口分类

启动前把端口分为三类，并为每条记录 `protocol/address/port/purpose/exposure/evidence_ref`：

| 分类 | 示例 | 处理 |
|---|---|---|
| public entry | 官方 Web、WSS、API 前端、产品反向代理 | 发布到授权宿主地址和空闲端口 |
| internal component | appserver、renderer、数据库、缓存、内部管理面 | 只留在隔离网络内，不映射到宿主 |
| unknown | 归因不清 | 不修改、不发布，先只读取证 |

禁止 `-P`、`--network host` 或“所有组件端口全映射”这类无差别发布。内部组件端口被正常监听不是故障；只有官方公开链路依赖它时才作为排障对象。

## 3. 映射规则

1. 公开入口的容器/guest 端口可以与宿主端口不同；优先固定产品内部端口，宿主侧选择空闲端口。
2. 宿主冲突先归因。非目标服务占用时保留该服务，改选本实例宿主端口；目标旧实例健康则复用，不健康则修复唯一逻辑栈；未知对象不动。
3. 研究环境选择可信 lab route 时必须先取得实际 bind/listen、发布映射和授权访问来源三类证据；`127.0.0.1` 不是默认假设。需要远程访问时只按 TaskPack 授权地址开放。公网入口映射失败时先区分“本实例映射不可达”和“只缺公网暴露/上游网络策略”。
4. 若产品生成绝对外链且 Host/Base URL 依赖宿主端口，仅按官方配置修正该实例的外部地址，并复验重定向。
5. Docker 采用 `--network <target-net> -p <authorized-host>:<free-host-port>:<container-public-port>`；QEMU 采用一条 hostfwd 转发公开端口。内部/管理端口不额外转发。

## 4. 逐跳验证

先内部后外部，任何一跳失败都停在第一失真点：

```text
carrier lifecycle → public listener in carrier → proxy upstream → published host endpoint → product health/function
```

1. 在目标网络命名空间内确认公开 listener 进程、绑定地址、PID/身份。
2. 直接访问反代 upstream 或应用后端，得到产品语义响应；不能把“upstream missing/Is appserver running”类 500 归因成宿主端口冲突。
3. 通过宿主发布端口访问，确认映射到达同一实例。
4. 调用健康接口或一条核心功能，证明后端真实处理。
5. 稳定窗口内无重启循环、依赖崩溃循环或新增 fatal。

### 4.1 地址先验与 loopback 禁兜底

入口验收不能从 `127.0.0.1` 或 `localhost` 出发猜测服务状态，必须先固定实际地址：

```text
listener namespace → bind address(0.0.0.0/::、loopback、容器 IP、主机私网 IP、域名) → published host address → authorized client origin
```

1. 先在同一 namespace 或宿主上读取 listener/published 映射，确定地址和 PID/身份。
2. 从与该地址匹配的授权 origin 发起探测；`127.0.0.1` 只有在实际 bind/listen 或发布映射中存在时才可作为探测地址。
3. loopback 连接被拒绝但产品监听在私网 IP、容器 IP、published 地址或域名时，结论是 `binding_mismatch` 或 `probe_address_wrong`，不是 `service_not_running`。
4. 若候选地址结果冲突，用 `ss/netstat/lsof`、Docker/ QEMU 映射、产品日志中的实际 URL 和响应证据仲裁唯一事实；禁止让后发生的 loopback 失败覆盖已经取得的同实例语义成功证据。
5. 交付 `entry_contract` 时记录实际探测地址、network namespace 和 client origin kind；不得只用 `127.0.0.1` 作为验收地址。

`plumb_lab_verify` 仍按记录的 readiness 执行。若固定验证器不支持 bridge/mapped/NAT/namespace，返回 `probe_path_unsupported` 时不得写成产品失败；用载体原生等价证据补齐链路，并记录 `verifier_limitation=probe_path_unsupported`。交付记录必须给出实际可访问地址和内部端口表。

## 5. 失真处置

| 现象 | 直接结论 | 处置 |
|---|---|---|
| 端口通但 proxy 返回 upstream/502/500 | 外部占位，产品未 ready | 按 started_unavailable 查上游进程与日志 |
| 容器内无 public listener | 生命周期或配置失败 | 修复 launcher、入口或初始化 |
| public listener 正常，授权 same-host/lab 来源可访问，公网地址不可达 | 授权运行研究已可达，仅存在 public entry gap | 记录 `public_entry_blocked` / `external_initialization_gap`；非任务明确要求时不开放公网、不阻塞部署收口 |
| public listener 正常，宿主不可达 | 映射/绑定失配 | 修正本实例发布地址或宿主端口 |
| listener 绑在私网/容器/域名地址，`127.0.0.1` 被拒绝 | 探测地址与 bind/映射不匹配 | 按实际 bind/published 地址与授权 origin 复验；不得升级为服务未启动 |
| internal 组件监听正常 | 不是冲突 | 继续验证服务链路 |
| 隔离网络内 internal 组件自身 bind 失败 | 残留重复或配置污染 | 清理唯一逻辑栈内旧进程，不新建副本 |
