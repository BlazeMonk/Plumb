---
title: "实验机器运行异常诊断与修复矩阵"
doc_class: "technique"
owner: "env_doctor"
must_read: true
source: {kind: "manual", ref: "ops_fleet_engineer 与 predeploy_planner 契约", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:C"}
    - {kind: "stage", match: "eq:platform_ops"}
  prerequisites:
    - "ops 水位问题或 predeploy 选定载体缺口已解析"
    - "runner.tool_whitelist 授权同 issue 诊断与白名单修复"
    - "before 指标和回滚计划已保存"
  falsify_by: "issue 不在输入分母、根因对象无法归属、动作影响系统核心对象、需要带外控制面无凭据、或同机已有更高优先级修复"
  failure_modes:
    - "未证因直接重启或杀进程"
    - "使用 pkill -f 或删除未知文件"
    - "用退出码包装复测读数"
    - "before/after、主机或指标混用"
---

## 正文

### 1. 通用决策

执行前记录 `action_id,issue_id,machine_id,target_object,diagnosis,action,rollback,before_value,expected_after_state`。顺序：重复 before -> 定根因 -> 确认归属 -> 选白名单动作 -> 保存回滚 -> 执行一次 -> 同机同指标复测 -> 压力类 60 秒后第二轮。

同一对象不得连续演练多种修复。动作失败且无新根因证据时写 `partial` 或转交，不得乱换配置、重启或删除对象。

### 2. 连接与认证

| 异常 | 证据 | 动作 | 边界 |
|---|---|---|---|
| unreachable | 端口、SSH/WinRM 握手、错误原文、路径摘要 | 修复连接引用或精确实验服务 | 无带外控制面不重启整机 |
| auth | 用户、凭据引用、认证错误原文 | 修正凭据引用和密钥权限 | 不关防火墙、SELinux/AppArmor、2FA |
| 实验服务异常 | 服务、日志、监听端口 | 重启精确实验服务 | 系统服务不重启 |

修复后连续两轮登录或连接成功；认证失败不得解释为资源过高。

### 3. 隔离能力

| 缺口 | 动作与复测 |
|---|---|
| `isolation_tool_missing` | 只补选定 carrier：container 用 Docker/Podman，QEMU/rootfs 用 qemu-system/qemu-img；安装后记版本、架构、回滚并两轮 smoke test |
| QEMU/KVM | 有 KVM 用 KVM，无 KVM 用 TCG；不改内核参数或系统核心配置 |
| Container runtime | 用配置内包管理器安装；复测服务状态、存储驱动、隔离网络和两轮 run smoke test |
| `base_os_incompatible` | 按 primary/声明 fallback 准备 guest/rootfs；不改宿主或默认替代系统 |
| 旧包依赖 | 在兼容 guest 内安装依赖；不在宿主伪造系统组件 |

`lab:environment:prerequisite` 只返回固定观察和缺口；读数回执不算安装。完整环境准备授权后才可执行本表安装和复测；无法安全补齐时保留证据并写 `manual_intervention_required` 或回传 predeploy 改选 fallback。

环境兼容复测只判选定承载能力。计划选择 Docker 时不检查 QEMU；计划选择 QEMU 时 Docker 缺席不是缺口。产品未安装、服务未生成、端口未监听、HTTP 未验证，以及上游回执 `probe_path_unsupported`，都是 `deployment_engineer` 的下游工作；由部署专家完成载体原生归因、实际服务身份校准和健康验证，不得把 deployment 送回原路径循环验证，也不得让 env_doctor 长期 blocked。

复测六项 compatibility 时，`aspect` 和 `requirement` 必须逐字来自原计划；只更新 `observed`、`status`、`evidence_ids`。不要翻译、重写或合并。若原 requirement 描述的是产品安装/服务启动，本专家只报告实际承载事实并请求 `predeploy_planner` 修订计划，不伪造环境结论。修复和两轮 smoke test 通过后必须落 `plumb_environment_record(stage="compatible")`。

### 4. CPU / 内存 / Swap

| 异常 | 证据 | 动作 |
|---|---|---|
| CPU 压力 | 实例 CPU、进程排序、PID/命令/用户/启动时间、队列 | runaway -> stop_process；服务 hung -> restart；叠加 -> defer_or_reduce_workload |
| 内存/Swap | memory pressure、swap pressure、RSS | 实验进程泄漏 -> stop/restart；OOM 后复配置再重启；叠加 -> 减负载；无单点异常 -> no_action |
| 监控自身忙 | 工具 PID 和命令行 | no_action/update_monitor_capability |

只能用精确 PID 或服务名，禁止 `pkill -f`。停止后 30 秒确认 PID 消失或记录新旧 PID；60 秒后第二轮压力读数。内存使用 `available_mb/memory_used_pct`，Swap 使用 `swap_used_pct`，不复测前不清零。

### 5. 磁盘与 inode

| 异常 | 动作 |
|---|---|
| 单个实验大文件、日志、cache | `archive_lab_file` 移动到已定义归档目录 |
| inode 占尽 | 归档实验文件目录；先计数再操作 |
| 系统/未知路径 | `needs_operator` |

必须先证明文件属于实验工作区、实验服务或实验用户。默认移动归档，禁止 `rm`、`rm -rf`、shred、删除系统日志。

### 6. 指标缺失

区分采集命令不可用、Windows 无标准等价物、峰值已自然回落三类。第一类用 `update_monitor_capability` 或登记缺件；第二类记 `not_applicable` 回传 ops；第三类只写证据与时间，不新增动作。禁止用 0、平均值、上轮值或退出码补指标。

### 7. 判定

| 结果 | 条件 |
|---|---|
| ready_for_use | 登录稳定、核心压力两轮 safe、无 unresolved、无安全风险 |
| partially_repaired | 主因缓解，仍有 issue、watch 或二次动作 |
| unrepaired | 复测仍 unsafe 或根因对象不可处理 |
| manual_intervention_required | 需带外控制台、扩容、新凭据或 operator 权限 |
| skipped | 无 env_doctor 承接问题 |

判定只基于同机、同指标、同阈值的 after 证据；不能把尝试过或命令成功当作恢复。
