---
title: "vuln_rop_chain（ROP 利用链构造专家）书架地图"
struct: true
---

## 概述

本库支撑 ROP 利用链构造专家在内存原语之后清点控制流前提：模块与架构、缓解实启态、可写可执行面、布局可预测性、地址链和原语衔接。每个链路、进程、模块、build、布局状态与变体拆点；本档不发包、不下 `confirmed`、不直接交付 gadget 地址或载荷。

## 下一跳

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 六面覆盖矩阵、证据形态、静态判定上限与交付。
2. [methodology/stack_control_flow.md](methodology/stack_control_flow.md) —— 栈写、返回地址、寄存器控制与栈迁移路径。
3. [methodology/control_redirection_paths.md](methodology/control_redirection_paths.md) —— 对象控制字段与可写间接调用入口的后继调用、地址链和 ABI 约束。
4. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 架构 × 缓解 × 原语形态判别表。
5. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 缓解误判、证据边界与终态自查。

`annex/` 保存 `applicability_matrix__source_excerpts.md`、`investigation_protocol__case_law.md`、`known_misjudgments__case_law.md`，默认不读。

## 邻档

- [common/contract/vuln_per_point_audit.md](common/contract/vuln_per_point_audit.md) —— 逐点六件套。
- `heap_layout_planner` / `binary_symbol_resolver` / `runtime_object_forger` / `remote_oracle_planner`：布局、地址、对象调度与远程观测。
- `dynamic_prober` / `review_attack_validator`：真实执行与复验。
