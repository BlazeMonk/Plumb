---
title: "运行时对象伪造与调度规划规程"
doc_class: "methodology"
owner: "runtime_object_forger"
must_read: true
source: {kind: "manual", ref: "2026-10-28 runtime object forgery methodology review", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S15"}
    - {kind: "target_ref", match: "prefix:native"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "product_family", match: "eq:no_runtime_object"}
  prerequisites:
    - "对象结构、handler/vtable 或目标函数可由当前 build 证据定位"
    - "安置空间可由 heap_layout_planner 关联"
    - "对象、类表或函数地址可由 binary_symbol_resolver 关联"
  stop_conditions:
    - "核心制品完全不可读 -> blocked 交 code_restorer"
    - "无原生对象伪造面、handler/安置缺失或无真实自然消费点 -> 交付 analysis_report.md 与 16 列 fake_object_index.csv 零方案矩阵并登记缺口及责任专家，顶层 Delivery.status=complete"
  neighbor_boundary: "code_restorer=结构 | arch_analyst=运行态和生命周期 | heap_layout_planner=安置空间 | binary_symbol_resolver=地址与表 | runtime_object_forger=伪造对象与调度方案 | binary_exploit_architect=蓝图整合"
  evidence_required:
    - "real_object_ref"
    - "field_layout_ref"
    - "handler_or_class_ref"
    - "placement_ref"
    - "natural_dispatch_ref"
    - "postconditions_ref"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "当前目标的授权对象结构研究"}
---

## 正文

### 1. 对象清点

只登记当前运行闭包内真实存在的对象类型。每个对象写尺寸、头部、类型字段、引用计数、字段结构、handler/vtable、创建点、析构点、自然消费点和所属进程。候选对象若没有内存错误面或没有可达创建路径，写明排除，不进入伪造矩阵。

### 2. 字段重建

从真实对象还原字段布局：

- 字段偏移、宽度、对齐、值域和所有权；
- 内联值、指针、引用、长度、容量、校验和状态位；
- 触发前会被读取的全部字段；
- 调用前后对头部、引用计数和类型字段的变化；
- 运行时扩展状态、托管包装层或跨语言桥所需的字段。

不能确定的布局交 `code_restorer`，不得用公开模板补字段。

### 3. 目标选择

先用当前目标可自然触发的消费路径反选对象，再选目标函数或 handler。候选消费包括序列化、反序列化、请求收尾清理、错误处理、比较器、格式化、内部遍历、回调注册和正常方法调度。目标必须解释参数来源、调用签名、执行环境和失败后行为。

### 4. 安置与校验

安置方案必须写：

- 伪造体放在可控缓冲区、回收对象、引用数据还是静态区域；
- 空间由哪个请求创建，触发前是否会被清理或重写；
- 伪造起始地址、对象字段有效窗口和 handler 表地址；
- 自然调用方是否要求真实 class entry、type tag、hash、refcount 或缓存；
- 触发后是否析构、引用计数减一、影响后续请求或能读回结果。

### 5. 自然触发

每条路径写调用链：入口请求 -> 对象引用被消费 -> 字段校验 -> handler 或函数解析 -> 参数装载 -> 目标调用 -> 状态或响应观测。若触发需要额外读、写、类型混淆或多次请求，必须转入 `binary_exploit_architect`，不得因组合复杂而假装一步可完成。

### 6. 输出

`forge.md` 固定七节：真实对象、字段结构、安置、目标函数、自然触发、前后状态和缺口。`object_map.json` 写字段表、handler、目标函数、触发路径、前置条件和风险。`dispatch_path.md` 写完整调用链。`validation_contract.json` 只定义触发动作和观测判据，不声明成功。
