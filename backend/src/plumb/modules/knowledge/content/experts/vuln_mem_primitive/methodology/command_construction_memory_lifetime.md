---
title: "命令构造与内存生命周期桥"
doc_class: "methodology"
owner: "vuln_mem_primitive"
must_read: true
source: {kind: "external", ref: "public native sanitizer, allocator, and command-construction analyses reviewed 2026-10-28; generalized root-cause patterns only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
    - {kind: "artifact_signal", match: "eq:native_string_trusted_by_command_builder"}
  not_applies:
    - {kind: "artifact_signal", match: "eq:managed_memory_without_native_string_consumer"}
  prerequisites:
    - "native 净化/序列化函数、分配器、容量计算、终止符和最终字符串消费者可反编译"
    - "能识别外部长生命周期可写对象 或相邻解析对象来源"
  stop_conditions:
    - "分配全初始化、容量覆盖最坏输出且终止符正确 -> 记排除证据"
    - "结果只进入固定长度二进制结构或 list 形式调用 -> 记排除证据"
    - "无法恢复 allocator/堆行为或实际拷贝路径 -> partial，不判控制能力"
  neighbor_boundary: "vuln_code_exec=最终命令/解释器语义 | vuln_rop_chain=控制流利用 | dynamic_prober=机器观测 | 本档=内存生命周期原语与静态条件"
evidence_required:
  - "allocation_and_initializer_ref"
  - "capacity_and_worst_case_evidence"
  - "copy_or_escape_loop_ref"
  - "termination_and_ownership_ref"
  - "consumer_string_semantics_ref"
  - "attacker_writable_lifetime_source_ref"
  - "primitive_capability_and_gap"
  - "verification_spec"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "native C/C++ 字符串、引用、安全化处理、扩容、归并和命令或解释参数组合模块"}
---

## 正文

### 1. 分配不变量

当净化、归一化、序列化或复制函数返回后，必须写出：

```text
分配器: malloc/calloc/new/operator new
容量: 声明容量与最坏输出容量是否一致
初始化: 零填充/全填充/部分写入/函数指针未初始化
写入: 循环次数、递增次数、别名指针和越界写入
终止: 是否写 NUL/WCHAR 终止、写入位置、于哪条分支
所有权: 返回原指针/新指针、谁释放、失败分支是否覆写
```

普通有界复制函数和二次安全化函数要分别看，不能把“多处先调用一次安全化”当作最终字符串覆盖证据。

### 2. 消费语义

若返回值进入 `printf/%s`、`strcpy/strcat`、解释器字符串、SQL 字符串或命令拼接，回答：

1. 消费者按逻辑长度还是物理 NUL 终止；
2. 遇到错误、不可解析字符或二进制零时是否停止；
3. 对象升层/降层、宽窄转换、基础编码和转义是否再次生成字符串；
4. 消费身份是否原样接受引号、分隔符、命令语法和长数据；
5. 异常/失败路径是否仍消费同一对象。

必须同时记录意图结束点、实际物理结束点、可读到的相邻内存和后续字符串使用的位置。

### 3. 可控寿命面

来源不应只限于直接输入参数，还要找：同一解析循环生成后释放但未清零的对象；重复键值/数组/结构体字段；缓存、会话或请求对象；解析器短期分配和长生命周期对象；堆上策略、命令片段或上下文字符串。

若返回对象在前面分散的字段中先被填充，确认其在分配/释放序列中落在候选结果相邻位置；确认保留时间足够长，不会被中间分配覆盖。

### 4. 排除与收口

仅发现越界读或未初始化对象只是本档原语，不能直接推断命令注入。完整候选必须给出静态三点：`object_lifecycle`、`crossing_dependency`、`final_string_consumer`，并标注 `unproved/crash/controlled-write/control-flow`。控制流和最终执行语义分别向 `vuln_rop_chain`、`vuln_code_exec` 移交；堆验证归 `dynamic_prober`。
