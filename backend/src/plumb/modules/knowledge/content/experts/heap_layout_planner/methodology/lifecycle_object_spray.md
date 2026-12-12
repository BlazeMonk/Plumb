---
title: "生命周期对象自然喷射规划"
doc_class: "methodology"
owner: "heap_layout_planner"
must_read: true
source: {kind: "external", ref: "public native host service exploitation analyses reviewed 2026-10-29; generalized lifecycle-object placement planning only", at: "2026-10-29"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S15"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "expert_class", match: "eq:A"}
  prerequisites:
    - "已有越界写、UAF、对象覆盖或相邻覆盖原语，但普通 heap grooming 或对象替换不稳定"
    - "allocator、对象大小类别、进程模型和可重复运行路径由当前 build/instance 证据可恢复"
  stop_conditions:
    - "没有可自然重复分配的对象族群 -> 保留普通 reclaim plan，不得堆喷射未知对象"
    - "对象生命周期与目标 worker/arena 不能绑定 -> partial 交 arch_analyst"
    - "只能通过破坏性动作或长时间负载获得候选 -> blocked，等待恢复策略"
    - "对象大小类别相差过大且无中间分配 -> 登记排除证据"
  neighbor_boundary: "vuln_mem_primitive=原语 | arch_analyst=进程生命周期 | runtime_object_forger=对象调度 | dynamic_prober=分配观测 | binary_exploit_architect=蓝图整合 | 本档=自然生命周期对象的密集与相邻计划"
evidence_required:
  - "primitive_ref"
  - "allocator_and_size_class_ref"
  - "lifecycle_object_ref"
  - "natural_allocation_path_ref"
  - "adjacency_or_stability_model"
  - "bounded_spray_and_recovery_plan"
validity: {as_of: "2026-10-29", review_by: "2027-04-29", target_range: "当前目标内由正常产品行为生成并可重复生命周期对象；禁止跨 build 沿用计划"}
---

## 正文

### 1. 适用场景

当 allocator、jemalloc arena、单进程 event loop、GC、后台任务或 metadata 阻止普通 heap grooming 时，仍要回答两个问题：**哪个产品生命周期会自然创建密集可控对象？哪个对象会与目标槽相邻？**

这不是无限堆喷。候选对象必须来自产品正常可重复操作，并至少满足以下两类属性之一：

- **数量可控**：连接、会话、任务、iframe、文件句柄、协议 transaction 等可由普通请求批量建立；
- **入口接近目标 size class**：连接对象、TLS 会话对象、解析 context、会话记录、请求上下文、压缩对象、网络 buffer 等与目标分配相邻。

### 2. 对象清点

对每个候选 groupId 登记：

- 分配 / 释放路径及触发请求；
- 首次 caller 分配位置；
- 对象大小、alignment、arena、thread/pool、所有权；
- 生命周期保持方式；
- 内容来源与最大可控字段/偏移；
- 有用字段：长度、类型、handler/vtable、相关 peer、cipher、string、ptr；
- 是否会因失败、超时、cleanup、GC 或 supervisor 而提前释放；
- 是否可填充多次 / 不同身份；
- spawn 引擎或产品背景任务在后台保留的代价。

### 3. 部署模型

普通相邻模型一开始不适用时，可换成 lifecycle object spray：

```text
baseline
-> N 次 allocate via normal product operation
-> allocate/fill target object 或 trigger overflow
-> 保持目标侧对象 / keep-alive / cleanup
-> trigger target consumption
-> verify adjacency / metadata / stability
```

`N` 由对象生命周期和 allocator 证据绑定，不照抄外部样本；必须给最小值、上限、增长步长。普通计数不等于有效 spray，必须有 worker/pool 所属、arena、失败率和目标过载监测。周期性的运维流量、定时 GC、TCP backlog、SSL handshake 或中台内部 session 都必须登记为 background noise。

### 4. 稳定性控制

- requester 与目标消费者保持一致；
- 确认对象不属于不同 pthread heap、arena 或 jail；
- 目标对象会被后台线程消费时，计划并发数量与队列延迟；
- candidate free 后是否复用需要记录；
- 周期性重复必须带机制观测、分配、输出和清理对照；
- cluster/master 转发链有多个 worker 或 request-routing 不确定，计划必须声明目标 custody，否则不动。

### 5. 输出与移交

计划不宣布成功，只列：

- request_count / observed_count / adjacency_hit_count；
- 失败模式；
- retry upper limit；
- watchdog / restart 是否可以恢复，以及重启后地址是否重用；
- 目标槽命中时的下游对象字段。

候选包含即可触发对象调度时，将连接目标字段、构造率和消费点移交 `runtime_object_forger`；后续控制流约束交 `vuln_rop_chain`。不同生命周期对象、worker、allocator 或 build 拆 plan。
