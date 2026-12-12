---
title: "库对象调度伪造构造"
doc_class: "methodology"
owner: "runtime_object_forger"
must_read: true
source: {kind: "external", ref: "public native object-dispatch exploitation analyses reviewed 2026-10-29; generalized object field and dispatch rules only", at: "2026-10-29"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S15"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "expert_class", match: "eq:A"}
  prerequisites:
    - "当前 build 中存在可由产品正常行为分配的库对象或协议对象"
    - "对象布局、调度字段、自然 consumer 和相关分配/释放路径可由静态或运行证据恢复"
  stop_conditions:
    - "对象布局或字段偏移不可恢复 -> blocked 交 code_restorer / binary_symbol_resolver"
    - "没有自然调用路径或对象无法被可控内容覆盖 -> 只保留候选，不形成伪造方案"
    - "早期调度字段无法满足真实语义 -> partial，登记稳定字段或替换对象族群"
  neighbor_boundary: "heap_layout_planner=安置和相邻对象 | binary_symbol_resolver=函数与字段地址 | vuln_mem_primitive=覆盖原语 | vuln_rop_chain=控制流与寄存器 | dynamic_prober=运行观测 | 本档=当前 build 内可自然消费的伪造对象与调度字段"
evidence_required:
  - "real_object_ref"
  - "current_build_layout_ref"
  - "natural_consumer_path_ref"
  - "field_consumption_order_ref"
  - "safe_dispatch_or_state_ref"
  - "later_control_field_ref"
  - "object_lifetime_and_trigger_ref"
validity: {as_of: "2026-10-29", review_by: "2027-04-29", target_range: "目标当前加载的原生库对象、协议对象、TLS/codec/parser context 或产品自有 runtime 对象"}
---

## 正文

### 1. 场景

对象伪造不是把函数指针直接写成目标地址。真实代码通常会先读取若干字段，再读真正的分支字段。若早期字段错误、生命周期不对或自然 consumer 不会调用该对象，后续控制字段根本没有意义。尤其当覆盖的是连接、TLS、parse context、序列化结构或 vtable 对象时，必须先证明服务内**自然 consumer** 会在正常流量下调度该对象。

### 2. 字段顺序审计

逐字段重建：

- 分配点、构造、初始化、析构和引用计数；
- 方法表/ handler 指针、状态、peer、length、capacity、cipher/protocol state、registry links 和不透明字段；
- consumer 在何时检查哪个字段、是否重复检查、失败时走什么分支；
- 早期分支使用的“早期必须通过语义的字段”或“可让状态机进入安全分支的字段”；
- 后期函数指针或其他真正可拉动控制流转的字段；
- 第一参数、第二参数与全局上下文来自哪里；
- 读/写字段是否受校验、构造、状态机或 TLS wrapper 限制。

目标是输出一张**消费顺序表**：哪一字段必须先通过真实语义，哪一字段才能成为控制字段。仅给出伪 obj map 或字段列表不算合格。

### 3. 早期安全通过

候选方案须闭合其中一条：

- 保留原始 field/flag，不改变早期分支；
- 选择 build 内真实存在、参数与签名兼容、返回值语义可接受的低副作用函数或中转字段；
- 修改状态字段，让早期 dispatch 走入真实安全分支；
- 指向同一对象族中的合法函数，或指向父类中可接受的成员；
- 修改相邻 peer 字段以重建可接受生命周期。

禁止把任意返回跳转、历史 build 函数、公开样本偏移或只能虚拟调用的符号当作 safe field。若只有某个小范围函数可用，必须先由 `binary_symbol_resolver` 验证签名、重定位和当前 load condition。

### 4. 后期控制与对象保持

后期控制字段必须有当前 build 证据，并完整回答：

- provider 是谁(库真函数/原方法/伪表/gadget)；
- 首个调用参数是否就是该对象指针；
- 调用前哪些字段会被再次读取；
- 哪些字段必须在函数调用后仍然存活；
- refcount/free/lock/destructor 影响哪个时间窗；
- 对象类型、虚表状态或初始化状态是否改变真实调用点。

若该字段仅触发读更多字段，控制流仍在本档登记；若必须转到 stack pivot 或 ROP，则登记并入 `vuln_rop_chain`。若调用会被 wrapper 复用或套上多层方法，必须重新回溯消费顺序，不能直接跳到最终目标。

### 5. 输出

对每个对象输出真实对象、字段列表、消费序列、safe field、控制字段、目标函数、自然触发、失败模式和观测契约。同一库对象在不同 state、入口、连接阶段或 allocator 中运行时，拆分为独立 object_id。不得使伪造方案跨越其他 worker 的地址空间或版本。
