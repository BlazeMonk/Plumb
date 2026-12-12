---
title: "运行时对象伪造技法"
doc_class: "technique"
owner: "runtime_object_forger"
must_read: true
source: {kind: "manual", ref: "2026-10-28 runtime object dispatch review", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:runtime_object_forger"}
  prerequisites:
    - "对象结构和一个自然消费点已有当前目标证据"
  falsify_by:
    - "调用前校验不满足字段值域"
    - "handler 或方法地址不属于目标模块"
    - "伪造对象在触发前被回收或重写"
  failure_modes:
    - "只用通用对象模板"
    - "只给函数指针，不给调用签名和参数"
    - "把内存对象误当网络入口"
  evidence_required:
    - "field_layout"
    - "placement"
    - "dispatch_hook"
    - "usable_target_ref"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "当前目标对象构造"}
---

## 正文

| 技法 | 适用对象 | 触发语义 | 关键边界 |
|---|---|---|---|
| 虚表调度 | 带 vtable 的 native/managed 对象 | 读取对象 vtable -> 方法槽位 -> 函数地址 | 类型校验、签名和参数装载 |
| handler 表调度 | 带 handler/vm 调度表的对象 | 按对象类型取 handler -> 解析函数 | handler 表是否重建或校验 |
| 序列化消费 | 响应序列化、错误转换、请求收尾 | 通过属性、handler 或接口方法触发 | 消费前对象是否仍有效 |
| 运行时方法调度 | 解释器或 JIT 的可调用对象 | 类型/class entry 方法表 -> 本地或字节码入口 | class entry 不匹配或校验失败 |
| 容器或字符串伪造 | 后端把消息、字符串或字节容器当对象消费 | 长度、base 或字段换算后进入读取路径 | 长度与真实可读范围不一致 |
| 跨运行时桥接 | managed/native wrapper 对象 | 边界序列化、委托或回调处理 | wrapper 校验、签名和安全检查 |

每个方案必须回答：对象何时放置、触发前哪些字段被读取、方法或 handler 如何指向目标、参数来自哪里、调用后如何观测。缺少任何一环，方案保持 `open`。
