---
title: "堆回收技法与选择矩阵"
doc_class: "technique"
owner: "heap_layout_planner"
must_read: true
source: {kind: "manual", ref: "2026-10-28 heap reclaim technique review", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:heap_layout_planner"}
  prerequisites:
    - "释放、回收、旧消费点和观测点可绑定当前 target 证据"
  falsify_by:
    - "目标分配不进入同一 allocator 大小类别"
    - "释放后对象立即被永久析构或重绑定"
    - "旧引用在重新分配前已被清理"
    - "同 target 指纹重跑时观测差异消失"
  failure_modes:
    - "只看理论大小，忽略 arena、池或线程隔离"
    - "把一次内存命中推广成稳定回收"
    - "用生成假设的同一输入验证假设"
  evidence_required:
    - "reclaim_model"
    - "allocation_sequence"
    - "overlap_offset"
    - "observable_delta"
    - "failure_and_retry_boundary"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "当前目标的堆原语"}
---

## 正文

| 技法 | 适用条件 | 必要证据 | 常见否证 |
|---|---|---|---|
| 同尺寸替换 | 释放后存在输入可控的同大小分配 | allocator 大小类别、分配顺序、旧引用 | 分配进入其他 arena 或线程本地池 |
| 类型替换 | 旧引用仍按原结构读取新对象 | 两个类型布局、字段偏移、触发周期 | 类型校验在读取前生效 |
| 头部或元数据覆盖 | 可覆盖长度、引用计数或索引字段 | 对象头布局、消费者、最小有效值 | 修改后立即被校验或析构 |
| 相邻对象控制 | 越界写入命中稳定邻居 | 相邻对象类型、偏移和写入长度 | 邻居生命周期与目标不同 |
| 长度字段扩展 | 可修改长度或容量并触发读取 | 长度字段偏移、读取边界、响应通道 | 后续复制有独立校验 |
| 批量分配 | 需要提高命中概率 | 分配计数、输入上限、服务期限制 | 引发配额、超时或对象清理 |
| 多候选交替 | 单一对象不稳定 | 候选列表、失败模式和观测判据 | 无重复观测支撑即不可采用 |

技法只作为召回。选择后必须写当前实例的分配顺序、重合字段和验证合同；不能命中的技法写明理由，不得从列表中直接删除。
