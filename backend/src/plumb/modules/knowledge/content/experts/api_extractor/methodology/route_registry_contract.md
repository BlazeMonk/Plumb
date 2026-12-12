---
title: "通用路由注册表契约"
doc_class: "methodology"
owner: "api_extractor"
must_read: true
source: {kind: "manual", ref: "operator ruling 2026-11-14: route registry must be language-agnostic and graph-based", at: "2026-11-14"}
annex: []
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S9"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
  prerequisites:
    - "完整材料、还原代码、配置、反编译/编译产物和运行/网关材料已可读"
    - "api_extractor scripts/route_registry_check.py 可执行"
  stop_conditions:
    - "无法建立 route_registry -> network_interfaces 对账 -> partial"
    - "存在影响路由枚举的 unresolved/duplicate route source -> summary.coverage_state=partial，禁止全量覆盖 complete；阶段 delivery 需按结构化基线合同判断"
    - "协议计数、接口数量和 report stats 不一致 -> partial"
  neighbor_boundary: "arch_analyst=框架拓扑 | code_restorer=框架体和反编译产物 | surface_mapper=暴露面 | dynamic_prober=可达性验证 | 本档=通用注册图和接口清单"
evidence_required:
  - "route_registry.json"
  - "route_registry_check.json"
  - "route_source_candidates.json"
  - "network_interfaces.csv"
  - "analysis_report.md"
  - "API_EXTRACTOR_STATS 行"
validity: {as_of: "2026-11-28", review_by: "2027-02-28", target_range: "任意语言、框架、自研 dispatcher、SOAP/REST/WS/RPC 的接口提取"}
---

## 正文

### 1. 制品结构（O(1) 单指针 + 30 行分片 CSV）

为避免接口量达数千条时大 JSON 反复格式报错或拖慢 Lead 准出，本专家采用与 `code_restorer` 一致的**轻量目录指针交接模式**，向控制面 / Lead **仅提交 1 个约 400 字节的 `interface_location.json`**：

```text
out-{session_id}/
└── interface_location.json
```

具体接口明细留在实验机 `out-{session_id}/interfaces/` 目录下，按 **每 30 条接口一个 CSV** 拆分（`interfaces_0001.csv`、`interfaces_0002.csv`…，固定 10 列；可附带本地 `index.csv` 供下游速查，不提交给 Lead）。不需要向 Lead 解释每个接口如何提取，也不需要再提交 `route_registry.json`、`route_source_candidates.json`、`route_registry_check.json` 或长报告。

`interface_location.json` 固定 9 键（严格 O(1)，禁止嵌入 `shards`/`interfaces`/`candidates` 明细数组）：

```json
{
  "schema": "interface-inventory/v1",
  "inventory_dir_abs": "/abs/path/to/out-{session_id}/interfaces",
  "shard_count": 67,
  "interface_count": 2000,
  "protocol_counts": {"http": 1900, "soap": 80, "ws": 20},
  "sample_interface_id": "api_0001",
  "coverage_state": "partial",
  "open_gaps": ["Portal dynamic registrations require runtime observation"],
  "evidence_refs": ["host-observation-12"]
}
```

交付前在实验机运行 `scripts/shard_and_verify_interfaces.py`（支持 `--from-csv` / `--from-jsonl` 自动切分或 `--verify-dir` 校验），确保每片 ≤ 30 行、10 列合法、全局 `interface_id` 唯一、13 协议族有效且汇总数完全一致；随后仅通过 `plumb_artifact_submit` 提交 `interface_location.json`。

（下文历史五件套 `api-route-registry/v2` 与 `route_registry_check.py` 仅作历史归档兼容，不再作为新交付的强制要求。）

`local_transport_ledger.csv` 是 legacy 可选备注，不进入 interface closure 统计；本轮不做为了补齐该文件而执行的额外探索。


`route_registry.json` 是一个 **语言中立的路由图**，不是某个框架的特判表。它把以下内容连成闭环：

```text
runtime -> route_source -> dispatcher -> interface -> CSV row
```

它不预设 Java、Python、Go、PHP 或 .NET，也不依赖某个版本号。未知语言可以进入同一个结构，要求 `route_kind` 与 `mechanism` 如实描述，无法展开时保持 `unresolved`。

### 1.1 候选注册源台账

`route_source_candidates.json` 由 `scripts/route_source_inventory.py` 生成，定位是**辅助专家提效的补充输入参考**，而非提取主逻辑或封闭分母。专家自主发现的路由来源与多协议接口（无论脚本是否命中）均为一等公民，直接登记到 `route_registry.json` 与 `network_interfaces.csv`。扫描器当前只声明其已实现的适配器；未覆盖的注册机制进入 `scan_gaps`，由专家通过架构分析、定向脚本与三向反查补齐。

每个候选必须获得唯一 disposition：

```text
expanded | excluded | unresolved
```

文本候选按组件、后缀、机制分组；扫描器仅将高信号 Tier-1 机制（声明式路由/RPC/SOAP/WS/GraphQL、高精度注册调用、协议契约、网关配置、网络监听锚点）写入 `route_source_candidates.json`，弱启发式线索（Tier-2）与完整命中保留在私有 `work/route_observations.jsonl` 和 `work/route_inventory_summary.json`。组内所有成员都需通过脚本或结构解析批量处理，禁止把大批可读候选批量标为 `unresolved`；最终文件不得嵌入全文索引、长代码或逐文件执行日志。`scan_gaps` 每项必须补 `status=resolved|excluded|unresolved`、`resolution`、`evidence_refs`；unresolved 另给 `gap_ids` 关联开放的路由枚举缺口。resolved 必须有补充分析证据，不能因零命中、文件遍历成功或候选已处置而自动关闭。对照启动/装配、配置/契约与操作声明，检查无候选的组件。

声明数、命中文件数、注册来源数、操作数分别计数。先批量枚举操作再共享挂载/认证证据；已证明注册的操作不因 bind/auth 属性未知被删。HTTP method 与 path、RPC service/method、GraphQL 根操作、消息 selector 或有限 action 均是外部可区分操作；CSV 沿用现有列，把 method/operation 放进 entry 或简短 notes。静态资源处理器保留匹配规则，静态文件不充作业务 API 数量。

- `expanded` 必须映射到 route_registry 中状态为 expanded 的 route_source。
- `excluded` 必须给出可复核原因与证据，不得删除候选。
- `unresolved` 必须映射到 unresolved route_source、开放 gap 和证据。
- 本地-only、非 HTTP/WS 支撑通道在已读材料中没有产品 handler/action/schema 语义或外部映射时，在候选台账中使用 `excluded` + `closure_reason=local_support_transport_out_of_scope` 一次收口；不需要关联 ledger，也不得把它留成等待 wire 协议逆向的 unresolved route_source。只有读完材料后仍无法排除“本地支撑通道”且确实影响 control-plane 路由枚举时才允许 unresolved。

候选数量不是接口数量。scanner 缺失或解析失败不能被当作全量证明；未适配机制必须留在 `scan_gaps`，后续用其他材料源/运行态观测补齐。交付自检必须调用 checker 的 `--candidates route_source_candidates.json`。

### 2. 顶层字段

```json
{
  "schema": "api-route-registry/v2",
  "runtimes": [...],
  "route_sources": [...],
  "interfaces": [...],
  "unresolved_nodes": [...],
  "release": {...},
  "summary": {...}
}
```

`runtimes` 记录实际识别出的运行时/框架。`route_sources` 记录注册来源。`interfaces` 记录最终并入 CSV 的接口。`unresolved_nodes` 记录所有不能用证据闭合的节点。`release` 记录本阶段交付边界。`summary` 记录机器统计。

`v2` 是当前交付版本，必须包含 `release` 和结构化 `unresolved_nodes`。`v1` 仅用于兼容已归档的历史产物，不承载新的阶段交付语义；新一轮交付不得继续使用 `v1 + release` 的混合格式。

### 2.1 阶段交付与全局闭合分离

接口基线有两层状态：

```json
{
  "release": {
    "stage": "interface_inventory_baseline",
    "delivery_state": "complete|partial|blocked",
    "coverage_state": "complete|partial",
    "allowed_uses": ["static_route_analysis", "surface_mapping"],
    "limitations": ["not_exhaustive", "runtime_binding_incomplete"],
    "gap_ids": [...]
  },
  "summary": {
    "coverage_state": "complete|partial"
  }
}
```

`coverage_state=partial` 是合法交付：它表示当前材料快照内仍有未展开来源或未解析候选，禁止宣称全量闭合。若本轮工单合同是“建立接口基线并把所有候选来源登记到 expanded/excluded/unresolved 三态”，且每个 unresolved gap 均有唯一 ID、影响面、建议 owner capability、所需输出和下一步，则 `release.delivery_state` 可为 `complete`，代表本阶段提取义务完成；否则仍为 `partial/blocked`。这不等价于接口覆盖全局闭合，也不得据此把 unresolved 当作已确认接口。



`release` 是作者侧的阶段边界声明，不是绕过独立复核的门禁；机器只复算其结构一致性。独立复核应检查基线工单义务、候选三态登记和 gap 字段是否真实满足，而不是要求已交付的高质量基线被整单重跑。

下游消费必须匹配 `allowed_uses` 与 `limitations`：

- 注册证据充分、地址属性未知的接口可用于静态路由分析；
- 动态请求生成还必须补齐具体地址、方法、身份和适用访问来源；
- “全量接口已审计”的结论必须等待 `coverage_state=complete`；
- 未解析候选不能计入已确认接口分母，也不能被静默丢弃。

### 3. `route_sources` 必填字段

每个 `route_source[]` 必须包含：

- `route_source_id`
- `runtime_id`
- `source_ref`
- `route_kind`
- `mechanism`
- `closure_status`
- `parent_route_source_id`
- `closure_reason` / `unresolved_kind`（按状态）
- `emitted_interface_ids`（expanded 时必填）

`route_kind` 是通用枚举，可用于任何语言：

```text
servlet, annotation, controller, router, rpc_service, websocket,
soap_service, proxy_route, message_consumer, dispatcher,
dynamic_registration, custom_dispatch, other
```

`mechanism` 描述证据来源，例如：

```text
xml, yaml, json, annotation, decorator, dependency_configuration,
reflection, dynamic_servlet_api, wsdl, proto, codegen, manual_audit
```

不得用“我认得这个框架”替代以上字段。

`parent_route_source_id` 必须显式存在：根 route source 写 `null`；非根 route source 只能引用已存在的 route source ID，禁止自引用和父链环。

### 4. `interfaces` 必填字段

每个 `interfaces[]` 必须包含：

- `interface_id`
- `route_source_ids`
- `transport`
- `application_protocol`
- `bind_evidence_ref`

`transport` 是网络载体，如 `http`、`https`、`tcp`、`unix`。
`application_protocol` 是应用层协议，必须与 `network_interfaces.csv` 的 `protocol` 一致，例如 `http`、`soap`、`ws`、`wss`、`grpc`。

新交付不需要为本地支撑面新增分层字段；普通 route/interface 字段已经足够。历史文件里的 `transport_scope=local_transport` 或 `classification_state=unresolved_local_transport` 只按 legacy 备注读取，不得要求补齐、分类或转成 unresolved 分母。

一个 `route_source` 可以展开多个接口，多个 `route_sources` 也可以指向同一接口；但禁止把 dispatcher/mount 当成叶子接口后不再展开。若无法继续展开，必须写 `closure_status=unresolved`。

### 6. 机器统计行

`analysis_report.md` 中必须包含一行由数值直接生成的机器统计标记：

```text
API_EXTRACTOR_STATS interface_count=271 protocols=http=270,soap=1 unresolved_route_count=0
API_EXTRACTOR_GAP_COUNT open=2
```

`API_EXTRACTOR_GAP_COUNT open=N` 必须由 `route_registry.json` 的 `unresolved_nodes[].status=open` 计数直接生成；`N` 与 `release.gap_ids` 的 IDs 完全一一对应。报告正文声明过的缺口必须作为结构化 gap node 登记，不得只写在自然语言中。

这行不代表全量证明，只代表统计复算。完整证明来自：

```text
route_registry.json -> route_registry_check.json -> network_interfaces.csv -> analysis_report.md
```

`route_registry_check.json` 必须由本专家脚本生成，而不是手写。`local_support_transport_out_of_scope` 不进入 machine route closure 分母；不得通过 `runtime_prerequisite_gaps` 请求运行态协议验证。脚本路径：

其输出 schema 为 `api-route-registry-check/v2`。

```text
backend/src/plumb/modules/knowledge/content/experts/api_extractor/scripts/route_registry_check.py
```

### 7. 机器自检

交付前必须执行：

```text
python3 backend/src/plumb/modules/knowledge/content/experts/api_extractor/scripts/route_registry_check.py \
  out-{session_id}/network_interfaces.csv \
  out-{session_id}/route_registry.json \
  --strict --candidates out-{session_id}/route_source_candidates.json \
  --report out-{session_id}/analysis_report.md \
  --output out-{session_id}/route_registry_check.json
```

`route_registry_check.json` 中 `problems` 为空表示登记图内部一致、统计可复算、release/gap 结构有效；它是本阶段基线可发布的必要条件，不是全量覆盖证明。若存在影响 control-plane 路由枚举的 unresolved route、接口差集、协议差集或报告统计不一致，`summary.coverage_state` 与 `summary.final_state` 必须为 `partial`，并在报告中说明该基线不能作为全量覆盖结论。`local_support_transport_out_of_scope` 不代表 control-plane coverage 缺口；可选 legacy 备注仅用于解释历史材料，不是验收件。

此时 `Delivery.status` 是否能为 `complete` 取决于冻结的本单范围：

1. 工单要求“输出 interface_inventory 基线并闭合候选登记”：所有发现过的 route source 均进入 expanded/excluded/unresolved，且每个 unresolved 都有结构化 gap 与后续 owner 建议，则本单阶段义务可以 complete；Lead 应派发精确补齐任务，不得要求只读提取专家重复全量枚举。
2. 工单要求“证明全量接口完整闭合”：coverage_state 仍为 partial 时本单不能 complete。
3. 工单要求 bind/ingress/auth 的运行态证明：只读 api_extractor 无权限执行目标的运行态或网络验证，这类缺口应在本单启动前由 Lead 按能力分派；已建立的静态证据不得被运行态未验归零。

### 8. 轻量复核

准出仍为原五件套、10 列 CSV、七节报告；不添加覆盖矩阵或逐文件台账作为验收件。报告建议不超过 8 KiB，只给材料边界、机制/协议分布、机器统计、主要缺口和限制。Lead 先读报告与 checker，对主要机制和高影响排除做有限证据核验；不逐行重算 CSV，不重新枚举原始命中。候选索引与展开队列仅由机器和提取专家消费。源/接口双向引用和 scan_gaps 必须先通过严格检查，`problems=[]` 仍不等于语义完整性。
