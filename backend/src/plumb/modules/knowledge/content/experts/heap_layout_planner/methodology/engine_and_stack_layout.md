---
title: "脚本引擎堆与栈布局规划"
doc_class: "methodology"
owner: "heap_layout_planner"
must_read: true
source: {kind: "external", ref: "public JavaScriptCore, V8, and Node native-runtime exploitation analyses reviewed 2026-10-28; generalized room grooming patterns only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S15"}
    - {kind: "artifact_signal", match: "eq:script_engine_or_native_runtime"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
  prerequisites:
    - "allocator、对象 size class、GC 写屏障或栈帧生命周期可由当前 build 证据恢复"
    - "已有 UAF、OOB、未初始化值或对象元数据覆盖候选"
  stop_conditions:
    - "对象模型不可还原 -> blocked 交 code_restorer"
    - "无法观测同 size class 或同 worker 稳定性 -> partial 交 dynamic_prober"
  neighbor_boundary: "vuln_mem_primitive=原语 | heap_layout_planner=布局计划 | binary_symbol_resolver=地址 | runtime_object_forger=对象调度 | dynamic_prober=观测"
evidence_required:
  - "allocator_and_size_class_ref"
  - "object_or_stack_layout_ref"
  - "old_consumer_ref"
  - "grooming_sequence"
  - "gc_or_stack_window"
  - "observable_or_retry_contract"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "当前目标脚本引擎堆、native 对象区和 JIT/解释器栈"}
---

## 正文
### 1. 引擎堆分母

先区分 JS 堆、native 堆、Wasm/代码区、typed array backing store、Node native 分配和 target 自定义 allocator。同一 size class 才是候选连续密集区。每个候选登记对象头宽、inline slot 数、扩展存储指针、长度/容量、写屏障和 GC 标记状态。

### 2. 稳定布局计划

常用但必须验证的计划：

- **对象簇填充**：批量生成同类型、同容量、同分配源的对象，使候选元数据或 victim 对象落在可预测相邻；记录每次重命中的分布。
- **双视对象**：在同 size class 中交替排列 raw double 和 tagged object 容器，用旧引用建立 addrof/fakeobj 前置；不得直接宣称利用成功。
- **元数据重用**：释放后用固定容量容器回收，观察对象头、长度、容量、点结构 ID 或 backing 指针被替换。
- **跨翼指针控制**：将旧属性访问误导向另一对象头或双翼存储指针，必须证明触发前后的真实调用路径。
- **GC 窗口控制**：延迟或触发收集，避免假对象进入扫描；写 barrier、cell state、Map/Structure 一致性必须由当前 build 证据闭合。
- **压缩流与 native 解析结构**：按 ring buffer、状态表、固定数组和相邻上下文分别规划，不从历史案例复制偏移。

### 3. 栈与慢路径

命中未初始化栈槽、OSR exit、寄存器回收或 JIT slow path 时，规划同一栈帧复用和一个可观测的栈残留值阶段。每个候选登记调用深度、栈帧位置、寄存器别名、退出版本、活跃值保存和恢复；一次只规划一个栈值变化，不把普通崩溃归为 type confusion。本档的栈只处理布局与残留状态；一旦进入返回地址覆盖、寄存器控制或 ROP 收束，移交 `vuln_rop_chain`。

### 4. 输出边界

计划只落到每 primitive 的 `heap_map.md` 和 `reclaim_plan.json`。GC 会导致 clean object 移动的运行时不得沿用非移动 GC 计划；跨 worker、跨 isolate、跨请求复用时必须声明状态继承和失败恢复。
