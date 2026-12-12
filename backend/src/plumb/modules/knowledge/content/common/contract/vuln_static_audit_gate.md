---
title: "vuln_* 静态审计机器合同 v1"
owner: "common"
doc_class: "rule"
must_read: false
source: {kind: "manual", ref: "2026-11-11 运营裁定：静态审计不能只靠自然语言约束；kernel 为新 vuln work order 绑定 static_audit/v1；通用跨制品校验由 kernel gate 执行，专家特有 class_state/result 约束由各专家 scripts/static_audit_check.py 执行", at: "2026-11-11"}
validity: {as_of: "2026-11-11", review_by: "2027-05-11"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "prefix:vuln_"}
  enforcement:
    - "kernel_gate:work order artifact_contract.static_audit 存在时必检"
    - "kernel_gate:coverage_matrix.csv 表头必须与 artifact_contract.csv_columns 完全一致"
    - "kernel_gate:coverage_reconciliation.json 独立复算身份与计数"
    - "kernel_gate:points 候选必须六件套闭合且反向链可对账"
    - "expert_script:experts/<expert_id>/scripts/static_audit_check.py"
---

## 正文

**适用与边界**：本合同只在 TaskPack 的 `artifact_contract.static_audit` 存在时生效；老工单不回溯重检。kernel 只验证据模型能否支撑覆盖声明，不判候选成立、不生成反向链、不替代独立 review。合法 partial 仍因未满足要求完整性的工单验收规则而失败。
**验收分层（`acceptance_profile=static-audit-core-v1`）**：静态审计 Lead 准出只把影响结论和下游消费的机器问题作为阻塞项，重点是两类：

1. 覆盖完整性：专家声明的 `required_sub_item_ids`/method families/语义单元每个都有且仅有一条真实闭环行，缺失、重复、未知、伪造、未闭合或 conclusion 与矩阵矛盾均阻塞。
2. 候选漏洞可用性：每个 candidate 独立给出稳定身份、入口/coverage 映射、入口或符号、用户控制输入、sink/执行原语、触发方式或前置、认证前置、证据引用，且与矩阵和报告计数/结论一致。

旧 frozen 工单没有该 profile 时保持原有准出行为，包括 array-only baselines、矩阵身份精确一致和旧的空控制 contradiction 规则。

**轻量目录评审（`review_mode=catalog-delivery-v1`）**：宿主把新普通静态审计工单冻结为目录/检查点口径。Lead/Conductor 的独立评审只消费宿主机器 checker 结果、轻量 Delivery/v3、被收集的静态制品和冻结 coverage projection，判断每个声明目录项是否闭合、候选/计数/开放缺口是否一致、制品引用是否可下游消费。评审不得重新审计源码、比较其他专家历史字节、扩大接口分母、要求动态验证才接受静态候选，也不得把 `delivery_repair` 的范围外不变量施加到普通静态审计；零候选但目录完整闭合可以 accepted。该 mode 由宿主绑定，作者不能从 Delivery 声明或修改；历史 contract 无该字段时保持原有评审行为。轻量评审的模型会话 wall-clock deadline 为 300 秒，超时记录为评审执行未完成，不自动 accepted，也不触发源码重审。
固定 Markdown 标题和 chain 模板措辞只有当结构化候选核心已完整（所有核心字符串 strip 后非空）时属于**advisory**；单成员 group binding mismatch 不能导致消息传播，也属于**advisory**，多成员组 retain blocking。执行引擎版本溯源细节可 advisory，但其存在时仍必须保留结构化 `execution_identity`。gate 保留 `issue_severity=advisory` 供诊断和后续归一，不得单独把已完整表达研究结论的交付判为 partial。缺失刚列出的候选核心信息仍然阻塞。`baselines` 可使用数组或具名 ref 对象；具名对象中的 `interface_inventory_ref` 是权威接口 provenance，缺失或无效时阻塞，即使存在 accepted `attack_surface`。只有当同时存在 accepted、类型为 `interface_inventory` 的权威入口，且额外项明确为 `attack_surface_ref` 这类非权威语义附件时，未接受的附加项才是 `point.baseline_extra` advisory；该 role 由机器解析具名对象的宿主键得到，不信任作者写入的任何内建 role 字段。`blocking_controls=[]` 时只要给出具体非空 `blocking_controls_absence_reason`，并保持 `blocking_control_coverage=covered`，在 core profile 下不构成 auth contradiction。


**基线 B**：分母优先从 host 绑定的 `materials/index.json` 读取 `status=available` 的 accepted `interface_inventory` 真实身份；accepted `attack_surface` 行用来补充组件/信任域语义，不得因缺失独立 `attack_surface` 行而把完整接口行降级为 unresolved。`status=superseded`/`unavailable` 只能作历史对照，不得进入审计分母、遗漏差集或 materials 快照哈希。身份写为 `{"key":..., "identifier":...}`。矩阵身份 M 必须是 B 的子集；共井/多入口不能补造新 identity，只能用同一 identity 下 `coverage_id` 分行或 `sub_item_id` 表达。

**宿主指定子集**：若 Work Order 的 `artifact_contract.static_audit.assigned_baseline_identities` 非空，B 只包含这些已在 materials/index 中存在的身份；该子集是本工单的完整分母，gate 不再用未分配身份扩大遗漏差集。该字段只能由宿主/调试入口显式绑定，不来自专家交付或自然语言推断；每个条目必须保留 `{key,identifier}`，禁止只提交裸 identifier。若为空或缺失，B 仍是全量 published baseline。

**语义覆盖（专家自有验收单位）**：若专家 frontmatter 声明 `static_audit_coverage.unit=method_family` 或 `semantic_unit`，本工单以该专家知识库冻结的语义单元为覆盖主体，不把接口清单当作完整分母。`method_family` 适合以通用绕过方法族为准出单位（例如 `vuln_route_bypass`）；`semantic_unit` 适合以专家自有漏洞面/sink 分子类为准出单位（例如 `vuln_code_exec` 以 Known sink classes 为分母）。宿主在 binding 时从 accepted `interface_inventory` 选择 **一个真实、确定性的 provenance anchor**，并把 `assigned_baseline_identities` 固化为该 anchor，同时记录 `provenance_anchor_role=provenance_only`；该 anchor 只承载材料 lineage，不代表某个接口必然适用所有语义单元。`required_sub_item_ids` 必须是一组唯一、确定的专家目录内 catalog ID；每个 ID 在矩阵中必须有且仅有一行，缺失、重复、空值或未知 ID 均为机器错误。共享身份计数仍以 **该 anchor 的单 identity** 为口径；语义 coverage 在 `analysis_report.md` 中单独输出 `semantic_unit_denominator`、`semantic_unit_closed_count`、`semantic_unit_analysis_status`，不把接口/身份分母当作语义完成度。当多个 published `interface_inventory` 的身份集合完全一致时，宿主可按 key 字典序选择其中一个 archive 生成该 provenance-only anchor；当身份集合不同时工单必须 blocked，显式要求宿主/Lead派出 assignment，不得隐式丢弃任何差异。专家仍需按完整源码/配置证据判断每个语义单元；不得把 anchor sole evidence、一枚代表性发现、或全量接口补行当作语义覆盖。

**coverage_matrix.csv 必用表头**：

```csv
coverage_id,baseline_key,baseline_identifier,sub_item_id,row_locator,group_id,analysis_state,result,trace_ref,class_state,class_reason,evidence_refs,point_ids,gap_ids,unresolved_reason,makeup_owner,next_step
```

- `coverage_id`=本交付唯一；`sub_item_id`=同一基线 identity 内的分析单元。
- `analysis_state`: `not_analyzed` 只能配 `result=unresolved` 且挂 gap；`static_unknown` 也只能 `unresolved` 且已到真实停止点并挂 gap；两者都不得包装成否证。
- `analyzed` 必须挂 `trace_ref`。`candidate` 必须挂 `point_ids`，且只允许 `not_applicable/refuted/candidate` 三种闭环结果。
- `not_applicable` 必须来自真实实现位置和本类不适用语义，写 `class_statement`/`class_reason`，禁止只写“未命中”。
- `evidence_refs`、`point_ids`、`gap_ids` 是 JSON 字符串数组。空数组是显式值。

**coverage_reconciliation.json** 固定骨架：

```json
{
  "schema": "vuln-static-audit/v1",
  "traces": [{"trace_id":"t1","kind":"reverse_trace|applicability_trace","stop_state":"entry|unreachable|blocked|static_unknown|not_applicable","hops":[{"location":"file:line|config:key","action":"真实控制/数据语义"}],"entry_refs":[{"key":"K","identifier":"I"}],"gap_ids":[]}],
  "groups": [{"group_id":"g1","member_coverage_ids":[],"trace_ref":"t1","equivalence_conditions":[],"member_bindings":{},"exceptions":[]}],
  "gaps": [{"gap_id":"gap1","kind":"not_analyzed|source_unavailable|unresolved_dispatch|baseline_gap","affected_coverage_ids":[],"reason":"specific blocker","next_action":"next owner/action","owner":"expert_id","blocks_closure":true}],
  "declared_summary": {}
}
```

- trace 不得停在 handler/facade/DAO/注解后；`entry` 必须映射 accepted baseline；`blocked`/`static_unknown` 必挂真实 gap。从本类 sink 反向追踪时穿过 command factory、facade、event/job/plugin dispatcher、template/expression engine 或其他框架中介不视为入口定位完成；最终必须回填到 accepted entry identity。
- 分组结论必须列全成员；每个成员入组、等效条件和例外可对账；没有成员绑定的“共享控制”不能扩大适用。**等效条件必须是强等效**：同一注册文件、同一 source_path、同一组件或同一路由族只能用于索引和整理，不得作为负结论继承依据；只有解析到同一具体 handler/controller/operation，且内部没有 route/method/action/schema/template/language/engine/subcommand 分叉，才可共享结论。任一成员存在独立 sink 路径时必须在 `exceptions` 拆出，不得让其他成员或组级结论覆盖它。
- auth、login、filter、CSRF、bind/network scope 或 by-design 管理入口只能进入 `blocking_controls`/`auth_precondition` 与后续验证交接，不能作为 `refuted`/`not_applicable` 的结果依据。存在 source→sink 链时保持 candidate；可达性、绕过和最终 exploitability 由后续专家处理。
- `same-host-only`、loopback、localhost、Unix socket、容器内同主机连接、无网关映射、内网-only 或 unreachable-by-default 都是**利用/验证前置条件**，不是静态漏洞类的排除或否证依据。若入口基线已登记这些入口，必须在审计分母中保留；存在本类 source→sink 链时输出 candidate，并把 bind/ingress、网络来源、授权来源、必要前置状态写入 `auth_precondition`、`trigger_preconditions`、`blocking_controls`。可达性证据不足不能静默删除入口：HTTP/协议入口没有完整外部 ingress 映射时保留入口并登记 reachability open_item；后续 `dynamic_prober`、`chain_analyst` 或部署/链路专家负责组合可达性和绕过。
- `coverage_matrix.csv` 的 `group_id`、`coverage_reconciliation.json` 的 `groups[].group_id` 与 `member_coverage_ids` 必须三方字面一致；不允许同一组在矩阵与 reconciliation 使用不同前缀或编号；`member_bindings` 的键必须是该组真实 `coverage_id`，不得使用 baseline identifier 或接口 ID 替代。
- `declared_summary` 必须给出：`baseline_identity_count`, `matrix_identity_count`, `missing_identity_count`, `synthetic_identity_count`, `analyzed_identity_count`, `closed_identity_count`, `unresolved_row_count`, `candidate_point_count`。这些值由 kernel 独立复算。

**analysis_report.md** 顶部必须有一个具名 JSON 结论块：

````markdown
```json static-audit-summary
{"schema":"vuln-static-audit/v1","vulnerability_found":"yes|no|partial","vulnerability_count":0,"confirmed_vulnerability_count":0,"full_analysis_status":"complete|partial|blocked","interface_analysis_status":"0/0","interface_denominator":0,"interface_closed_count":0,"semantic_unit_analysis_status":"18/18","semantic_unit_denominator":18,"semantic_unit_closed_count":18,"non_interface_surface_analysis_status":"0/0 or blocker","top_gaps":[]}
```
````

`full_analysis_status=complete` 必须等价于 `declared_summary` 闭合：无 missing/synthetic/unresolved、所有 B identity 闭环、无 blocking gap。语义覆盖工单还必须让 `semantic_unit_analysis_status` 达到 `N/N`，且专家本地 checker 验证每个单元的完整反向清点证据。零候选但覆盖缺口存在时不得写 complete；存在 blocking gap 必列 `top_gaps`。

**method_family/semantic_unit 工单的示例口径**：假设宿主绑定一个 provenance anchor，`mf01...mf12` 中只有 1 个方法族闭环、11 个保留 `unresolved`，正确结论块是：

```json
{
  "interface_denominator": 1,
  "interface_closed_count": 0,
  "interface_analysis_status": "0/1",
  "semantic_unit_denominator": 12,
  "semantic_unit_closed_count": 1,
  "semantic_unit_analysis_status": "1/12",
  "full_analysis_status": "partial"
}
```

这里 `interface_denominator=1` 表示 accepted provenance anchor 的身份数，不表示接口清单总行数；`semantic_unit_closed_count=1` 只统计 `analysis_state=analyzed` 且 `result` 已闭环的语义单元。一处登记为 12 行不等于闭环 12 个单位，都必须由具体 gap 表达。

**候选 point**：继续遵守共享逐点六件套。`point.json` 必须新增：`coverage_ids[]`、`expert_class_state`、`baselines[]或对象映射`、`trace_ref`、`blocking_controls[]`、`blocking_control_coverage`；无控制时必须给 `blocking_controls_absence_reason`，不得让空数组伪装成已覆盖。目录名必须等于 `point_id`。六件套含 `audit_report.md`、`request.burp`（或编号请求）、`trigger.md`、`chain.md`、`expected_response.md`、`point.json`；`chain.md` 必须含 `reverse_trace`。候选的 trace 必须和矩阵行、`coverage_ids` 双向一致。

**Delivery 状态分层**：Delivery 顶层 `status` 只表达本执行是否产出了完整结构化交付；审计覆盖完成度由 `analysis_report.md` 的 `full_analysis_status`、reconciliation gaps、`top_gaps` 与 `open_items` 表达。合法 partial 覆盖不得把顶层 status 写成 `partial`，除非本执行确实无法完成当前可交付部分。

**标准 CSV 生成规则**：需要生成 `coverage_matrix.csv` 或其它静态结构表时，必须先产出完整结构化 JSONL 记录，再用 `common/scripts/generate_static_delivery.py` 或等价的 `csv.DictWriter` 序列化器生成最终 CSV；禁止手写逗号拼接、禁止吞掉引号/换行/逗号/中文等特殊字符。该脚本只是确定性格式工具，不补结论、不加重、不删行、不改任何研究身份；生成后必须严格回读校验，再交给 `plumb_artifact_submit`。如果宿主返回 `artifact_validation_failed`，只允许根据 structured diagnostics 修正输入记录并重新生成，不允许原样重提或手工修饰坏 CSV。

**机械归一规则**：继承或返工旧 static-audit 文件时，优先按 retry feedback 的 machine check 逐字段修复。`common/scripts/normalize_static_delivery.py` 只是知识库中的确定性格式参考，可用 `plumb_session_read` 阅读；它不是远端实验机 `/home/product` 里的可执行文件，禁止为它调用 `plumb_lab_upload`、在远端搜索它、或用寻找脚本替代具体修复。归一不得提升 result、补造证据、改变 not_analyzed、发明入口 trace 或替代专家本地 checker；宿主 gate 最终裁决不变。

**本地 context 边界**：`context/**` 与 `inputs/**` 是本 Session 的宿主只读材料。它们显示出的本地绝对路径不会同步到 `/home/product`，也不是 `plumb_lab_run` 的 path/cwd 或 `plumb_lab_upload` 的 valid target。需要读取这些基线、报告或输入时使用 `plumb_session_read`；远端命令只能使用 taskpack/observation 中已经给出的远端绝对路径或 canonical source root.

**专家本地 checker**：每档唯一脚本 `experts/<expert_id>/scripts/static_audit_check.py`，保存本类 `class_state` 值域、状态×结果组合、候选 `expert_class_state` 对账与本类特定的薄语义约束。脚本由 kernel 用 work order 中记录的 SHA-256 固定加载；它不得访问会话外文件、不得改证据、不得替专家补内容。通用跨制品结构、目录与业务流程固定不增加；每个专家需要更新本类语义时只改本目录这个薄脚本。
