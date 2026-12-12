---
title: "长度预估与编码输出不一致审计"
doc_class: "methodology"
owner: "vuln_mem_primitive"
must_read: true
source: {kind: "external", ref: "public memory-safety analyses reviewed 2026-10-29; generalized two-pass transform rules only", at: "2026-10-29"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
    - {kind: "stage", match: "eq:S15"}
  not_applies:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "expert_class", match: "eq:B"}
  prerequisites:
    - "至少一个长度计算、容量验证、编码、转义、规范化或序列化函数可由当前制品证据恢复"
    - "转换输出会进入固定缓冲区、审计缓冲区、日志、再解析器或后续 native 消费"
  stop_conditions:
    - "两个 pass 的语法或实现不可恢复 -> blocked，登记 code_restorer缺口"
    - "无法证明分配大小与输出上限相关 -> 只登记数据一致性问题，不记内存原语"
    - "仅资源耗尽、无越界读写或状态污染 -> 登记排除证据"
  neighbor_boundary: "vuln_deserialization=反序列化语义 | api_extractor=入口与编码链 | heap_layout_planner=布局 | dynamic_prober=崩溃或越界观测 | 本档=两阶段容量与实际输出差距的静态候选"
evidence_required:
  - "length_pass_ref"
  - "allocation_capacity_ref"
  - "transform_pass_ref"
  - "grammar_state_and_encoding_ref"
  - "caller_and_buffer_consumer_ref"
  - "bounded_verification_spec"
validity: {as_of: "2026-10-29", review_by: "2027-04-29", target_range: "任意存在长度预估与输出转换分离的编码、转义、规范化、序列化或重编码实现"}
---

## 正文

### 1. 问题骨架

典型编码 bug 的通用形态是：

```text
估算输出长度 / 校验长度
    -> 按估算值分配或复用缓冲区
    -> 执行第二次编码、转义、规范化或重写
    -> 实际输出超过估算倍率
```

重点不是找到一个长字符串，而是证明**两个 pass 使用了不同的语法模型**，且缓冲区容量只继承其中一个模型。

### 2. 搜索面

逐类登记，不限定 HTML 或单一产品语言：

- HTML/XML/JS/JSON/URL/token 转义与反转义；
- 请求体、响应体、邮件、日志、审计、模板与富文本重写；
- 字符编码转换、大小写折叠、Unicode 归一、locale 文本；
- 二进制序列化、协议字段打包、lenient parser 后的 canonical writer；
- 宏、模板、资源键、语言包与配置文件展开；
- two-pass 校验器：先扫描再重写同一输入；
- 固定上限日志行、表格 cell、HTML entity writer 与错误消息拼装。

### 3. 审计步骤

1. **区分两个 pass**：哪一个函数估算长度，哪一个函数生成输出；二者是否共享状态、错误处理和终止条件。
2. **恢复语法模型**：识别已编码形态、Unicode 宽度、代理对、控制字符、嵌套标签、命名实体、百分号、反斜杠、分隔符和转义策略。两个 pass 对这些 token 的解释不同即为候选。
3. **绑定容量来源**：容量来自调用者、固定数组、对象字段、allocator class、流缓冲还是管道缓冲；禁止默认程序员标注的“buffer size”就是实际写入上限。
4. **比较膨胀因子**：建立一个可从代码推导的输出长度模型，至少覆盖 1 字节、多字节、扩展 escape、双层 escape、错误替换与截断行为。不要把外部样本的固定长度当成目标通用界限。
5. **追踪消费者**：写出输出被谁解析、复制、搜索、回显、落盘或作为 metadata 使用。越界发生在内部压缩缓冲、读回状态或后续协议解析时均需拆点。
6. **判断可控字节**：输出超长是否要求不可控字符、是否受协议长度、字符白名单或分块限制约束；把这些条件完整进入 `verification_spec`。

### 4. 证伪

- 估算 pass 与输出 pass 完全同一实现或共享容量计算，给函数关系行；
- 调用方按真实最大倍率重新分配，或转换器内部带安全上限；
- 输出仅造成资源耗尽，未产生越界读写、状态污染或后续解引用错位；
- 输入不可达或上游强制转换前长度 / 字符集；
- 两个 pass 的语法模型在所有入口上一致，且只有一个实现存在候选条件时登记排除。

### 5. 交付

每个语法模型与缓冲区组合单独成点。`verification_spec` 写基线请求、候选语法族、长度阶梯、分配观测、崩溃分级、阴性对照、恢复与最大请求数；不直接把假设升级为 confirmed。
