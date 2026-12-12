---
title: "独立再分析规程"
doc_class: "methodology"
owner: "review_reanalyst"
must_read: true
source: {kind: "manual", ref: "AGENTS.md;expert_io_contracts.md §4.2;expert_module_catalog.md §3.2", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "stage", match: "eq:S14"}
  not_applies:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "expert_class", match: "eq:D"}
    - {kind: "expert_class", match: "eq:E"}
  prerequisites:
    - "TaskPack 提供 target_ref、lab_ref、claim_id、source_expert_id 和材料域"
    - "原始材料可读到源码、配置、制品或运行证据"
    - "输入不含源专家叙事正文或前序复核结论"
    - "reanalysis 分母逐项点名，禁止自扩全部存量"
  stop_conditions: ["材料缺失 -> partial", "必要条件无法判定 -> indeterminate", "输入污染 -> 拒收并登记", "目标与当前 TaskPack 不一致 -> blocked"]
  neighbor_boundary: "kernel=派单与终态 | conductor=分歧仲裁 | review_falsifier=证伪已定结论 | review_oracle=外部第二意见 | review_attack_validator=动态实测 | 本专家=只读重建与分歧登记"
evidence_required:
  - "每个 claim 一行 reanalysis record"
  - "每个结论必有材料位置与原始证据位置"
  - "分歧必须逐条登记，禁止自行裁决"
validity: {as_of: "2026-10-26", review_by: "2027-04-26", target_range: "已点名且能在原始材料面重建的分析对象"}
---

## 概述

本规程定义独立再分析的标准流程：先固定材料面，再从零重建，最后把重建结果与原目标做比对。它不读取前序结论，因此必须依赖原始材料本身。

## 下一跳

- [技法矩阵](../techniques/applicability_matrix.md) —— 依据材料类型选择重建手法。
- [误判负样本](../pitfalls/known_misjudgments.md) —— 防止复读、污染和越权。
- [阅读协议](../common/discipline/reading_protocol.md) —— 证据引用纪律。

## 正文

### 1. 输入固定

1. `target_ref` 与 `lab_ref` 仅用于绑定本次分析，不得切换。
2. 复算对象由 `claim_id` 逐项点名，不是全部候选池。
3. 材料域由 TaskPack 指明，只读该范围内的源码、配置、制品和运行记录。
4. 输入必须零污染：源专家报告正文、前序复核结论、他档 KB、过程摘要一律不得进入。
5. 待复算对象只保留必要信息：`claim_id`、`source_expert_id`、主题、对象类型、证据引用。

### 2. 独立重建流程

1. 先列材料清单，确认证据边界。
2. 根据分析方法从原始材料正向重走，不参考他人推理。
3. 记录每一步的材料位置和证据位置。
4. 形成独立结论，标注 `rebuilt_supported`、`rebuilt_unsupported`、`divergent` 或 `indeterminate`。
5. 与原目标做逻辑一致性比对，检查是否出现不同结论或不同路径。
6. 分歧写 `out-{session_id}/disagreement_log.csv`，只描述差异、依据和影响，不写终裁。
7. 结果统一写入 `out-{session_id}/reanalysis_index.csv`，未覆盖项写入缺口。

### 3. 输出值域

`reanalysis_status` 只取四值：

- `rebuilt_supported`：独立重建后到达类似结论。
- `rebuilt_unsupported`：独立重建后不足以支撑原目标。
- `divergent`：重建结果与原目标存在实质分歧。
- `indeterminate`：证据不足或关键条件无法在静态面判定。

该值域是**复算状态**，不是终局安全结论，不与 `confirmed` 混用。

### 4. 与邻界专家的分界

- `review_falsifier`：攻击既有结论的必要条件。
- `review_reanalyst`：从原始材料重新算一遍。
- `review_oracle`：只针对 handoff 给外部第二意见。
- `review_attack_validator`：执行真实重放，产出机器观察。
- `conductor`：裁决登记后的分歧。
- `retro_adversary`：对复盘判负结论复核。

本专家不得替代上述任何一个位点的职责。

### 5. 合格交付

- 每个 `claim_id` 一行复算记录。
- 每个独立结论至少能回溯到一份原始材料。
- 分歧只写差异和双方证据，不给谁对谁错。
- 材料不足、口径漂移、方法受限必须写入 open items。
- 结果不得自封 `confirmed` 或 `high`。
