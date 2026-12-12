---
title: "脚本引擎与运行时内存原语审计"
doc_class: "methodology"
owner: "vuln_mem_primitive"
must_read: true
source: {kind: "external", ref: "public JavaScript engine, Node native-runtime, compression-decoder, and native-appliance exploitation analyses reviewed 2026-10-28; generalized patterns only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  not_applies:
    - {kind: "artifact_signal", match: "eq:remote_managed_code_without_native_runtime"}
  prerequisites:
    - "优化器、对象模型、native 桥、解码器或请求解析器可还原到当前 build"
    - "输入能到达解释器、JIT、native 模块或解码循环"
  stop_conditions:
    - "仅能构造资源耗尽或无内存越界 -> 不入原语候选"
    - "缺陷完全由未修改上游组件且已有 CVE 承载 -> 移交 sca_analyst"
    - "无法还原对象模型或 IR -> blocked 交 code_restorer"
  neighbor_boundary: "vuln_deserialization=入口与状态移交 | heap_layout_planner=布局计划 | binary_symbol_resolver=地址表 | runtime_object_forger=对象调度 | dynamic_prober=阶段验证 | 本档止于原语"
evidence_required:
  - "runtime_identity_ref"
  - "compiler_or_decoder_unit_ref"
  - "state_invariant_or_object_ref"
  - "memory_effect_ref"
  - "primitive_capability_or_gap"
  - "verification_spec"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "目标内嵌脚本引擎、解释器、JIT、Node native 运行时与压缩解码器"}
---

## 正文
### 1. 适用信号

命中任一信号时必须走本篇：优化编译器存在分裂编译或后台编译；内建操作可回调用户代码；数组、原型、Map、Structure、元素种类或 shape 在优化窗口变化；typed array、ArrayBuffer、Wasm、native addon、压缩流或请求解析器跨 native 边界。

### 2. 编译器假设审计

逐项回答五问：

1. 编译器在哪个时刻读取对象、range、effect chain 或堆注释；
2. 用户回调、getter/setter、proxy、数组方法或移动逻辑能否在该读取后改变同一事实；
3. 基线、slow path、OSR 退出和寄存器回收是否完整保存并恢复活跃值；
4. 被删除的检查用于许可哪条 fast path；
5. 优化后的机器码实际以什么宽度、表示和索引访问目标。

重点检查错误 effect/side-effect 模型、错误 range 收窄、错误元素种类合成、map 或 shape 假设过宽、slow path 后使用未初始化栈槽。

### 3. 运行时对象审计

登记当前 build 的对象事实：值表示、指针 tag 或压缩方式；对象头、hidden class、Map/Structure、元素存储、长度、容量、backing store、Wasm 实例字段。检查 typed array 与 detach/resize 语义、内联属性与扩展属性边界、写屏障和 GC 假设。只用当前 build 证据，不从历史 exploit 复制偏移。

### 4. 解码器状态机与运行时桥审计

压缩流、协议帧、文本转换和 native addon 审计必须先建错误类别表：成功、可等待输入、可等待容量、可恢复状态、不可恢复格式错误、不可恢复资源错误、致命错误。逐个 API 返回值只允许映射到一个类别；格式错误、输入不足、容量不足、致命错误被折叠为一个布尔值或同一 retry code 时，是明确的候选缺陷。

随后核对固定链路：外部输入到达点；body/协议 parser；fast 与 safe wrapper；主状态机 dispatch；retry loop；固定内部 buffer 的追加条件；状态对象相邻字段；后续 native sink。native addon、压缩流、文本转换和协议帧都使用同一链路，不在解码器名称上分叉。

关键不变量：

- 不可恢复格式错误必须终止当前流或重建状态，不得重新进入可恢复分支。
- “需要更多输入”只能表示可以安全等待外部输入；“需要更多容量”只能表示可以安全等待新缓冲区；二者不得兼任格式错误。
- 可恢复状态不得反复驱动对同一固定 size state buffer 的追加。
- 正式构建不得依赖 debug-only assert 或崩溃作为唯一边界；每次追加前后必须有可执行的容量验证。
- 污染后的 cursor、长度、flag、指针或消费点必须追到二次 native sink，不能只停在“相邻字段被写”。
- 块计数、窗口、ring buffer、状态表、跨流状态在关闭请求、流或切换 payload 后必须复位或注销。
- 异步回调、worker 重试或流迁移后的旧缓冲区引用要重新归属，不得默认仍可继续写。

输出时分开登记 `primary_state_corruption` 与 `secondary_sink_consumption`，并写固定接受输入、追加次数、写入边界、状态污染、后续消费者、重复能力和 worker custody。每条候选保留原 `point_id` 与 `verification_spec`，本档仍止于内存原语，不推断 RCE。

### 5. 收口

命中后只输出原语候选：内存效果、触发 tier、输入序列、可写内容边界、重复能力和移交缺口。可疑但未证时标记 `native_memory_candidate`，交 `vuln_mem_primitive` 原始五面并给 `dynamic_prober` 验证说明；禁止把格式规范或公开补丁差异当当前 build 事实。
