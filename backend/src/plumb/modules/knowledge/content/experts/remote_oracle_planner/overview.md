---
title: "remote_oracle_planner（远程原语与观测规划专家）书架地图"
struct: true
---

## 概述

本库把远程入口、服务模型、内存原语和地址链转换成有限、可恢复、可判定的观测计划。每个计划绑定进程归属、正负控制、预算和恢复动作；本档不发包，不宣布最终结论。

## 下一跳

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 分母、观测分类、阶段排序、预算与输出。
2. [methodology/runtime_and_decoder_oracle.md](methodology/runtime_and_decoder_oracle.md) —— runtime codec、worker custody、grooming 序列与有界观测。
3. [methodology/format_width_timing_oracle.md](methodology/format_width_timing_oracle.md) —— 无回显格式化/宽度候选的强 oracle 优先和时延辅助观测。
4. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 响应、崩溃、副作用、地址收敛与重复观测技法。
5. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 进程复用、地址继承、编码与预算误判。

## 输出

```text
out-{session_id}/{analysis_report.md,oracle_index.csv,plans/<primitive_or_goal_id>/{oracle_plan.md,request_sequence.json,observation_contract.json}}
```

## 邻档

- `arch_analyst`：补进程与 worker 归属。
- `dynamic_prober` / `review_attack_validator`：执行序列、复验观测。
- `binary_exploit_architect`：把已验证观测并入原生利用蓝图。
