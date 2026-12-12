---
title: "堆事件时序与对象回收规划规程"
doc_class: "methodology"
owner: "heap_layout_planner"
must_read: true
source: {kind: "manual", ref: "2026-10-28 native heap lifecycle methodology review", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S15"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "target_ref", match: "eq:pure_managed_without_native_component"}
  prerequisites:
    - "已观测的内存原语、触发序列和至少一份运行态或代码证据"
    - "allocator、对象布局和进程模型可由输入证据回溯"
  stop_conditions:
    - "目标制品完全不可读 -> blocked 交 code_restorer"
    - "无原生堆原语、无运行观测或释放/回收事件无法绑定当前实例 -> 交付 analysis_report.md 与 14 列 reclaim_index.csv 零方案矩阵并登记缺口及责任专家，顶层 Delivery.status=complete"
  neighbor_boundary: "vuln_mem_primitive=原语 | code_restorer=结构 | heap_layout_planner=堆事件与回收计划 | dynamic_prober=运行观测 | binary_exploit_architect=蓝图整合"
  evidence_required:
    - "primitive_ref"
    - "allocator_ref"
    - "free_and_reclaim_refs"
    - "object_layout_ref"
    - "process_model_ref"
    - "stability_bounded_by_observations"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "当前目标实例的授权内存生命周期"}
---

## 正文

### 1. 固定分母

先确认 allocator、arena、slab/bin、大小类别、对齐、预留位和对象所有权，再谈回收。若目标同时存在多个 allocator，每个 allocator 单独建分母；禁止把“同一个进程”当作“同一个堆”。

### 2. 事件时序

每个原语登记五段事实：

1. **触发前态**：已存在对象、预留空间、并发请求和生命周期管理器；
2. **释放或写侧**：哪个函数生成、覆盖、释放目标，以及覆盖长度；
3. **回收侧**：哪个后续操作能分配相同或相近大小，分配次数和方向有何限制；
4. **旧消费点**：哪些引用、索引或解析状态仍指向旧内存；
5. **观测位置**：对象头、类型字段、相邻数据、响应、日志或运行快照如何判读差异。

每段事件绑定代码行或 `ev:` 证据。无法推导可测顺序时写成待验证假设。

### 3. 可控对象清单

按目标实际存在的类型登记候选：字节或字符串容器、数组桶、协议对象、带引用计数的运行时对象、固定大小业务对象。每个候选写分配路径、初始内容、可控字段、metadata 字段、生命周期和与目标重合后的语义。没有输入可达分配路径的对象不能作为回收对象。

### 4. 回收模型

只允许使用四种清楚定义的模型：

1. **同尺寸替换**：同 allocator、同大小类别、同作用域的可控对象替换释放体；
2. **类型替换**：旧引用仍以原类型读取新对象，使字段偏移获得 new 语义；
3. **相邻覆盖**：目标邻接对象被越界写或长度错误覆盖；
4. **头部或元数据覆盖**：对象头、长度、引用计数或索引结构被改写，并通过旧消费路径产生错误视图。

每个模型写重合偏移、旧类型读取、新类型写入、触发顺序和必须观察的字段。禁止混用这四个模型或新增未定义说法。

### 5. 稳定性验证

- 记录同实例多次触发的命中次数、偏移漂移、分配清零和并发影响；
- 失败模式至少包含无重合、错误重合、扩容、提前析构、arena 隔离和请求竞争；
- 每个假设指定由 `dynamic_prober` 观测的字段和停止条件；
- 生成假设和验证假设必须使用不同输入；
- 观测结果只证明计划有效，不证明最终利用成功。
