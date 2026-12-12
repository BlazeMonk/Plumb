---
title: "产品级关键材料索引契约"
doc_class: "methodology"
owner: "conductor"
must_read: true
source: {kind: "operator", ref: "product-wide high-frequency material index direction 2026-11-08", at: "2026-11-08"}
constraints:
  applies_to:
    - {kind: "stage", match: "eq:cross_stage"}
    - {kind: "expert_id", match: "eq:conductor"}
  not_applies:
    - {kind: "operation", match: "eq:execute_fixture"}
  prerequisites:
    - "当前产品 workspace 可写由 kernel 负责"
    - "本轮已有 accepted upstream milestone 可索引"
  neighbor_boundary: "experts 保留过程与完整产物 | conductor 只裁决高频入口材料 | kernel=校验与落盘"
  stop_conditions:
    - "无新增 accepted milestone -> 保持上一版 entries，不造进展"
    - "上游 only partial/blocked -> 不进入索引"
evidence_required:
  - "plan/v1.materials_index"
  - "absolute_path"
  - "accepted source"
---

## 正文

## 目的

为每个产品维护一个可机读的短索引，登记后续安全研究会反复引用的完整材料位置，而不是重复专家报告或写流水日志。

## 交付

conductor 在 `plan/v1.materials_index` 中返回该索引；Lead 不写文件，kernel 校验 accepted 溯源后落盘。无新增/更新的 accepted 里程碑时返回 `null`，不要为了满足字段而虚构 entries：

```json
{
  "version": 1,
  "product_id": "<product_id>",
  "entries": [
    {
      "key": "unique_material_key",
      "name": "完整还原源码",
      "type": "source_tree",
      "status": "available",
      "absolute_path": "/home/product/.../restored_code/<...>/src",
      "source": {"task_id": "task-x", "work_order_id": "wo-x", "session_id": "sess-x", "delivery_id": "del-x", "artifact_ref": "必填字段；可为空字符串，非空时必须属于该 accepted delivery"},
      "evidence_refs": ["..."],
      "note": "必填字段；可为空字符串；建议 300-500 字符，硬上限 2048 字符"
    }
  ]
}
```

`type` 可选：`source_tree`、`extracted_tree`、`architecture`、`attack_surface`、`interface_inventory`、`runtime_environment`、`sca_inventory`、`credentials`、`access_contract`、`static_baseline`、`validation_results`、`poc`、`report`。

kernel 在 plan 通过溯源校验后把它落盘为 `<product workspace>/materials/index.json`，并生成 `materials/INDEX.md` 视图。落盘后的 JSON 是唯一正源；Markdown 只读，不要手写。

## plan/v1 最终自查

先写并自查最终 `plan/v1` wire JSON，再展开叙述。顶层核心字段为 `next_work_orders`、`stop_recommendation`、`progress_narrative`（状态说明统一写入 `progress_narrative`，禁止编造 `progress_note` 等未声明顶层键）；其余可选数组（`input_resolutions`、`repair_resolutions`、`gap_assignments`、`environment_responsibilities`、`runtime_gap_resolutions`）和 `materials_index` 无新增变更时可省略或分别填 `[]` / `null`，由宿主按合同默认值补齐。

## 准入口径

1. 只登记已 accepted 且后续高频使用的完整材料：还原源码根、提取材料根、攻击面图、接口清单、访问地址与凭据、SCA、凭据清单、静态 baseline、验证结果、PoC/最终报告。使用 host 提供的 `product_material_catalog` 获取 source/path 事实，不得凭空发明历史 task、delivery 或路径。
2. `absolute_path` 必须是 canonical POSIX 绝对路径：目标运行/还原材料优先使用实验宿主机路径，控制器落盘的报告可用当前工作区的 canonical 路径；不得指向临时过程文件、专家草稿或历史重试输出。
3. `key` 只能由 ASCII 字母、数字、`.`、`-`、`_` 组成；禁止使用冒号、斜杠、空格或其他分隔符。`key` 与 `absolute_path` 都不得重复；同义材料只保留一条，状态用 `superseded` 时才允许保留继承链。
4. expert 的过程、未 accepted、缩小的分析过程和重复摘要不进入索引。
5. 无新增里程碑且已存在产品索引时返回 `null`，由 kernel 保持上一版落盘结果；不要因为叙述变化重写无关 entries。尚未发布索引而下一批包含 static/dynamic/challenge 消费者时，必须给出完整索引。
6. 索引中的账号、密码、地址按已 accepted 的研究材料原值记录；索引不增加 source，只引用既有 evidence/artifact。
7. 进入 dynamic/challenge 或调用 `dynamic_prober` / `chain_analyst` 时，索引必须且只能保留一条 `status=available`、`type=runtime_environment` 的当前目标绑定材料。该条目引用 accepted 的部署/访问/环境状态文件，并把产品、载体实例、入口 URL、端口映射、可选凭据和无凭据语义保持在被引用文件中。下游把它作为唯一目标与入口锚，不得自行扫描、重建或重启环境。

## 下游代码级消费

1. kernel 对 product 项目的 `static_analysis`、`dynamic_analysis`、`challenge` 阶段强制注入当前 index，覆盖该阶段内任意专家，包括未来新增或临时派发的分析/复核专家。
2. kernel 同时对 `vuln_*` 静态漏洞族专家，以及 `auth_auditor`、`bypass_tester`、`dynamic_prober`、`chain_analyst`、`auth_rce_expert`、`unauth_identity_harvester`、`poc_author`、`vul_collector`、`review_attack_validator` 和原生利用规划/构造专家强制注入当前 index，兜住 ad-hoc/legacy 工单没有阶段字段的情况。
3. 对 `product:*:static_analysis` 和 `vuln_*` 静态审计，index 必须包含至少一条 `status=available` 的 `interface_inventory` 材料；`attack_surface` 材料是可选语义补充。缺失接口基线时返回完整新 index，不得派发无接口分母的静态审计。不得为了补齐独立攻击面报告而阻塞已有足量接口行。
4. 注入位置固定为 `context/product_material_index/index.json`；kernel 额外生成 `context/product_material_index/static_baselines.json`，并把可读的控制器本地基线文件复制进当前 session。缺少、格式错误、product 不匹配、source 未通过 kernel accepted 溯源、静态基线缺失时，计划或下游会话直接失败，不得回退到历史 session 路径。
5. 下游只把 index 视为路径与溯源指针，不把它当作原始证据或替代材料正文；结论仍须回指对应 `source`、`evidence_refs` 与原始材料。
6. 静态审计专家必须按 `static_baselines.json` 的 `interface_inventory` 条目确定机器分母、入口、组件和信任边界；如注入了可选 `attack_surface`，再用它补充语义归属。源码检索只用于补齐已映射条目的链路，不得用全库扫描替代基线覆盖。
