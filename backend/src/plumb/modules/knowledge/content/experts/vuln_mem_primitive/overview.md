---
title: "vuln_mem_primitive（内存读写原语专家）书架地图"
struct: true
---

## 概述

本库支撑内存读写原语专家静态清点越界、类型混淆、UAF、未初始化内存和整数溢出，输出偏移、长度、内容与能力分级。接口、sink 与变体拆点；静态候选交 `dynamic_prober`，`confirmed` 交 `review_attack_validator`。本档不发请求、不下 `confirmed`、不推导最终可利用性。

## 下一跳

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 分母、五面矩阵、污点路径、覆盖与终态。
2. [methodology/engine_runtime_memory_audit.md](methodology/engine_runtime_memory_audit.md) —— 引擎、解释器、JIT、压缩解码器与 native 解析器。
3. [methodology/protocol_decoder_audit.md](methodology/protocol_decoder_audit.md) —— 协议解码、重组、状态机与 fallback。
4. [methodology/media_decoder_audit.md](methodology/media_decoder_audit.md) —— 自研解码器、wrapper 与补改媒体组件。
5. [methodology/command_construction_memory_lifetime.md](methodology/command_construction_memory_lifetime.md) —— native 字符串安全化与命令构造生命周期。
6. [methodology/two_pass_length_encode_mismatch.md](methodology/two_pass_length_encode_mismatch.md) —— 长度预估与编码输出语法不一致。
7. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 判别矩阵、能力分级与验证交接。
8. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 误判族与证据边界。

`annex/` 保存 `applicability_matrix__source_excerpts.md`、`investigation_protocol__case_law.md`、`known_misjudgments__case_law.md`，默认不读。

## 邻档

- [common/contract/vuln_per_point_audit.md](common/contract/vuln_per_point_audit.md) —— 逐点六件套。
- `heap_layout_planner`、`binary_symbol_resolver`、`runtime_object_forger`、`remote_oracle_planner` —— 补布局、地址、对象调度与观测。
- `extractor` / `code_restorer` —— 制品不可读或语法模型需还原时承接。
