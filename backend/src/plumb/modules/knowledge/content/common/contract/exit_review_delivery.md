---
title: "独立准出核验 Delivery（findings 与 artifact_paths 机器约束）"
owner: "common"
doc_class: "rule"
must_read: false
source: {kind: "manual", ref: "delivery_identity._exit_schema 与 expert_exit_review 实测", at: "2026-11-15"}
evidence_required: ["dl:"]
validity: {as_of: "2026-11-15", review_by: "2027-05-15"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "prefix:"}
  not_applies: []
  enforcement:
    - "kernel_gate:review work order 的 findings/evidence_produced/artifacts/artifact_refs 与 exit_gate_coverage[*].artifact_paths 均 maxItems=0"
    - "kernel_gate:exit_gate_coverage 固定六键"
    - "forbidden:self_declare_achieved"
    - "forbidden:modify_source_delivery"
---

## 正文

## 1. 身份识别

只要 WorkOrder 含有 `exit_review_for`，本会话就是独立准出核验，不是重新研究上游材料的 author。不要把 review work order 当成普通研究工作单。

## 2. Delivery 形状

复核会话仍然必须返回完整、合法的专家 Delivery。即便没有新增发现，键也不能缺失。

```text
findings=[], evidence_produced=[], artifacts=[], artifact_refs=[]
```

`exit_gate_coverage[*]` 必须从原始回复就包含固定六键：

```text
gate_id,item_id,verdict,reason,evidence_refs,artifact_paths
```

machine contract 对 review work order 进一步限制 `artifact_paths=[]`。上游收集产物 ID 与原始观测只能放进 `evidence_refs`，不得伪装成本轮 artifact path、artifact ref 或 source path。

## 3. 复核事实放哪里

- 每个 acceptance 的裁决事实写入对应 `goal_coverage[].reason`。
- 每个准出 item 的复核事实写入对应 `exit_gate_coverage[].reason`。
- 未闭环、需要作者修复或影响最终验收的事项写 `open_items`。
- `findings` 不是 review 的结论字段。把复核文字写入 `findings` 会直接触发 `maxItems=0` 的机器校验失败。
- 不修改 source delivery，不新增 research findings，不自行批准或自封 achieved。

## 4. 收口纪律

- 独立审核不是开放研究。在读取被审文件后，当前审核 turn 必须以完整 Delivery 结束。
- `stage report`、`phase report`、调查计划或“下一步将核验…”都不是准出结论。即使这些消息已被 Lead 确认，也只代表进度，不能替代最终 Delivery。
- 每一项都必判一次；无法核实、材料缺失或权限不足时，对应项写 `unmet` / `unresolved`，并把精确缺口写入 `open_items`，随后仍需完整提交审核结果。
- 允许给出合法的否定结论；不允许因为证据不足而不交付任何结论。

## 5. 格式修复边界

缺失 `findings`、`exit_gate_coverage[*].artifact_paths` 等必填字段的错误，必须由新的实质性 review 回复完整给出。格式补丁不得替模型生成这些语义字段，也不得把空数组作为事实证明为原回复的一部分。
