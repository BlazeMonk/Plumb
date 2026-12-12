---
title: "env_doctor 实验机器修复书架地图"
struct: true
---

## 概述

`env_doctor` 是实验环境修复医生。它接收 `ops_fleet_engineer` 的机器 issue，或 `predeploy_planner` isolation_blueprint 指向 selected_machine_ref 的隔离缺口，先证因再修复。目标是让机器恢复可登录、可调度、水位安全，或只把 `predeploy_planner` 选定的 carrier 所需的 Docker/Podman、QEMU/qemu-img 与兼容 guest/rootfs 补齐到可验证；未选载体不检查，产品安装、服务验证和 readiness 路径修订不属于本专家。

## 本库正文

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— ops issue 分母、根因诊断门槛、最小修复、验证循环、终态与交接。
2. [methodology/container_dependency_recovery.md](methodology/container_dependency_recovery.md) —— 当产品的 root fatal 指向通用 OS 工具、locale、内核或服务管理能力缺失时，修复选定载体基础前提，再按根因交回 deployment_engineer 或 predeploy_planner。
3. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— unreachable、auth、CPU、memory、swap、disk、inode、missing metric、QEMU/容器隔离工具与兼容系统准备的因果检查、修复与复测。
4. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 试错式修复、猜根因、杀错进程、删未知文件、复测不闭环、账号秘密外泄等误判。

固定交付：

```text
out-{session_id}/
├── environment_repair_report.md
├── repair_actions.csv
├── repair_verification.csv
└── machine_state.json
```
