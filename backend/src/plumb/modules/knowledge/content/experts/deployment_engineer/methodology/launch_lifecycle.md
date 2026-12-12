---
title: "启动生命周期与有界等待"
doc_class: "methodology"
owner: "deployment_engineer"
must_read: false
source: {kind: "manual+incident", ref: "bounded startup acceptance", at: "2026-11-06"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:deployment_engineer"}
  prerequisites:
    - "目标 launcher 或初始化要求可观测"
  evidence_required: ["launch_mode", "start_receipt", "first_response", "rerun_result"]
validity: {as_of: "2026-11-05", review_by: "2027-05-01"}
---

## 启动要求

产品必须运行在 Docker/QEMU 隔离载体中。从官方 launcher、help、安装器输出或服务脚本确定启动语义；不要通过 `sleep`、detached shell、宿主 SSH 或手工前台进程制造可用状态。

目标自带 JRE、Python、native runtime 时优先使用安装包/镜像自带 wrapper；只在启动失败时用日志和解释器输出反推 ABI 缺失，不要在正常成功后反推完整依赖树。

## 初始化

首次启动可能出现建库、迁移、租户、首启向导未完成，端口尚未开放。遇到这类情况执行产品要求的初始化流程；同一初始化过程不应被父级反复打断。

## 官方初始化的进程所有权

- 先识别 launcher 是 one-shot installer、wrapper、daemon、monitor 还是复合流程。有限 one-shot 初始化可以前台执行，但调用预算必须覆盖官方预期执行窗口和最小收尾余量；超过单次调用预算时，只能使用宿主已支持、可追踪、可取消、可恢复的产品生命周期机制，或继续等待/续接已归属的官方初始化。普通 detached shell 不自动构成独立 lifecycle ownership；能力不可用时记录执行能力缺口。
- 分离 process ownership 和 bounded probe：启动或初始化命令记录 owner/PID/日志路径；后续状态检查使用有界短探针读取增量日志、状态和初始化产物。探针越时只说明当前观测通道失败，不代表产品初始化失败。
- 已归属且处于官方初始化窗口内的 owner 应继续观察或按官方路径续接；未 ready 不等于必须停止。只有确认失败、超出阶段预算且失去进展、或确需重建时，才执行官方取消、恢复或清理。工具调用超时杀死了初始化过程时，不得把它当产品根因；先确认 initializer 是否仍在运行，按官方幂等/恢复语义处理。
- 初始化窗口上的 `STARTING`、`NOT_CONFIGURED`、schema/migration still running 等状态必须继续按官方阶段归因。端口开放或其中一个 HTTP 端点认证成功，不能证明初始化 closed。

## 启动/重跑前唯一 runtime owner

任何 install、rerun、restart 或 recovery 前必须只读清点同一逻辑载体内的产品主进程、wrapper、守护形态、pidfile/service unit 和声明端口监听 owner：

1. 同一目标且真实健康：复用唯一实例，记录归属证据，不创建第二套 runtime，也不重新触发会改写状态的主初始化。
2. 同一目标但不健康：先界定当前阶段。已归属且还处于官方初始化窗口时继续观察或按官方路径续接；确认失败需要重启或确需重建时，才用产品-authored lifecycle 停止或清理现有实例，并等待进程和声明端口释放。
3. 非目标或未知 owner：不改对象；登记归属缺口，并按 port_conflict_resolution 决策复用、更换本实例地址或 blocked。
4. 启动前必须能解释 `runtime_owner_decision=reuse|clean_then_start|blocked`。无法归属、未通过官方 lifecycle 清理或端口仍被同目标占用时，禁止启动；不得让两个同目标 runtime 共享同一 instance/config 目录。

## 生命周期硬约束

- 启动、停止和状态查询必须可复用。可能阻塞的启动命令需要明确的官方执行窗口。有限 one-shot 命令获得的调用预算必须覆盖该官方窗口和最小收尾余量；产品自身 `--timeout` 不能替代宿主/tooling 的调用预算。无法覆盖时，不得用短硬超时执行再误判产品失败，应改用宿主支持的异步/daemon 机制，或先记录执行能力缺口。
- 状态探针始终使用短超时：这不是初始化总预算，也不能因为探针越时自动杀官方生命周期。
- 记录载体/进程 PID、退出码、首次 fatal 日志和入口轮询窗口；禁止把前台守护进程当成部署过程一直等待。
- Docker 优先通过容器的生命周期命令和日志观测；QEMU 启动前记录 KVM/TCG 状态。
- 无 KVM 或只能 TCG 时，不要沿用通用等待窗口；15–20 分钟只是默认观察预算。预算结束时按官方阶段、进程/日志进展和初始化产物归因：无进展且超出阶段预算才进入停止/恢复分支，而不是把时间耗尽本身当失败。
- 没有官方安装要求，不修改 kernel、rootfs、引导参数或产品二进制来制造“看似已启动”。

## 有界等待

等待必须是读日志和状态产物的动态检查，不是固定 `for N; sleep 2` 循环。出现容器/初始化/建库/迁移 fatal 时立即进入修复归因；短时间无新增日志不是卡死或清理依据，继续读取状态、初始化产物、进程 owner，并结合官方阶段预算判断。禁止已知 fatal 后继续跑到最长等待窗口。
每次状态查询必须自身有界：把 `docker logs`、`docker exec`、协议探针、DB 探针和 curl 等动作包进显式短超时（例如 `timeout 5-15s`、`curl --max-time`、官方 ready 参数），不要把 `sleep` 和多个探针串进一个可长期挂起的远端命令。这些短超时不能视作唯一执行边界；宿主级有界超时必须继续覆盖命令回收，避免产品脚本异常时占满更长 runner 窗口。探针越时只是“当前探测失败”，应记录 stale/hung 观测，不得据此直接杀初始化，也不得继续用等待替代归因。

无明确启动窗口时，300 秒是默认观察预算，不是成功/失败判据。无预期账号时不要过早写 blocked，可以先完成建号/初始化:

1. 启动命令返回或保持生命周期可管理；
2. 有一次真实产品语义响应；
3. 按产品访问契约验证：需要身份则完成一次认证；无身份概念或匿名协议服务通过一条协议级真实操作证明使用能力。

如果一次初始 5xx、401、405 或连接拒绝来自仍在初始化的窗口，可在启动窗口内等待并复测；产品初始化完成后仍失败才进入故障分支。

## 记录

只保留 `launch_mode`、启动命令/入口、第一次有效响应、修正动作和复测结果。无需录入多次连续探测、进程树、内部依赖链或完整稳定性窗口，除非这些正是当前故障点。
