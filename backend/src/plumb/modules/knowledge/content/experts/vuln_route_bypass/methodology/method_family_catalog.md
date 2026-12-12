---
title: "路由绕过方法族目录（跨到非预期路由的通用机制）"
doc_class: "methodology"
owner: "vuln_route_bypass"
must_read: false
source: {kind: "manual", ref: "route-bypass miss-pattern retroanalysis · access-plane/dispatch-plane semantic delta · 十二招技法矩阵", at: "2026-11-13"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  prerequisites:
    - "能读到至少一条访问控制声明/内部路由约束，以及至少一条路由或派发语义"
    - "接口清单、攻击面清单、其他专家产物只是候选线索，不是本档分母"
  stop_conditions:
    - "无法静态确认访问层或派发层语义时输出 partial/blocked 并登记待补材料，禁止用接口清单凑数"
    - "只推导出字符串变体、但无法说明它能跨越访问 scope 或到达另一路由族时，降级为 unresolved"
  neighbor_boundary: "api_extractor=入口线索 | surface_mapper=暴露面线索 | vuln_http_protocol=协议帧/头解析本体 | auth_auditor=认证流程本体 | vuln_code_exec/vuln_file_access/vuln_ssrf/vuln_admin_surface=后续 sink/影响面结论 | dynamic_prober=行为验证；本档输出跨路由访问的方法族，不宣称具体接口被利用或漏洞成立"
---

## 目的

本专家的第一性产出是：**在什么路由/访问控制语义下，请求可以从 `gate scope A` 跨到 `dispatch scope B`**。换言之，它审计的是“跨 scope 的方法族”，不是“逐个审计所有 API”。

因此本档禁止两类偏差：

1. **接口清单偏差**：把 API 清单当路由全集，或要求本档给每个接口一处一行全量审计；
2. **语言/框架偏差**：把某一种框架函数、路径写法或容器概念固化为唯一方法。

本档只需要为每个候选方法族提供清楚的语义对照，必要时用**一个代表性 witness** 证明它在当前系统中不是空泛假设。witness 只是说明体，不是具体的接口漏洞判定。

## 1. 双平面模型

把所有 HTTP/反向代理/路由/中间件/网关抽象成两个平面：

```text
Access plane A:
  读取某个请求视图，判断请求是否属于授权 scope、免验 scope、白名单 scope、
  或某个受保护资源类。

Dispatch plane D:
  读取一个可能相同、也可能不同的请求视图，把请求解析到实际路由、handler、
  route class、静态资源、转发目标或重写目标。
```

一个路由绕过方法是满足下面四条件的语义差异：

```text
1. R 是可构造的请求类或请求变换；
2. A(R) 会被判定为允许、免验、落入白名单或不受当前门约束；
3. D(R 或 transform(R)) 解析到 route class T；
4. T 落在 A 声明的 scope 之外，或 T 的保护声明与 A 的判断不在同一抽象层。
```

核心公式：

```text
BypassMethod =
  (AccessView / AccessMatcher,
   DispatchView / DispatchMatcher,
   RequestTransformation,
   CrossedScope)
```

这个公式比“找到某个具体接口”更通用：A 与 D 可以来自任何语言或平台，包括中间件、router tree、reverse proxy、gateway、静态资源映射、函数路由表、配置驱动路由、消息 handler 等非 API 入口。

## 2. 方法族

方法族必须从当前系统的真实读取、解码、匹配、重写和派发语义推导。以下是通用推导轴，不是固定 payload 清单，也不假设任何语言。

### 2.1 视图差异族

关注 A 与 D 不是同一视图：

- raw target 与 decoded target；
- percent-decode 发生在门前还是门后；
- 冻结序列、规范化函数、casefold、URL 聚合等是否只在某一侧；
- 空 segment、重复 separator、尾缀、relative segment 的处理次序；
- request path 与 forwarded/internal path 的差异。

产物要求：写清楚两侧读的是哪个 abstract view，以及哪个变换发生在哪一侧。

### 2.2 匹配锚定族

关注同一字符串在不同语义下的归属不同：

- substring 与 segment prefix 不一并列；
- endsWith / contains / regex 未锚定；
- tail token、path parameter、matrix parameter 被保留但 scope comparison 不保留；
- base path、context path、vhost、alias、mount point 被一侧忽略；
- case-normalized 与 byte-exact 并列。

产物要求：给出 matcher 语义，而不是只有具体 payload。

### 2.3 Scope/Route 集合差异族

关注白名单或免验集合与可达路由集合不等：

- allow scope 覆盖面大于预期；
- protected 汇总规则没有覆盖低层 route；
- gateway 只拦 API 前缀，而后端 router 另有 route family；
- static、debug、health、hook、queue、scheduler、IPC 等**非 API 派发面**落在 allow scope 中；
- catch-all、default route、fallback 或错误页 handler 有副作用。

产物要求：说明被允许的 route family 与预期保护 route family 的集合差异。不需要枚举每个接口。

### 2.4 变换与二次派发族

关注前一层变换后的目标：

- rewrite / internal forward / include / dispatch 到新路径；
- wildcard 或 controller direct route；
- proxy to backend 时把 query、path、scheme、method 改写；
- error handler / redirect handler 触发二次路由；
- message queue、job、agent callback 等把 HTTP 输入转入非 HTTP handler。

产物要求：写出变换前后的 route class，以及哪一层执行该变换。

### 2.5 方法/元数据选择族

关注 scope 由非 path 元数据决定：

- verb allowlist 与路由 handler 支持方法不一致；
- host、scheme、port、header、tenant key、consumer group、状态标记导向不同 route family；
- OPTIONS、HEAD、upgrade、callback、subscribe 等语义被一层放行、另一层接出；
- 同一入口按 content-type、language 或 version 选择另一个 handler。

产物要求：说明选择字段、默认值和 fallback。

### 2.6 层序与默认策略族

关注多层的默认值和先后顺序：

- 先 allow 后 deny，或反过来；
- first-match、best-match、longest-prefix、extension-match 不一致；
- 缺省配置补齐了 route 默认放行；
- proxy 或框架层的全球化/品牌/本地化/fallback 改变了 scope；
- route override 文件或最终合并顺序。

（如果本地产生平台差异，一律用本系统真实源码/config 依据替换。）

产物要求：明确层序、默认态和每层实际覆盖何种 route class。

## 2.7 机器基线锚定纪律

`vuln-static-audit/v1` 的基线身份永远来自 Work Order 绑定的 `artifact_contract.static_audit.materials_index_path`。产品材料 index 只提供上下文和线索，不能替代本单机器正源。路由方法族实验常把一个 method-family surface 或 route identity 作为 accepted baseline，再用 `sub_item_id` 区分 `mf01...mf12`；这不表示接口清单是本类分母。

对 candidate point 使用以下机器形状：

```json
"baselines": [
  {"key": "<materials_index_key>", "identifier": "<accepted_identity>"}
]
```

candidate point 的 baseline `key|identifier` 与 `trace_ref` 必须和对应 `coverage_matrix.csv` candidate row 精确一致。`baseline_type`、artifact ref 或说明字段可作附加字段，但不能取代 `key|identifier`，也不能从产品通用材料 index 借用未绑定到本单的 key。HTTP representative witness 可以映射一个真实接口身份，但该接口只是 witness 锚点，不是全量接口分母。

### 2.8 覆盖与候选点的机器形状

方法族矩阵不做 Java/Servlet 定制；以下结构适用于任何路由平面：

- 每个 unresolved 行用 `analysis_state=static_unknown`、`result=unresolved`、独立 `trace_ref` 停止点、`gap_ids` 与补证 owner 表达。不能用“Authorized sample 没提供”这句短语替代具体缺材料。
- 如果使用组对象，推荐一行一组：`group_id=group-<coverage_id>`，`member_coverage_ids=["<coverage_id>"]`，`member_bindings={"<coverage_id>":"<coverage_id>"}`，`trace_ref` 与矩阵行一致。禁止使用泛化 `routes` 组隐藏 trace 差异。
- `closed_identity_count` 是共享 baseline identity 的闭环数，不是 candidate 方法族数；同一 identity 存在 unresolved 方法族时保持 0，并在方法族目录中用 `candidate_method_count` 表达已闭合的方法族。
- candidate point 必须使用共享候选点字段：`baselines` 数组、`trace_ref`、`coverage_ids`、`auth_precondition`、`blocking_controls`、`blocking_control_coverage` 和 `evidence_refs`。route 方法对象中的四个 evidence 字段必须是非空字符串数组。
- `trigger.md` 和 `chain.md` 不使用 Markdown 反引号包装机器 key；字段名必须逐字出现，例如 `trigger_style:`、`entry_point:`、`blocking_controls:`。

## 3. 代表性 witness

一个方法族可以只有概念模型；也可以有一个 witness。witness 用来证明该机制在当前目标中可能成立，或说明为什么这个方法族不适用。

witness 只是一个说明样本，不等于“某某接口一定有问题”。它需要包含：

1. A 的源码/config 声明行；
2. D 的路由/配置/调用行；
3. 请求变换规则；
4. crossed scope 描述；
5. 与代表性 witness 相对应的阴性对照或 falsify 条件；
6. 后续仍可能阻塞它的 residual controls。

如果只有概念法但没有 witness，要写明 `representative_witness` 缺失或待运行实例，不要自行把它包装成候选漏洞。

### 3.1 candidate 与 unresolved 的硬边界

`candidate` 不是“看起来像一个绕过 payload”。每个 candidate 必须逐项拿到当前系统证据：

1. **Access-plane closure**：真实源码/config 行证明门读取的抽象视图和 scope matcher 语义；
2. **Dispatch-plane closure**：真实源码/config/运行态路由声明（对第三方标准容器/反代可凭已确认版本对照 `techniques/middleware_uri_semantics.md` 固化派发语义，无需反编译第三方源码）；
3. **Transformation closure**：当前源码/config 或已确认的标准中间件版本语义证明解码、规范化、参数剥离、重写、forward 或其他变换发生在 access 判定与 dispatch 选择之间；
4. **Crossed-scope closure**：同一请求形态在两侧分别归属不同 scope/route class；
5. **Negative control**：能识别“只是允许前缀，但没有落入目标 route class”的形态；
6. **Residual controls**：当前证据 能说明后续仍可能存在的 gate。

四条硬边界（跨语言/跨框架通用）：

- **禁止把“未规范化原始路径”误判为“双平面同视图”，并严禁两类反直觉误否**：除非源码明确证明 Access 层在放行/免验判定**之前**已自行完成完整解码、点段（`..`/`.`）消解、路径参数剥离与分隔符规整，或容器/路由层显式拒绝相对段与参数，否则读取原始 wire URI/path 的 Access 层与执行规范化分发的 Dispatch 层**天然存在视图差风险**：
  1. **`mf02` 反直觉禁区**：不得以“免验前缀已锚定路径边界”为由否证 `mf02`——只要 Access 面读未规范化原始 URI 且匹配规则为前缀/递归通配（如 `startsWith`、`prefix/*`、`prefix/**`），在免验前缀**之后**追加相对段（`..` 或编码点段）在原始视图下**依然满足前缀匹配而放行**，经 Dispatch 层规范化后即可落入同门卫或父门卫下的受保护路由；
  2. **`mf03` 双向反直觉禁区**：不得以“Access 门卫未剥离路径/矩阵参数”为由否证 `mf03`——参数视图分裂是**双向的**：既包括“门卫截断参数、派发保留”（免验前缀 + 参数 + 受保护路径），也包括“**门卫保留原始参数、派发剥离参数**”（受保护路径 + 参数 + 命中后缀/模式免验的尾缀）。
- **四类高危 Access 原语强制追底**：凡在任意活跃上下文的门卫源码中观察到①原始路径视图读取、②仅剥离单一固定参数/子串的局部黑名单清洗、③未锚定 `endsWith`/`contains`/未锚定正则/无边界 `startsWith` 白名单匹配、④HTTP 方法或请求头短路放行/内部转发，必须按“提取配置 → 部署制品清单 → 运行态只读配置”三阶补全其真实白名单绑定并判定是否立项 `candidate`，禁止因源码树缺失配置文件而中途放弃。
- **允许基于“一方原始视图 + 免验规则 + 已确认容器/路由身份”产出 `candidate`**：若静态源码/配置已证实 Access 层读取未规范化原始路径并按前缀/后缀/子串放行某公开域、同一挂载上下文存在直连被拒的受保护目标、且运行态/依赖清单已确认承载它的 Web 服务器/反代/路由框架身份（无需强求反编译第三方容器内部规范化源码），**必须产出 `candidate`（`confidence=med`）**，并将“运行时规范化与跨界可达性”写入 `verification_spec` 交 `dynamic_prober` 实测裁决；仅当连一方 Access 判定或目标路由本身都缺证时才写 `unresolved`。
- **按独立活跃上下文全量账本化、共享父门禁带入全量跳板、并禁止单请求形态复用顶替多类免验**：存在多个活跃上下文或切分同一共享父门卫下的多个路由面时，必须先取“入口清单前缀 ∪ 运行态/部署配置中全部独立注册的 Web/管理/控制台上下文 ∪ 父门禁免验表中委派子前缀（`prefix/*` 等）反查命中的已挂载子上下文”并集落账，**逐条原样抄全每个上下文的完整免验条目原文**（区分静态/公开前缀、委派子上下文前缀、通配后缀/正则与方法/头豁免），凡共享同一父级 Access Gate 的切片都须将该父门卫的**全量免验前缀与后缀**作为跳板带入。共享监听端口下须**分别独立立项，严禁拿同一条 `candidate_request_shape` 反复贴标给多个方法族而跳过账本内其他免验类别**：① **上下文内（Intra-Context）**：同上下文静态/公开前缀通配白名单穿越到同上下文受保护路由（不依赖 `;` 参数截断）；② **跨前缀/跨上下文（Cross-Context）**：父/根上下文对子前缀 `/sub/*` 的委派型前缀免验配合先期规范化与根门卫原始 URI 读取，直接以纯前缀相对段穿透到根上下文受保护路由族（独立立项，禁以带 `;` 复合形态顶替）；③ **参数截断视图差（`mf03` 双向）**：包括门截断/派发保留与门保留/派发剥离（配合后缀通配免验）两个方向。不同活跃上下文及不同绕过机理的作用域各异，即使同属一个方法族也应在同一矩阵行的 `point_ids` 下分别拆点交付，严禁互相替代。

### 3.2 同一请求跨 scope 证明（candidate 硬约束）

`candidate` 不能只证明「两个路径形态最终选中同一个 handler」。必须给出一个**同一请求**的 access/dispatch 四元对照：

```json
"scope_crossing": {
  "access_plane_scope": "the raw scope that the access plane admits or exempts",
  "protected_dispatch_scope": "the protected route class selected after transform",
  "candidate_request_shape": "the raw form admitted by the access plane",
  "candidate_access_result_without_credentials": "the gate result/allow reason for that raw form",
  "direct_control_request_shape": "the direct form of the protected route",
  "direct_control_access_result_without_credentials": "the gate result/redirect/deny for the direct form",
  "dispatch_target": "the concrete route class/handler after transform",
  "scope_delta": "how the two planes classify this one request differently"
}
```

反例：`/protected/foo/%2e%2e/target` 与 `/protected/target` 只说明同一受保护域内的派发归一化，不构成 auth scope 穿越，因为两个 access-plane 视图都位于 `/protected/*`。这类结果最多是方法族线索，必须降级为 `refuted` 或 `unresolved`，不得报 candidate。

正例：若 raw access view 先命中公开/免验 scope（例如 `/public/*`、`*.<static_ext>`、登录页/静态资源前缀或其他真实 allow/exempt family），而 canonical dispatch view 落到 `/protected/*` 或其他受保护 route class，即构成跨 scope `candidate`。报告同时必须写清 direct protected request 在未认证状态下的 denies/redirects，从而证明差别来自跨 scope，而不是认证上下文缺失。

代表性 witness 的两个强制方向：

1. **From sink**: 对静态候选先取可达 handler（能执行/写/读敏感数据的 handler 或其他专家 sink），再反推 raw request form；
2. **From allow scope**: 对每个 access 允许/免验 scope，尝试只用当前系统语义指定的变换推导出目标 route class。

缺少 no-credential direct control 时，candidate 只能保留为 unresolved，并把 gap 交给只读补证或 `dynamic_prober`。携带 admin/CSRF 的 witness 可以用来证明派发语义，但不能单独作为未授权绕过 candidate 证据。

## 4. 交付边界

### 4.1 必须交付

- 对每个方法族给出 `candidate` / `refuted` / `not_applicable` / `unresolved` 四态；
- candidate 方法给 `derivation_rule`，说明如何由任何目标路由推导出同型请求；
- candidate 方法给至少一个 representative witness；witness 可以是路由族、handler class、配置片段，不必是具体 API ID；
- 登记下游 controls，如 authentication、authorization、CSRF、token、tenant gate、method gate；
- 输出三形态 verification stub 给 `dynamic_prober`（在 `audit_draft.json` 的 `candidates[].requests` 提供 3 条对应 `request_01..03.burp`：受保护直连对照、候选绕过形态、阴性对照）；
- 无法静态判定的 writable/material 项标为待运行实例证据。

### 4.2 禁止交付

- 禁止把 API 清单行数当作覆盖分母；
- 禁止为了证明方法而枚举全部接口；
- 禁止把某个具体 API 的结论当成本专家的主产出；
- 禁止无第一方 Access/路由证据仅凭泛化框架类型猜测（已证实第一方原始 URI 门卫 + 免验 + 受保护路由 + 已核验标准容器版本则按 §3.1 合法立项 `candidate`）；
- 禁止把未处理的 HTTP 解析差异归入本档；若主体是协议帧/头/正文解析，转 `vuln_http_protocol`；
- 禁止宣告 confirmed；本档只输出方法族候选或否证，不执行动态请求。

## 5. 机器摘要

`analysis_report.md` 顶部必须附加：

```json
"route_bypass_method_catalog": {
  "status": "complete|partial|blocked",
  "method_family_count": 0,
  "candidate_method_count": 0,
  "refuted_method_count": 0,
  "not_applicable_method_count": 0,
  "unresolved_method_count": 0,
  "representative_witness_count": 0,
  "candidate_method_ids": [],
  "missing_evidence_gap_ids": [],
  "gate_applicability_exclusions": [
    {
      "gate_id": "g6",
      "state": "applicable|not_observed|not_applicable",
      "evidence_refs": [],
      "gap_id": null
    },
    {
      "gate_id": "g7",
      "state": "applicable|not_observed|not_applicable",
      "evidence_refs": [],
      "gap_id": null
    }
  ],
  "self_check": {
    "no_request_sent": true,
    "confirmed_claim_present": false,
    "cross_class_verdict_present": false,
    "candidate_support_complete": false,
    "gate_exclusions_registered": true,
    "interface_denominator_used": false,
    "trace_paths_verified": true
  }
}
```

字段含义：

- `method_family_count`：本轮真实处理过的方法族数量，不是接口数量；
- `candidate_method_count`：给出 derivation_rule 且至少有一个 representative witness 的方法数；
- `refuted_method_count`：基于当前系统语义给出机制级反证的方法数；
- `not_applicable_method_count`：当前系统没有对应语义或不满足前置；
- `unresolved_method_count`：证据不足以判 `candidate`/`refuted`/`not_applicable`；
- `representative_witness_count`：用于证明方法族当前可发生的说明样本数；
- `missing_evidence_gap_ids`：partial/blocked 必须指向真实 gap。

`full_analysis_status=complete` 要求 `route_bypass_method_catalog.status=complete`。反之不成立：方法族收口只是本档完成，整体静态审计还需满足共享覆盖/trace 合同。

## 6. candidate point 的 method 对象

每个候选 point 的 `point.json` 必须包含 `route_bypass_method`：

```json
"route_bypass_method": {
  "method_id": "path-view-relative-segment-mismatch",
  "method_family": "view-difference",
  "access_plane_semantics": "the exact matching entry/scope semantics",
  "dispatch_plane_semantics": "the exact router/resolver semantics",
  "request_transformation": "how the request shape changes between planes",
  "crossed_scope": "which authorized/exempt scope maps to an unexpected route class",
  "scope_crossing": {
    "access_plane_scope": "the raw scope the access plane admits",
    "protected_dispatch_scope": "the protected route class reached after transform",
    "candidate_request_shape": "the one raw request form admitted by the access plane",
    "candidate_access_result_without_credentials": "the no-credential access outcome for the candidate form",
    "direct_control_request_shape": "the direct protected-route control",
    "direct_control_access_result_without_credentials": "the no-credential access outcome for the direct control",
    "dispatch_target": "the concrete post-transform handler/route class",
    "scope_delta": "the two-plane classification delta"
  },
  "derivation_rule": "how to apply the same method to any discovered route class",
  "representative_witness": "a concrete source/config witness, not a final endpoint verdict",
  "negative_control": "shape that stays inside the same scope or misses the same route",
  "access_plane_evidence_refs": ["host-access-plane-semantic-evidence"],
  "dispatch_plane_evidence_refs": ["host-dispatch-plane-semantic-evidence"],
  "transformation_evidence_refs": ["host-request-transformation-evidence"],
  "representative_witness_refs": ["host-representative-witness-evidence"],
  "downstream_controls": []
}
```

`representative_witness` 允许用路由族、配置对象、handler class、抽象路径模板描述。机器只要求其足够具体且非空，不要求具体接口 ID，也不把它解释成漏洞成立。

candidate point 还必须保留共享 point contract 的字段（示例为机器形状，不是 Java 示例）：

```json
{
  "baselines": [{"key": "<materials_index_key>", "identifier": "<accepted_identity>"}],
  "trace_ref": "<candidate_matrix_trace>",
  "coverage_ids": ["<candidate_coverage_id>"],
  "auth_precondition": "anonymous|user|admin|internal|local|unknown",
  "blocking_controls": [],
  "blocking_control_coverage": "covered|partial|unclear",
  "evidence_refs": ["host-evidence"]
}
```

`trigger.md` 与 `chain.md` 使用行首固定字段：

```text
trigger_style:
trigger_preconditions:
request_sequence:
environment_requirements:
authorization_requirements:
```

```text
entry_point:
source_input:
sanitizer_or_bypass:
controlled_data_path:
sink:
execution_context:
observable_side_effect:
downstream_impact_boundary:
next_expert_or_verification:
blocking_controls:
confirmed:
machine_observed:
status:
reverse_trace:
```

## 6A. 确定性交付序列化与本地预检

结论已经完成后，**禁止手拼 17 列 CSV 或 reconciliation JSON**，必须先经 `plumb_lab_stage_capability` 下发 `common/scripts/package_static_audit.py`、`docs/scripts/prepare_static_delivery.py` 与 `docs/scripts/static_audit_check.py`，在远端实验节点通过 `plumb_lab_run` 执行打包与 `--preflight`（将本地 `taskpack.json` 锚点抽写到 `$PLUMB_SESSION_WORK/taskpack_anchor.json` 后传入 `--taskpack "$PLUMB_SESSION_WORK/taskpack_anchor.json"`，或直接传 `--expert-id vuln_route_bypass` 并在草稿中填入基线锚点）。预检脚本只修复格式与无效 `not_applicable` 枚举归位，不改变方法族 verdict：

- `coverage_matrix.csv` 使用标准 CSV writer，字段内含逗号、引号或换行时自动转义；
- `evidence_refs`、`point_ids`、`gap_ids` 序列化为 JSON string array；
- `result="not_applicable"` 的行自动规整为合法 `class_state="other"`；
- `candidate_method_ids`/candidate count/report vulnerability count 从 candidate matrix rows 和 point 包复算（支持同一方法族绑定多个跨上下文 `point_id`），禁止字符串逐字展开；
- 单行 method-family group 固定绑定自身 coverage row，并写入“不声称跨族等效”的 equivalence condition；
- 仅删除与本工单无关的 `Lineage totals` 聚合表格，不修改任何 route 证据；
- 开启 `--preflight` 时自动调用同目录 `static_audit_check.py` 执行全量本地规则检查并输出非阻断广度告警。

脚本预检失败时应按第一条错误修复源文件；禁止为了过门而删除真实 unresolved row、伪造 witness 或扩大到接口枚举；仅在宿主明确不提供实验执行环境时，才允许按同一机器规则退化手工序列化。

## 7. 证据来源并集与 `evidence_source_check`

报告必须交付：

```json
"evidence_source_check": {
  "status": "complete|partial|blocked",
  "source_types": [
    "restored_or_extracted_material",
    "configuration",
    "runtime_read_only_observation"
  ],
  "source_inventory": [
    {
      "plane": "access|dispatch|both",
      "source_ref": "<accepted artifact/evidence/absolute source>",
      "source_type": "restored_or_extracted_material|configuration|runtime_read_only_observation|profile|inventory",
      "scope": "<what this source proves>"
    }
  ],
  "source_union_complete": true,
  "runtime_read_only_collection_attempted": true,
  "unresolved_gap_reopened": true
}
```

约束：

- `source_inventory` 必须至少覆盖 **Access plane** 与 **Dispatch plane**，每个条目写明 `plane/source_ref/source_type/scope`；
- 完整收口必须证明完整还原/提取材料和配置已检索，并已按授权尝试只读运行态观测；
- 需要补证的方法族（如 `mf05`、`mf09`、`mf11`、`mf12`）不允许只把 `baseline_gap` 指向别专家；必须先在本档完成材料补采和双平面并集差集；
- 仍未闭合时保留真实 gap，并把 `runtime_read_only_collection_attempted` 和已尝试来源写成可审计事实。
