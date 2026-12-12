---
title: "Delivery 与 Lead 准出对齐"
doc_class: "methodology"
owner: "code_restorer"
source: {kind: "manual", ref: "Lead TaskPack/Delivery alignment", at: "2026-11-20"}
must_read: false
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S4"}
    - {kind: "stage", match: "eq:S10"}
  not_applies:
    - {kind: "operation", match: "eq:platform_debug_without_delivery"}
  prerequisites:
    - "当前 TaskPack、acceptance 与 artifact contract 已读"
  stop_conditions:
    - "Delivery 字段缺失或非法 JSON -> blocked/partial"
    - "file-backed artifact 缺当轮 staging receipt -> blocked/partial"
  neighbor_boundary: "Lead=合同与验收 | code_restorer=逐字交付 | kernel=格式校验与终态"
evidence_required:
  - "current_taskpack_reference"
  - "artifact_refs_and_staging_receipts"
  - "coverage_summary"
---

## 正文

## Delivery 与 Lead 准出对齐

- 当前 TaskPack 的 `work_order_id`、`acceptance_items[].id`、`artifact_contract`、`delivery_contract_version` 是唯一合同；本库默认表头、旧会话输出和历史习惯都不是合同。
- 最终回复必须是一个合法 JSON 对象；顶层键按当前合同逐字复制，不少写、不多写、不改拼。常见错拼如 `artifact_regs`、`verdoor`、`self_report` 均不允许。
- `status` 只能写本合同允许的 `complete` / `partial` / `blocked`；`achieved` 只能由 kernel 推导。报告中的 `achieved candidate`、工具输出参数或 artifact 内部状态不得写入 Delivery.status。
- v2/v3 file-backed 产物必须先经 `plumb_artifact_submit` 取得本轮 staging receipt，再写 `artifact_refs`；本轮不存在的 staging ID、旧会话 ID 和目录指针都不能混入。
- 源码本体只落文件并通过 reports/location pointer 外置，不内嵌在 final text 或 `artifacts[].content` 里。
- 没有受信还原工具或关键成员材料时，先发精确 preparation/material/external request；不要把仅有脚本提取的 `src/` 说成完整源码树，也不要用字节码 disassembly 冒充 source_text。报告可以写 `partial coverage`，但 `Delivery.status` 只有在所有当前 acceptance 均已 `met` 时才可写 `complete`。
- 如果当前工单已被标记为 preparation handoff，而缺件尚未解决，禁止把 `findings`、`evidence_produced`、`artifacts` 或 `artifact_refs` 作为研究结论外送。此时先 `blocked`/`partial`，用 `open_items`、`material_dependencies`、`external_input_requests` 或 `runtime_prerequisite_gaps` 精确说明缺什么，并把恢复条件写给 Lead。

