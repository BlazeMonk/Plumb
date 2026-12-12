---
title: "虚拟机对象与缓冲区伪造规划"
doc_class: "methodology"
owner: "runtime_object_forger"
must_read: true
source: {kind: "external", ref: "public object-graph, typed-array, JIT, and Wasm object exploitation analyses reviewed 2026-10-28; generalized object-forge constraints only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S15"}
    - {kind: "artifact_signal", match: "eq:script_engine_or_native_runtime"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
  prerequisites:
    - "真实对象、Map/Structure、存储指针、typed-array 或 Wasm 字段可还原"
    - "heap_layout_planner 与 binary_symbol_resolver 的前置方案或缺口已登记"
  stop_conditions:
    - "对象头或 hidden-class 不唯一 -> partial 交 binary_symbol_resolver"
    - "安置窗口会被 GC、JIT、请求池清理 -> partial 交 heap_layout_planner"
    - "无自然消费路径 -> open 交 binary_exploit_architect"
  neighbor_boundary: "heap_layout_planner=安置 | binary_symbol_resolver=身份与地址 | runtime_object_forger=伪造对象与自然调度 | dynamic_prober=验证"
evidence_required:
  - "real_object_ref"
  - "representation_and_field_layout"
  - "placement_and_window_ref"
  - "natural_consumer_ref"
  - "target_function_or_buffer_ref"
  - "pre_and_post_state"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "当前脚本引擎的 JS 对象、typed array、JIT 对象与 Wasm 结构"}
---

## 正文
### 1. 对象族

从当前运行闭包清点四类真实对象：JS 值对象/数组、typed array 或 ArrayBuffer、JIT/Script object、Wasm 导出对象与函数表。每个候选写出对象头、hidden-class/Map、元素表示、长度、容量、backing、entry、refcount、写屏障、析构和调用路径。历史对象模板既不是证据也不是候选。

### 2. 字段重用

对象伪造必须证明读取前所有字段成立：同尺寸双视容器才可作为 addrof/fakeobj 前置；对象头与 hidden-class 必须能在一次自然消费中通过校验；tagged pointer、NaN-boxing 或压缩指针必须按当前 build 换算。相邻对象布局差异只能用于解释一次越界覆盖的迁移路径，不能跳过目标字段证据。

### 3. 缓冲区与 Wasm

typed array 或 backing store 伪造必须登记 detach、resize、length、byteOffset、实际读取长度和跨 native 边界所有权。Wasm 或 JIT 伪造必须登记 export entry、signature、table entry、lazy 编译状态、trusted object 引用和调用后清理。当前表条带 tag 时禁止把沙箱内 offset 直接当 native pointer 使用。

### 4. 自然调度

调度必须是一条真实可触发链：数组或 typed-array 访问 -> backing/表解析 -> 即时调用或写屏障 -> natural call target -> 结果观测。假对象必须维持一段窗口，计划中写出恢复 backfill、替换字段和失败回退。
