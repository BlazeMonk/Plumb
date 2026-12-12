---
title: "交付 schema 用法（冻结骨架与常见错法）"
owner: "common"
doc_class: "rule"
must_read: true
source: {kind: "manual", ref: "当前 Delivery wire schema 与 kernel 实测", at: "2026-11-05"}
evidence_required: ["dl:"]
validity: {as_of: "2026-11-05", review_by: "2027-05-01"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "prefix:"}
  not_applies: []
  enforcement:
    - "kernel_gate:schema 合法（frozen + extra=forbid，多一个字段即拒）"
    - "kernel_gate:引用存在性 + 证据存在性"
    - "forbidden:modify_evidence_store_directly"
    - "forbidden:self_declare_achieved"
---

## 正文

## 1. 冻结骨架

最终 expert Delivery 的顶层键以当前 TaskPack / Delivery schema 为准。基础清单是：

```text
work_order_id,status,findings,goal_coverage,open_items,evidence_produced,
material_dependencies,exit_gate_coverage,artifacts,artifact_refs,
external_input_requests,runtime_prerequisite_gaps
```

v3+ 还可包含 `host_control_waits`；某些合同将其设为必填，没有宿主控制事件时必须写 `[]`。deployment_engineer 的一般部署/运行态交付使用业务压缩 envelope：TaskPack 会明确要求必填键仅 `work_order_id,status,goal_coverage,artifact_refs`；其余协议清单允许把空值省略交由 host 处理。除 schema 明确允许的键外，任何 `summary`、`result_summary`、`recommendations`、`meta`、`session_id`、`delivery_id`、`acceptance`、`kb_consumed`、`self_report` 都是错误字段。

## 2. 键的写法

- `work_order_id` 逐字复制 TaskPack。
- `status` 只写 `complete` / `partial` / `blocked`；`achieved` 由 kernel 推导，专家禁止自填。
- `findings` 和 `open_items` 都是字符串数组；每条 `findings` 是一个完整 claim，不拆成对象。
- `goal_coverage` 覆盖当前 `acceptance_items[].id`。每项固定四键：`criterion_id,verdict,evidence_ref,reason`；`verdict` 只用 `met / unmet / unresolved`。
- `evidence_produced` 只放本会话新原始观测，每项固定 `evidence_id,kind,content`。宿主工具已返回的证据只引用，不重复内联。
- `exit_gate_coverage` 逐条覆盖准出门禁，每项固定六键：`gate_id,item_id,verdict,reason,evidence_refs,artifact_paths`。
- `artifacts` 每项固定 `relative_path,media_type,content,evidence_refs`。当前 v3/v4 合同为 **staged-receipts-only**：最终 Delivery 必须写 `artifacts: []`，真实文件只能先通过 artifact staging 工具提交，并把选中的本轮 receipt 写入 `artifact_refs`；不在最终 JSON 内联正文。旧 v2 运行时保留 legacy inline 兼容，不追溯收紧历史记录。
- **路径分层固定**：`relative_path` 是最终被收集/验收的文件名（如 `analysis_report.md`），不包含 `out-{session_id}`、`out/` 或会话 ID；`source.path` 才是远端来源路径，固定使用宿主统一入口 `out/`。专家实际写文件仍走本档 `out-{session_id}` 物理输出目录；宿主保证它与远端 `out/` 指向同一棵输出树，专家不得自建第二棵输出树，也不得把 `out-{session_id}/` 写入 source.path。`exit_gate_coverage[].artifact_paths` 只能填本轮暂存回执返回的 `relative_path`，不得填 `source.path`、目录、归档根或带输出前缀的路径；仅证据可支撑时用 `[]`。若要引用整棵提取树，引用报告/清单文件与证据 ID，禁止把目录、容器根或归档根登记为 `artifact_paths`。
- 不要把“索引文件”当成完整交付，除非专家合同明确采用宿主机材料路径交付：普通制品树仍要求每个真实普通文件交付；extractor 的宿主机代码树则不同，真实的 `host_root` 位于实验宿主机,只需提交 `extraction_location.json` 与 compact manifest,不逐文件登记 artifact。禁止用 zip/tar 根、目录或 manifest 行伪装成普通 `relative_path`。
- `material_dependencies` 只用于无法由本会话修复且必须显式等待的上游缺件；平时写 `[]`。
- `external_input_requests` 只用于必须由外部 owner 补充的输入，每项固定 `criterion_ids,exit_gate_item_ids,reason,required_input,evidence_refs`；平时写 `[]`。
- `external_input_requests[].criterion_ids` / `exit_gate_item_ids` 只能引用当前 authors 在 `goal_coverage` / `exit_gate_coverage` 里标为 `unmet` 或 `unresolved` 的条目，不要把同一条 request 同时关联到已判 `met` 的条目；若同一个缺口还涉及其他已 `met` 的检查，请把外部输入请求拆到仍待判定的检查上，或在 `reason` 里说明关系，而不要把 `met` 一起引用。
- `runtime_prerequisite_gaps` 只用于目标运行态前置缺口，每项固定 `gap_id,condition_kind,target_instance_ref,observed_state,criterion_ids,exit_gate_item_ids,evidence_refs,suggested_owner_expert_id,minimum_unlock_condition`；平时写 `[]`。它表达“consumer 当前无法安全开展指定动作”，不表达“必须等待用户”。`suggested_owner_expert_id` 只是 routing 建议；真正派单仍由 Lead/kernel 完成。
- `runtime_prerequisite_gaps[].condition_kind` 使用裸枚举 `missing_listener / missing_route / binding_failure / missing_login_context / missing_business_context / missing_lifecycle_input / product_form_not_supported / other_runtime_condition`。所有 `criterion_ids` / `exit_gate_item_ids` 必须指向当前 `unmet/unresolved` 检查；`evidence_refs` 必须引用本轮真实观测。
- `external_input_requests` 只用于**必须由外部 owner 补充**的硬输入；公网/厂商情报缺失不属于这一类。若公开情报不可得，交付应写 `partial + open_items`，让后续专家继续使用内部证据；不能把它变成阻塞全流程的等待点。
- Plumb 内部的 Lead 影响判断、执行通道门禁或环境变更授权**都不是外部 owner 输入**。遇到目标环境导入/创建/启动等动作被内核门禁拒绝时，`external_input_requests` 必须为空；把精确差异写入 `open_items` 并按本工单事实返回 `blocked/partial`。后续由 Lead 基于结果生成显式 replacement/delegation，不应该把人为审批伪装成用户材料。

## 3. 证据与产物

- `goal_coverage[].evidence_ref` 与 `exit_gate_coverage[].evidence_refs` 使用证据库裸 ID，不加 `ev:` 前缀。
- `runtime_prerequisite_gaps[].evidence_refs` 与其他 evidence 字段一样，只允许引用**当前 task EvidenceStore 中可见的 ID，或本轮 `evidence_produced`**。上游 `code_restorer` / extractor 的 evidence ID 只有在被宿主物化为当前 task 可用的 evidence/receipt 后，才能以当前 task 的证据身份引用；否则只能写入 provenance/material index，不能原样填入当前 Delivery 的 evidence 字段。
- 报告、CSV、JSON 是交付产物，不是原始证据；产物自身不能自证研究事实，必须引用原始观测。
- 产物内容必须完整 UTF-8 正文，不能只写标题、表头、空对象或占位符。
- v3/v4 产物必须先通过暂存工具提交，再把本轮/本 logical delivery 选中的 staging ID 写进 `artifact_refs`；网络安全地引用文件路由即可，历史会话或重复修订的暂存 ID 不能同时复用。
- file-backed 产物必须写成 `source={kind,path,source_ref,expected_bytes,expected_sha256}`；`kind/path/source_ref/expected_bytes/expected_sha256` 禁止被平铺到工具顶层。若收到 `extra [...]`，优先检查字段嵌套层级，而不是研究内容缺失。
- calling `plumb_artifact_submit` 时，顶层 `relative_path/media_type/evidence_refs` 与嵌套 `source` 是同一份调用的四个组成部分；不得只提交 `source`，也不得把 `evidence_refs` 或 `media_type` 遗漏到工具顶层之外。若一次调用缺少其中任一项，host 会直接拒绝，不会进入文件内容校验。
- Plumb 交付通道仅用于报告、清单和位置指针等轻量文本制品。extract 后端代码/配置树必须先落盘宿主机；机器材料路径合同只提交 `extraction_location.json`，不得把代码包或包内文件转成模型制品。
- 字段名必须精确写 `artifact_refs`；`artifact_regs` 等同义、错拼或变体字段都是非法 wire 字段。
- 排除/缺口复核按 scope 而不是按 manifest 行机械拆分。验收关注精确 scope、来源身份、组件类别、理由和分类证据；一次原始观察可支持多个行。缺少独立过程回执但存在等效原始证据证明目标内容已保留时，不得仅因回执数量驳回；确认内容遗漏时才要求补包或更新归档。
- 修复/重派可以复用旧交付材料，但不能把旧会话身份当作当前交付身份。宿主机材料回执中的 `archive_path` 必须描述真实字节的当前位置；需要表达生产者差异时使用 `archive_receipt_ref`、`producer_session_id`，历史字节路径另加 `reuse_of_delivery_id` 指向真实 accepted delivery。不要通过猜测或直接替换 `sess-*` 字符串制造身份，也不要把复用解读为继承旧验收结论。会话敏感报告/清单中的当前输出位置必须能被实际回执证明；无法证明本档身份时保持 `partial`/`blocked`，不得声明 `complete`。

## 4. 常见错法

- 忘写等值为空的数组。
- 复制上一轮或别的专家的顶层键。
- `goal_coverage` 增加 `c1dup_note` 之类重复项或自造 ID。
- 直接写 `status: achieved`；或不满足 `met` 时仍写 `complete`。
- 制品、函数名、页码或 CSV 列写不完整；Markdown 段落数或 CSV 列数与合同不一致。
- 事实只写入产物文件，而没有映射到 `findings`、`coverage reason` 与原始证据。
- 修复或重派时仅替换 Delivery 外壳，却让报告正文仍指向旧会话输出目录。
- 把 `artifact_refs` 错写成 `artifact_regs` 或其他近义字段。
- `status` 直接复用 artifact 内部结论词，例如 `candidate`、`refuted`、`not_ready`。这些词应写入各自产物约定字段。

## 5. 交付前自检

1. 复查 TaskPack 的 `work_order_id` 与全部 `acceptance_items[].id`。
2. 顶层键恰好等于当前 TaskPack / Delivery schema 的冻结清单。
3. 每个 acceptance 恰好一条 `goal_coverage`，每个准出 item 恰好一条 `exit_gate_coverage`。
4. 每个 `met` 至少引用一个存在的原始证据 ID；未满足项保留缺口。
5. v3/v4 交付为 `artifacts: []`，`artifact_refs` 完整、唯一且来自本轮/本 logical delivery 暂存回执；最终 JSON 只承载 compact 结论、coverage 和文件引用，不携带 Markdown、CSV、代码或二进制正文；不得在 `artifacts` 里手写 `staged:out/...;bytes=...;sha256=...` 之类描述。
6. 修复/重派产物时，当前报告/清单的身份、输出路径与 lineage 映射已归属本档；旧会话只作为来源或历史出现。
7. 最终返回一个合法 JSON 对象，不返回 Markdown、多对象流、半截文本或额外包装。
