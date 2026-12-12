---
title: "地址与符号解析误判自查"
doc_class: "pitfall"
owner: "binary_symbol_resolver"
must_read: true
source: {kind: "manual", ref: "2026-10-28 address resolution correction review", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:binary_symbol_resolver"}
  misjudge_signals:
    - "同文件名即同模块";
    - "同符号即同函数";
    - "当前地址跨请求稳定";
    - "公开 exploit offset 可直接复用"
  contrast_ref: "experts/binary_symbol_resolver/methodology/investigation_protocol.md"
---

## 正文

| 误判 | 说明 | 修正 |
|---|---|---|
| 文件名即身份 | 同名文件可能属于不同 build 或路径 | 绑定 hash、build、路径和进程 |
| 符号即最终入口 | wrapper、延迟绑定或运行时补丁会改变目标 | 解析到表项并验证调用语义 |
| 一次地址即稳定 | 地址需要在同一进程模型中重复验证 | 记录进程指纹、worker 归属和重试 |
| 历史可直接套用 | 编译选项、版本和装载布局可能改变 | 仅作候选提示，重新推导 |
| 无锚点即不可利用 | 缺的是解析输入，不是结论 | 交给 `dynamic_prober` 或 `heap_layout_planner` 补锚 |
| 指针聚类必然可靠 | 相邻模块或 wrapper 可能污染聚类 | 与运行映射和符号/导入表交叉 |

出现任一信号时，在 CSV/报告中标记该项缺口并补写可观测的锚点需求；合同产物暂存后顶层 `Delivery.status` 填 `complete`（禁填非合同状态词 `open` 或自封 `achieved`）。
