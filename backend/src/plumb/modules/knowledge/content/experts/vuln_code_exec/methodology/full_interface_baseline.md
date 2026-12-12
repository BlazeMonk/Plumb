---
title: "已退役的接口分母模式"
doc_class: "methodology"
owner: "vuln_code_exec"
must_read: false
source: {kind: "manual", ref: "vuln_code_exec/AGENTS.md", at: "2026-11-26"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:vuln_code_exec"}
---

## 退役声明

本文件不再定义 `vuln_code_exec` 的默认准出标准。逐接口全行矩阵曾用于保证入口完整性，但会把不对口的接口分母强加给代码执行专家，导致实际 sink 反向清点被反复打回。

当前唯一权威合同是 [semantic_sink_coverage.md](semantic_sink_coverage.md)：

- 覆盖分母是专家目录冻结的语义 sink unit catalog；
- 每个 sink 类必须全量反向清点，所有命中点必须回溯或登记缺口；
- accepted interface inventory 用于真实入口绑定和 provenance，不是本专家覆盖分母；
- 旧 Model 输出中的接口行不得作为本类 complete 证据。
