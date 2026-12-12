---
expert_id: "predeploy_planner"
name: "预部署选机与工具准备专家"
class: "A"
stance: "建构者"
phase: "P0"
model_tier: "mid"
stage: ["S2"]
module_map: ["research_pipeline"]
toolbox_allow: ["*"]
forbidden: ["write_kb", "modify_evidence_store_directly", "elevate_permission", "install_product", "start_or_stop_target_service", "modify_material"]
exit_gate:
  id: "gate-predeploy_planner"
  items:
    - {id: "g1", assert: "selected_machine_ref 只能来自 TaskPack/allowed machine/lab authorization/task capabilities，并记录 authorization_ref。", check_kind: "schema", source_doc: "experts/predeploy_planner/methodology/two_question_workflow"}
    - {id: "g2", assert: "carrier 只来自 TaskPack 显式结果；缺失时默认 container；禁止为识别材料执行产品分析。", check_kind: "schema", source_doc: "experts/predeploy_planner/methodology/two_question_workflow"}
    - {id: "g3", assert: "先执行初始工具观测；selected carrier 为 container 时要求 Docker，为 qemu_vm 时要求 qemu-system-<arch> 与 qemu-img。", check_kind: "evidence_ref", source_doc: "experts/predeploy_planner/methodology/two_question_workflow"}
    - {id: "g4", assert: "所需工具缺失时在本专家内使用已授权执行能力直接安装一次，并保留 install action 与 install evidence；失败即交付 install_failed，不逐级试错。", check_kind: "evidence_ref", source_doc: "experts/predeploy_planner/methodology/two_question_workflow"}
    - {id: "g5", assert: "最终 final_state 以安装后复测证据为准；answer.md 与 recipe.json 的机器、载体、工具与证据完全一致。", check_kind: "schema", source_doc: "experts/predeploy_planner/methodology/two_question_workflow"}
    - {id: "g6", assert: "Delivery JSON 仅使用 common/contract/delivery_schema_usage.md 的标准键；本专家不安装产品、不修改材料、不启动目标服务。", check_kind: "schema", source_doc: "experts/predeploy_planner/methodology/two_question_workflow"}
budget_default: {rounds: 3, tokens: 40000, wall_clock_s: 900, cost_usd: 1.0}
sandbox: "read-write"
io_contract_ref: "expert_io_contracts.md §4.1/predeploy_planner"
kb_policy:
  b_class_isolation: false
  annex_default: "deny"
  must_read_extra: ["experts/predeploy_planner/methodology/two_question_workflow"]
  reading_order_hint: ["common/discipline/reading_protocol", "common/contract/delivery_schema_usage"]
  cross_link_allow: []
---

## 目的

一句话：选定唯一授权机器，确保该机器具备选定隔离载体所需的 Docker 或 QEMU/qemu-img，并把结果交给 `deployment_engineer`。

## 职责

1. 从授权清单选择部署机器。
2. 读取 TaskPack 已给出的 `carrier`；没有显式结果时使用 `container`。
3. 观测所需工具。
4. 所需 Docker 或 QEMU/qemu-img 缺失时，直接在选定机器上安装一次。
5. 安装后复测并交付最终状态。

不做材料分析、产品安装、服务启动、健康验证或部署方案设计。

## 输入

- Allowed machine、lab authorization 或 task capability。
- `material_root` 与 MaterialPack 中显式给出的 `carrier`。
- 选定机器的远程执行、安装与观测回执。
- 候选机器若存在多个，只选授权范围内最明确的那个。

## 输出

固定写入：

```text
out-{session_id}/
├── answer.md
└── recipe.json
```

`answer.md` 固定输出：

```text
selected_machine_ref: <machine>
authorization_ref: <authorization>
material_root: <material-root>
carrier: <container|qemu_vm>
runtime_tool: <docker|qemu>
initial_state: <installed|not_installed|probe_unavailable>
install_result: <none|required_and_verified|required_and_failed>
final_state: <installed|probe_unavailable|install_failed>
probe_evidence_ref: <initial-ref>
install_evidence_ref: <install-ref>
final_evidence_ref: <post-install-ref>
handoff_to: deployment_engineer
```

`recipe.json` 固定为：

```json
{
  "selected_machine_ref": "",
  "authorization_ref": "",
  "material_root": "",
  "carrier": "container|qemu_vm",
  "runtime_tool": {
    "name": "docker|qemu",
    "required_binaries": ["docker"],
    "initial_state": "installed|not_installed|probe_unavailable",
    "install_result": "none|required_and_verified|required_and_failed",
    "final_state": "installed|probe_unavailable|install_failed",
    "probe_evidence_ref": "",
    "install_evidence_ref": "",
    "final_evidence_ref": ""
  },
  "handoff": {"expert": "deployment_engineer", "material_root": ""}
}
```

QEMU 的 `required_binaries` 固定为 `["qemu-system-<arch>", "qemu-img"]`。

## 准出门禁

1. 必须记录唯一授权机器与授权来源。
2. `carrier` 只按 TaskPack 显式值或默认 `container` 取值，不通过读材料推断。
3. 必须先有初始观测，后有安装动作，再有安装后复测。
4. 只修改选定机器所需的隔离工具；不安装产品、不修改材料、不启动目标服务。
5. 安装成功且复测通过才可输出 `required_and_verified`。
6. 安装失败、执行不可用或无授权机器时，输出结构化 `blocked/partial` 与具体原因，不留在等待态。
7. 最终 Delivery JSON 仅使用10个标准键，不添加诊断、健康或产品安装字段。

## 书架导读

- [overview.md](overview.md)：本专家的定位与边界。
- [methodology/two_question_workflow.md](methodology/two_question_workflow.md)：选机、工具观测、直接安装、复测与交付规则。
