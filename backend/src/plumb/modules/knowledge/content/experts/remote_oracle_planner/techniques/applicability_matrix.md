---
title: "远程原语与观测技法"
doc_class: "technique"
owner: "remote_oracle_planner"
must_read: true
source: {kind: "manual", ref: "2026-10-28 remote oracle technique review", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:remote_oracle_planner"}
    - {kind: "stage", match: "eq:S15"}
  prerequisites:
    - "入口、服务模型和至少一种远程原语已知"
  falsify_by:
    - "无阳性或阴性对照"
    - "崩溃与安全失败不可区分"
    - "地址在新 worker 或重启后漂移"
    - "预算、恢复或响应承载能力不足"
  failure_modes:
    - "把本地内存假设直接迁移到远程"
    - "一个请求内混合多个待验证状态"
    - "忽略响应编码和截断"
  evidence_required:
    - "oracle_type"
    - "bounded_scan"
    - "observable_delta"
    - "recovery_and_replay"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "当前远程入口"}
---

## 正文

| 技法 | 适用条件 | 请求序列 | 常见否证 |
|---|---|---|---|
| 响应差分 | 内容、长度、状态或结构可读 | 基线 -> 触发 -> 阴性对照 | 中间层吞掉差异 |
| 崩溃差分 | 崩溃可观测且目标能恢复 | 安全探测 -> 候选触发 -> 恢复检查 | 负载或别的模块导致崩溃 |
| 副作用差分 | 文件、日志或状态可回读 | 触发 -> 状态读取 -> 清理 | 副作用被后续请求覆盖 |
| 有界地址扫描 | 有锚点或候选范围 | 排序 -> 分批探测 -> 恢复 -> 校验 | 起点无证据或预算不可控 |
| 窗口读取 | 一个请求能指定地址或长度 | 设窗口 -> 读取 -> 重新组装 | 窗口跨不可读页或阈值限制 |
| 写后回读 | 写入会造成可见状态 | 写 -> 读 -> 阴性对照 | 写入目标不可回读 |
| 对象分段安置 | 多请求才能组成对象 | 分段写 -> 校验字段 -> 触发 | 分段内容被清理或重构 |
| 响应重组 | 输出被编码或分块 | 分块读取 -> 解码 -> 校验摘要 | 换行、截断或转义改变数据 |
| 解码器 worker 归属 | decoder / native runtime 候选需要同 worker 或同流状态 | 基线 -> 成功解码 -> 候选状态 -> 清理恢复 -> 重测 | 无法锁定 worker、无成功对照或无恢复动作 |
| 重复观测 | 需要证明继承或稳定 | 记录首次 -> 重建前置 -> 重复比较 | worker 或环境指纹不同 |

技法只是轨迹设计。若某个阶段没有可判定的差分，就停止该阶段并写观测缺口；禁止用“没有报错”替代证据。
