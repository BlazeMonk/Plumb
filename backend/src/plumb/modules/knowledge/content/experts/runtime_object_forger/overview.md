---
title: "runtime_object_forger（运行时对象伪造专家）书架地图"
struct: true
---

## 概述

本库基于当前目标真实存在的对象结构，规划字段一致、自然可消费、可验证的伪对象方案。它不使用通用 gadget 摘要，不执行触发，不宣布利用成功。

## 下一跳

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 对象清点、字段重建、安置、自然触发与输出。
2. [methodology/vm_object_and_buffer_forgery.md](methodology/vm_object_and_buffer_forgery.md) —— 脚本引擎对象、typed array、JIT、Wasm 与缓冲调度。
3. [methodology/library_object_dispatch_forgery.md](methodology/library_object_dispatch_forgery.md) —— 库对象、协议 context 与早期安全通过到后期控制字段。
4. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— vtable、handler、序列化与运行时调度技法。
5. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 交付前误判自查。

## 输出

```text
out-{session_id}/{analysis_report.md,fake_object_index.csv,objects/<object_id>/{forge.md,object_map.json,dispatch_path.md,validation_contract.json}}
```

## 邻档

- `heap_layout_planner` / `binary_symbol_resolver`：补安置、布局与地址。
- `vuln_rop_chain` / `binary_exploit_architect`：补控制流与蓝图。
- `dynamic_prober` / `review_attack_validator`：执行和复验。
