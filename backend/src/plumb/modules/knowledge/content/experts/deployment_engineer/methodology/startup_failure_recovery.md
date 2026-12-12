---
title: "启动失败恢复循环"
doc_class: "methodology"
owner: "deployment_engineer"
must_read: false
source: {kind: "incident", ref: "generalized deployment startup incidents", at: "2026-11-02"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S3"}
    - {kind: "stage", match: "eq:S4"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
  prerequisites:
    - "失败现场、stage log、服务状态和产品日志可采集"
  stop_conditions:
    - "官方安装输入、制品、替代载体或物理前提不可恢复 -> blocked"
    - "同一证据化假设两轮失败且无新事实 -> partial/blocked"
  neighbor_boundary: "deployment_engineer=启动失败取证、缺件修复、生命周期恢复与完整复跑；部署期不转交其他专家"
evidence_required:
  - "first_fatal_signal"
  - "failure_family"
  - "repair_hypothesis"
  - "reversible_change_ref"
  - "expected_success_signal"
  - "rerun_stage_log_ref"
  - "residual_deviation_or_exclusion"
validity: {as_of: "2026-11-02", review_by: "2027-05-01"}
---

## 正文


## 取证

- 启动脚本或容器输出只有 `ContainerException`、`Exception Building xx`、`Error during startup` 这类宽泛 wrapper 错误时，wrapper 字符串不是根因。先用 launcher/`--help` 或脚本源码找到 verbose、stack trace、database/container/installer log level 等官方可用的诊断开关；用有界窗口复跑一次失败阶段，抽取第一个真实 fatal、异常类型和上下游组件。不得在未看到内部 fatal 前盲目换依赖版本、加大资源或重建第二次。

- 生命周期动作失败后，先固定失败实例，再谈修复或重建。至少保全载体/实例身份、镜像版本、启动时间与结束时间、退出码、OOM/异常状态、Entrypoint/Cmd、环境变量中的非敏感事实、挂载与网络、原始 stdout/stderr、实际输入配置包成员清单和当前阶段。没有底层 root 证据前，不得删除该失败实例；确需清理覆盖，必须先保存原始证据引用和可回溯身份。

- 预期日志路径不存在只表示该假设路径不适配，不表示无日志、失败原因未记录或实例已被清理。回到启动链做路径发现：从 launcher 脚本、实际 cwd、异常捕获、日志重定向、配置中的日志键、挂载点和载体可写层变化推导候选；容器用 `diff`/可写层变化辅助定位，VM/物理载体用进程打开文件、新近修改文件和 service/journal 证据。一次路径读取失败后不得继续猜多个产品固定路径；应建立“实际 launcher → 实际输出位置”的通用证据链。导出合并文件系统仅作必要时兜底，且不能替代挂载卷内容；敏感配置与凭据只记录字段语义和证据引用，不落入诊断日志。

- 依赖就绪必须按实际消费者和本次动作分层验证：依赖服务存活/可达、产品所在网络通过实际 DNS 或 host 可连接、官方 bootstrap/installer 实际消费的连接身份认证有效、schema/初始数据/权限由当前动作符合官方语义创建或迁移完成。`ping`、TCP 端口、服务控制工具成功或 runtime 身份可用不能互为替代，更不能证明 installer/bootstrap 身份闭合；必须从实际配置输入、消费者连接日志和官方回执三者中取得相容证据。

每轮失败在既有产物中维护最小状态模型：`instance_ref`、`phase`、`last_confirmed_step`、`first_unresolved_failure`、`evidence_refs`、`hypothesis`、`next_discriminating_check`、`retry_basis`。`next_discriminating_check` 必须能区分两个具体假设（例如输入未被消费与身份权限不足），不能是无差异重启。禁止在污染态上连续叠加变更。

## 失败族

- **运行时不兼容**：segfault、illegal instruction、语法/特性错误、glibc/JRE/Python ABI 不匹配时，读取 `runtime_compatibility`；先对账制品、官方 runtime 与基础镜像，优先官方内嵌环境，再按兼容矩阵换镜像/sidecar，禁止包名代际猜测或修补产品源码。
- **安装器内部流**：解包无产物、依赖半安装、silent 参数失败。读取官方 help/日志，验证包状态后限制性重试一次。
- **身份/权限**：拒绝 root、permission denied、服务账号缺失。按官方用户重建并修正目录属主；禁止 chmod 777。
- **网络/命名**：hostname、DNS、本地依赖或管理地址失败。在单目标隔离上下文修复 hosts/DNS/绑定并实测解析。
- **服务生命周期**：无 systemd/SCM、服务命令不返回、父级重启循环。选择官方 launcher、可返回交互入口或证据化载体；禁止同步等待前台守护到永远。
- **端口/时序**：bind conflict、TIME_WAIT、映射错到安装器端口。先实例内归因真实 LISTEN，再选择等待、修正映射或隔离网络。
- **状态残留**：stale PID/lock、半完成迁移、旧数据。先官方恢复；仅实验环境且有 pristine 恢复点时重建自身状态。
- **内部依赖**：依赖 ready 与产品初始化未完成分开处理；先官方迁移/建库，再启动目标。
- **JVM 描述符表资源约束**：JVM/Jython/native launcher 出现 `unable to allocate file descriptor table`、fd-table 附近 OOM、或初始化器在内存尚有富余时 Abort，先核对载体 `ulimit -n` 与 JVM 代的 fd 表分配语义；把 nofile 修正到官方要求或数千量级的有限值（如 4096–8192），再复跑同一启动段。禁止把该信号直接归因于宿主内存不足、盲目加内存或无限调高 fd 上限。
- **模块化运行时依赖链**：OSGi/Spring-DM/插件容器出现 `ServiceUnavailableException`、context waiting、`STARTING` 卡住时，消费方服务缺失只是症状；先定位提供方及其启动/迁移/配置状态，再用官方初始化或容器管理工具补齐，禁止只围绕迟迟不出现的消费方重启。
- **许可门控**：installer、launcher 或日志给出 license/entitlement fatal 时，先读取 `license_gate_recovery`，按 license_gate_recovery 顺序尝试官方输入、本地状态恢复、hook 或制品副本 patch，并复验被阻断能力。
- **已运行但不可用**：载体 Up、宿主映射或反代存在但目标 reset/refused/timeout。按 started_unavailable_recovery 分层归因，不把容器 Up、exit 0 或端口监听当成功。

## 修复循环

```text
capture → classify → minimal repair → rerun → record
```

修复假设必须可证伪，记录变更、原因、预期成功信号和回滚点。修复只在授权机器的载体工具或单目标隔离实例内；除选定载体工具外，不修改宿主全局包、内核、防火墙或既有服务。修复后至少复测启动、真实入口和被阻断的登录/功能能力；仅当失败源自安装或配置变更时复跑受影响阶段。

## 模块化运行时依赖链

当产品使用 OSGi、Spring-DM、Plugin/Feature container、composition root 或其他延迟装配机制时，按以下顺序收口一轮：

1. 从首个 fatal 提取等待的 provider/filter、超时 bundle 和生命周期状态；不要把消费方异常直接当成根因。
2. 核对提供方前置条件：官方配置文件、schema/migration 状态、feature/container 注册记录、身份/凭据、必需外部进程和官方启动顺序。
3. 优先执行官方初始化、迁移、容器管理 CLI 或产品管理 API；需要直接改状态时必须有备份、目标记录、范式说明、复验命令和回滚点，不得用单字段 patch 冒充完整初始化。
3a. 手写配置或数据插入只允许作为诊断或受控重建的输入；插入成功不能等价于 provider 初始化完成，必须由 provider 侧产品机制重新加载并注册服务，或由官方工具回执证明。
4. 每次恢复等待使用产品日志中可见的进度信号；同一生命周期信号和无新增日志连续两轮未变化时，回到提供方前置条件归因，禁止继续无差别 sleep/restart。
5. 成功信号至少包括产品原生 lifecycle/config 状态和真实访问；把具体修复条件、证据 ID 与仍需上升为通用知识的结论写入交付，不在产品运行态修复中定制跨产品规则。

## 收口

`ContainerException`、`DBInstallError`、schema install failure、provider unavailable、初始化反复失败或 launcher fatal 属于当前栈的未完成信号。部分入口返回 200、登录成功或管理面临时可用，都不能把这些 fatal 改成 ready；部署结论必须如实保持未完成：`installation_completed`、`login_verified` 和 `pages_after_login_accessible` 不能为 true。真正的 ready 需要在修复后完整复跑受影响的初始化/启动阶段，最后一份生命周期日志或产品原生状态没有该 fatal，并复测所有 launcher 声明入口。

blocked 前必须完成失败族分类、最小修复尝试、替代启动方式对账，并将未能恢复的 license/entitlement、依赖、身份、网络、状态或物理缺口写入解除条件。残留偏差写入 `open_items`，不得当作产品原生可用行为。
