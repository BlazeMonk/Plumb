---
title: "运行时对象伪造误判自查"
doc_class: "pitfall"
owner: "runtime_object_forger"
must_read: true
source: {kind: "manual", ref: "2026-10-28 runtime object correction review", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:runtime_object_forger"}
  misjudge_signals:
    - "通用 object 模板就够";
    - "函数指针即执行";
    - "安置地址不会变化";
    - "存在可以自然触发的调用方"
  contrast_ref: "experts/runtime_object_forger/methodology/investigation_protocol.md"
---

## 正文

| 误判 | 说明 | 修正 |
|---|---|---|
| 模板可跨目标复用 | 字段宽度、类型字段和校验不同 | 从当前 build 还原对象布局 |
| 有函数指针即可调用 | 参数、签名、寄存器和状态校验可能失败 | 证明完整调度语义 |
| 安置天然稳定 | GC、JIT、请求池或 allocator 可能清理数据 | 由 `heap_layout_planner` 给稳定窗口 |
| 虚构自然调用方 | 必须有真实服务入口和消费请求 | 绑定入口、请求周期和调用链 |
| 忽略引用计数 | 调用或清理阶段可能改变计数并析构对象 | 写触发前和触发后状态 |
| class 或 handler 未唯一 | 同名方法可能是 wrapper 或 stub | 由 `binary_symbol_resolver` 交叉验证 |

任一缺位都在报告与索引中标记缺口并转 `binary_exploit_architect` / `dynamic_prober` 补证；合同产物暂存后顶层 `Delivery.status` 填 `complete`（禁填非合同状态词 `open` 或自封 `achieved`）。
