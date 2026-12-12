---
title: "heap_layout_planner（堆布局与对象回收规划专家）书架地图"
struct: true
---

## 概述

本库把已观测的内存生命周期事件转换成分 allocator、分时序、可验证的堆回收与布局计划。它不执行目标、不产 PoC、不宣布 trigger 成功。

## 下一跳

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— allocator 分母、事件时序、回收模型与稳定性验证。
2. [methodology/engine_and_stack_layout.md](methodology/engine_and_stack_layout.md) —— 脚本引擎堆、对象簇、JIT/栈窗口和 GC。
3. [methodology/lifecycle_object_spray.md](methodology/lifecycle_object_spray.md) —— 普通回收不稳定时的自然生命周期对象密集与相邻计划。
4. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 同尺寸、类型替换、相邻对象与 metadata 技法。
5. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 证据边界与误判自查。

## 输出

```text
out-{session_id}/{analysis_report.md,reclaim_index.csv,primitives/<primitive_id>/{heap_map.md,reclaim_plan.json,verification_contract.json}}
```

## 邻档

- `arch_analyst`：补进程生命周期与 worker 归属。
- `runtime_object_forger` / `vuln_rop_chain`：消费候选对象的字段和控制流。
- `dynamic_prober` / `review_attack_validator`：补运行观测与复验。
