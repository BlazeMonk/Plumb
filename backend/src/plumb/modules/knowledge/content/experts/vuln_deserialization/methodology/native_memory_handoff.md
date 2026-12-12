---
title: "反序列化到内存原语的移交规则"
doc_class: "methodology"
owner: "vuln_deserialization"
must_read: false
source: {kind: "manual", ref: "2026-10-28 deserialization native-state handoff review", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:vuln_deserialization"}
    - {kind: "stage", match: "in:S10,S11,S15"}
  not_applies:
    - {kind: "expert_class", match: "eq:A"}
  prerequisites:
    - "存在反序列化入口、对象状态表、用户回调或解析器内部对象生命周期"
  stop_conditions:
    - "解析器引擎或对象布局不可还原 -> blocked 交 code_restorer"
    - "只能推测内存行为 -> native_memory_candidate"
    - "无动态观测 -> verification_spec 交 dynamic_prober"
  neighbor_boundary: "vuln_deserialization=解析入口与状态变化登记 | vuln_mem_primitive=内存原语 static 分析 | heap_layout_planner=回收计划 | dynamic_prober=运行验证 | chain_analyst=链路组合"
  evidence_required:
    - "entry_ref"
    - "parser_engine_ref"
    - "callback_or_state_ref"
    - "lifetime_event_ref"
    - "stale_consumer_ref"
    - "verification_spec"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "当前目标反序列化入口的生命周期分析"}
---

## 正文

### 1. 高阶信号

出现以下结构时，先走本篇，不再把问题强行归入 gadget 链：

1. 解析器把索引、引用表、容器或对象缓冲区共享给用户回调；
2. 回调、对象方法或类型转换器在解析完成前能触发新解析；
3. 回调能修改属性、数组、哈希、对象字段、长度或引用计数；
4. 对象增长、迁移、重打包或释放后，解析器继续读取旧索引；
5. 协议解释器允许类型标签、长度或回引用覆盖运行时对象语义；
6. 内部流、资源句柄或临时对象在半包、错误路径中提前释放。

### 2. 触发链重建

每个候选写六项事实：

- 入口、载体、输入可见性和身份；
- 解析器引擎、版本、build 和当前实例；
- 状态表或对象所属的分配区域；
- 回调点、回调身份、调用顺序和可控参数；
- 释放、扩容、重打包或引用计数变化的代码点；
- 回调返回后解析器继续消费的旧引用或字段。

到此为止只形成 `native_memory_candidate`，不判漏洞，不推导利用链。

### 3. 移交规则

命中高阶信号后，输出逐点六件套并附：

1. `native_memory_candidate` 标记；
2. 指向 `vuln_mem_primitive` 的移交理由；
3. `dynamic_prober` 的验证假设、触发前态和安全基线；
4. 需还原的解析器内部结构或对象布局清单。

如果代码只表明“可能释放对象”，但没有后续旧引用或可观测差异，写 excluded reason；防止把普通异常路径误归为内存原语。

### 4. 证据边界

- 公共解析器资料只用于识别语言和运行时，不用作当前漏洞证据。
- 静态分析不判 `confirmed`、不下利用结论；
- 若解析器是 closed-source native 模块，登记制品哈希和还原缺口并转 `code_restorer`；
- 运行态观测、崩溃差异和重复触发由 `dynamic_prober` 完成；
- 真正的堆回收、地址符号、伪对象和远程阶段分别由原生利用相关专家承接。
