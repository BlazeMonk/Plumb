---
title: "机器触发验证规程"
doc_class: "methodology"
owner: "review_attack_validator"
must_read: true
source: {kind: "manual", ref: "AGENTS.md;expert_io_contracts.md §4.2;expert_module_catalog.md §3.2", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "stage", match: "eq:S14"}
  not_applies:
    - {kind: "expert_class", match: "eq:A"}
  prerequisites:
    - "factory 复位已由 env_restorer 完成"
    - "目标标识、机器实例、环境指纹三件齐备"
    - "每个 point 有点绑定 trigger plan、runner 白名单和观测点"
    - "原始证据或工具工件可读但不包含源专家叙事正文"
  stop_conditions:
    - "复位缺失或指纹漂移 -> blocked，需要 env_restorer"
    - "靶机或路径不可达 -> blocked，登记路径缺口"
    - "凭据不可用 -> inconclusive，禁止断言 no_on_target"
    - "控制对照失败 -> unknown，不得以单次无效观测下结论"
  neighbor_boundary: "env_restorer=提供复位 | dynamic_prober=提供运行计划与线上探针 | review_falsifier=静态反驳 | review_reanalyst=独立重算 | review_oracle=外部意见 | review_severity_ranker=判级 | poc_author=固化脚本 | 本专家=真实机器触发结论"
evidence_required:
  - "每个 point 一行 trigger verdict"
  - "每个 verdict 至少绑定 trigger_result、runlog、对照证据和环境指纹"
validity: {as_of: "2026-10-26", review_by: "2027-04-26", target_range: "当前 target_ref 的机器实例"}
---

## 概述

本规程规定一件事：如何在不污染输入的情况下，在目标机器上证明“这条行为能不能触发”。核心结论只允许三值，均以目标机器为作用域。

## 下一跳

- [技法矩阵](../techniques/applicability_matrix.md) —— 按证据类型选择观测点。
- [误判负样本](../pitfalls/known_misjudgments.md) —— 交付前防错。
- [阅读协议](../common/discipline/reading_protocol.md) —— 证据引用纪律。

## 正文

### 1. 目标绑定与复位

复用环境前必须同时拿到：

1. `target_ref`
2. `lab_instance_ref`
3. `restoration_confirmation.json` 中的 `factory_snapshot_ref`
4. 环境指纹或目标指纹
5. `closed_resources[]`

五件任缺一项，本轮不许执行。绑定不齐时，不得把其他机器、其他版本、其他环境上的结果带入本 point。

### 2. 输入分母

每个待验点必须拥有自己的：

```text
point_id
source_expert_id
claim_id
trigger_plan_ref
baseline_ref
control_ref
valid_credential_ref
expected_signal
evidence_refs
```

不得跨 point 复用结论，也不得把一个 point 的重放结果外推到同类漏洞。

### 3. 重放流程

固定执行六步：

1. 记录目标环境基线。
2. 执行 baseline control，确认观测链路本身有效。
3. 在同一目标实例上触发 point-bound action。
4. 有匹配目标机器的 marker 才能判 `yes_on_target`。
5. 重复至少三次，并检查差分一致。
6. 如果触发失败或结果不稳定，根据控制证据判 `unknown` 或 `no_on_target`。

基线、触发动作、有效凭据三面必须在同一机器实例和同一环境指纹下完成；任何一面漂移，本轮全部作废。

### 4. 判定线

| trigger_result | 判定条件 |
|---|---|
| `yes_on_target` | 当前 target_ref 的机器上出现稳定、可重复、可回放的触发证据，且差分与预期一致 |
| `no_on_target` | 当前机器的执行路径被明确阻断、目标组件不存在、或对照证据稳定推翻可触发性；不允许无观测即写 no |
| `unknown` | 触发途径不可达、凭据不稳定、观测失败、环境漂移、基线失败、控制缺失或其他关键件不齐 |

`yes_on_target` 是机器级确定性结论。它不等于漏洞严重性，也不等于可披露。

### 5. 证据落盘

每个 point 一条：

```json
{
  "point_id": "",
  "source_expert_id": "",
  "claim_id": "",
  "target_ref": "",
  "lab_instance_ref": "",
  "trigger_result": "",
  "replay_count": 0,
  "environment_fingerprint": "",
  "trigger_evidence_ref": "",
  "control_evidence_ref": "",
  "runlog_ref": "",
  "status": "",
  "followup": ""
}
```

`status` 只允许 `achieved`、`partial`、`blocked`、`inconclusive`，表示单点交付状态；机器级判定仍以 `trigger_result` 为准。

每次重放必须保留原始响应、日志、命令引用、时间戳和退出码。没有原始 runlog 的结论一律 `unknown`。

### 6. 报告结构

`out-{session_id}/trigger_report.md` 固定四节：

1. **目标绑定**：`target_ref`、`lab_instance_ref`、factory 快照、环境指纹和本轮执行时间。
2. **判定汇总**：逐点列出 `point_id`、`source_expert_id`、`trigger_result`、重放次数和关键证据引用。
3. **逐点证据**：按 point 说明 trigger、baseline、control 三面差分，并写明结论成立或不成立的原因。
4. **缺口与移交**：列出 `unknown`、环境阻塞和凭据、路径、观测缺口，并指明能补证的专家。

`trigger_report.md` 不得改写 PoC、判级或外推到其他机器。

### 7. 证据与移交

- 如果结果是 `yes_on_target`，交棒给 `review_severity_ranker` 和 `poc_author`。
- 如果是 `unknown`，指明缺的环境、观测点、凭据或控制，并移交给对应执行或拟合专家。
- 如果是 `no_on_target`，必须说明是“只否定在这台机器上触发”，并明确该机器环境的阻断原因。
- 本专家不负责解释其他环境上的可触发性，也不负责修复环境。
