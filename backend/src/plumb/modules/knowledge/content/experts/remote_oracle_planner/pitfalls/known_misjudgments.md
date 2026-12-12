---
title: "远程原语观测误判自查"
doc_class: "pitfall"
owner: "remote_oracle_planner"
must_read: true
source: {kind: "manual", ref: "2026-10-28 remote oracle correction review", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:remote_oracle_planner"}
  misjudge_signals:
    - "一个请求能连续推进读写和调用";
    - "崩溃就是成功";
    - "worker 地址必然一致";
    - "远程和本地时序完全相同"
  contrast_ref: "experts/remote_oracle_planner/methodology/investigation_protocol.md"
---

## 正文

| 误判 | 说明 | 修正 |
|---|---|---|
| 单请求包含多个待验状态 | 结果无法归因到具体阶段 | 拆分原子状态并各配对照 |
| 崩溃即证据 | 可能来自负载、代理或其他组件 | 结合安全探测、恢复计数和进程指纹 |
| 忽略 worker 归属 | 请求可能落到不同地址空间 | 建立路由、会话或 worker 绑定后再观测 |
| 地址继承未验证 | fork、重启、JIT 和 loader 都可能改变布局 | 同模型重复观测后再限定作用域 |
| 响应等同内存 | 序列化、转码和截断会修改数据 | 记录编码、边界和重组规则 |
| 本地行为可平移 | 远程认证、进程、预算和恢复不同 | 逐步替换成远程观测计划 |

出现任一信号时，计划降为 `partial`，并补齐对照、预算或运行观测。
