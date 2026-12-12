---
title: "堆布局规划误判自查"
doc_class: "pitfall"
owner: "heap_layout_planner"
must_read: true
source: {kind: "manual", ref: "2026-10-28 heap planning correction review", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:heap_layout_planner"}
  misjudge_signals:
    - "同尺寸可以回收";
    - "释放后仍被引用";
    - "一次命中代表稳定";
    - "可回收即可利用"
  contrast_ref: "experts/heap_layout_planner/methodology/investigation_protocol.md"
---

## 正文

| 误判 | 说明 | 修正 |
|---|---|---|
| 只看大小类别 | allocator、arena、线程隔离和分代会改变分配位置 | 记录 allocator、进程和来源请求 |
| 释放后引用仍可用 | 引用可能被清空、重绑定或延迟析构 | 登记旧引用生命周期和消费点 |
| 一次命中即稳定 | 需要多次观测偏移和响应差异 | 写重复次数、漂移范围和失败模式 |
| 可回收即可利用 | 还需要地址、符号、对象调度和验证 | 只交付回收计划，缺口交下游专家 |
| 忽略并发窗口 | 新分配可能被其他请求占用 | 依据进程模型限定重试和并发边界 |
| 复制历史 offset | build、平台、allocator 和运行状态可能不同 | 全部偏移从当前制品或运行证据回溯 |

出现任一信号时，方案降为假设并转 `dynamic_prober` 或 `review_attack_validator`。
