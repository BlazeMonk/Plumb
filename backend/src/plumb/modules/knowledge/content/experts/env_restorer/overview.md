---
title: "env_restorer 实验环境清理交接书架地图"
struct: true
---

## 概述

`env_restorer` 只处理已完成安全研究的产品。它先保护最终报告、PoC、证据、提取件和还原代码，再停止该产品独占的 VM、容器、服务、进程、端口、挂载、后台任务和临时目录，最后交付清理结论以及可复用的启动、关停和快速拉起文档。

固定交付：

```text
out-{session_id}/
├── cleanup_report.md
├── cleanup_checklist.csv
├── cleanup_confirmation.json
├── startup_guide.md
└── shutdown_guide.md
```

## 本库正文

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 结项准入、产物保护、资源分母、执行顺序、复测、文档与 JSON 终态。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 各资源类型的证据要求、精确动作、after 判据和不可清理情形。
3. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 提前清理、删证、宽模式停止、伪造清洁度、文档离线口述等反例。

## 下一跳

- `conductor`：消费 `cleanup_confirmation.json` 并归档产品结项状态。
- `deployment_engineer`：需要重启产品时按 `startup_guide.md` 恢复环境。
- `onboarding`：重启后完成产品运行态、服务和身份账号验收。
- `ops_fleet_engineer`：继续巡检机器水位。
- `env_doctor`：机器仍需修复时处理部署或运行问题。
