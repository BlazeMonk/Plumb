---
title: "机器触发验证技法矩阵"
doc_class: "technique"
owner: "review_attack_validator"
must_read: true
source: {kind: "manual", ref: "AGENTS.md;expert_io_contracts.md §4.2;expert_module_catalog.md §3.2", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "stage", match: "eq:S14"}
  prerequisites:
    - "目标机器、实例、复位确认齐备"
    - "存在 point-bound trigger_plan"
    - "runner 白名单允许执行"
  falsify_by: "任一成立即不适用：目标指纹漂移、基线未闭合、控制缺失、凭据缺失、工具参数与 point 不匹配。"
  failure_modes:
    - "假回显或 harness 自身信号误当目标信号"
    - "观测点错位、控制差分未建立"
    - "一次失败即写 no"
    - "不同 point 的结果互相替代"
evidence_required:
  - "每个 point 一条真实机器差分"
  - "至少一次 baseline 和三次重放"
  - "所有原始观测可回溯"
validity: {as_of: "2026-10-26", review_by: "2027-04-26", target_range: "当前 target_ref 的机器"}
---

## 概述

本矩阵说明不同触发信号应如何观测，以及何时才能写下可触发结论。核心不是把所有情形都套到一个 marker，而是让观测点与预期副作用一致。

## 下一跳

- [规程](../methodology/investigation_protocol.md) —— 重放流程与三态判定。
- [误判](../pitfalls/known_misjudgments.md) —— 防止假触发和假否定。
- [阅读协议](../common/discipline/reading_protocol.md) —— 证据引用。

## 正文

### 1. 观测信号

| 触发类别 | 观测证据 |
|---|---|
| 回显型 | 响应体中出现目标服务发回的独立 marker，且与请求值严格差分 |
| 外带型 | 目标实例发出到白名单回收点的连接，并携带本轮 marker |
| 落地型 | 在目标服务可访问且不可被控制面混淆的位置出现本轮 marker 文件 |
| 进程型 | 目标主机内出现新启动或行为变化的进程，并与该 point 的动作直接对应 |
| 文件型 | 目标文件内容、mtime 或哈希出现与 action 绑定的改变 |
| 网络型 | 目标主机出现与 action 直接对应的监听端口或出站连接 |
| 链路型 | 多步动作中每一步都有可回溯的中间证据和最终机器态 |
| 授权型 | 授权对照与未授权对照在同一机器上形成明确差分 |
| 控制型 | 确认门、防火墙、WAF、进程安全装置真实存在且生效 |

### 2. 差分要求

每次判定必须提供三面：

1. baseline：无触发时的原始观测。
2. trigger：执行触发动作后的原始观测。
3. control：说明为何该差分只能由触发动作产生，而不是 unrelated 环境、工具自身或他人操作。

若三面不通，一律写 `unknown`。若能稳定三面差分，才可写 `yes_on_target`。

### 3. 结论条件

- `yes_on_target`：至少三次重放中同一 marker 与目标机器绑定一致出现，且与控制差分可分。
- `no_on_target`：目标组件缺失、路径稳定无响应、对照数据明确阻断，且能排除环境、凭据、载荷和观测错位。
- `unknown`：其余情形。

### 4. 不适用位面

- 制品不可读 -> 需要 code_restorer
- 服务未启动 -> 需要 deployment_engineer
- 环境漂移 -> 需要 env_restorer
- 凭据不可用 -> 需要 onboarding 或 cred_config_hunter
- 不同目标 -> 重新派单，不得跨机外推
