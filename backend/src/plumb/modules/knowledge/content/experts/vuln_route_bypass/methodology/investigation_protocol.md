---
title: "路由绕过方法族清点与收口规程"
doc_class: "methodology"
owner: "vuln_route_bypass"
must_read: false
source: {kind: "manual", ref: "contracts §1,§3,§4.5:123,135 · catalog §3:65,§3.1:160 · 十二招技法矩阵 · route-bypass miss-pattern retroanalysis", at: "2026-11-13"}
annex: ["investigation_protocol__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  not_applies:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "expert_class", match: "eq:B"}
  prerequisites:
    - "可读取当前目标的访问控制声明/规则/源码，以及至少一条路由或派发语义"
    - "允许在授权实验节点通过 plumb_lab_run 执行只读摸排、归档内配置读取与内置打包/预检脚本（中间产物限写 $PLUMB_SESSION_WORK、正式产物限写 $PLUMB_SESSION_OUT）；严禁向目标发送攻击或探测请求、禁止自行重放或修改目标状态"
    - "API 清单、攻击面清单、架构图、其他专家产物只是线索，不是本档分母"
  stop_conditions:
    - "访问层或派发层语义定位不到源码/config 证据 -> 不入候选，partial＋open_items"
    - "某个方法族先在完整还原/提取代码（含归档内配置）、配置和授权只读运行观测中补证；仍缺 representative witness 或阴性对照才 unresolved，不得静默收口"
    - "墙不可读 -> blocked＋NEED_RESTORATION；内层未解出 -> partial＋NEED_EXTRACTION"
    - "需运行态判断同一原始请求在两层是否可观察 -> 待运行实例证据，交 dynamic_prober"
    - "预算触顶 -> partial＋stop_reason；方法族四态矩阵未闭合时禁止 complete（且任何情况下禁止自封 achieved）"
  neighbor_boundary: "api_extractor=入口线索 | surface_mapper=暴露面线索 | vuln_http_protocol=帧/头/协议解析本体 | auth_auditor=认证流程 | vuln_authz_horizontal/vertical=到达正确 handler 后的归属/角色 | vuln_admin_surface=影响链 | dynamic_prober=发请求 | bypass_tester=绕过三态 | review_attack_validator=重放裁决。本档输出“哪些方法能跨 access scope 到达非预期 route class”，不判具体接口漏洞成立，也不做 sink 影响结论"
evidence_required:
  - "method_semantics(访问层读取/匹配语义 + 派发层读取/解析/匹配语义)"
  - "crossed_scope(允许 scope 与实际 route class 的语义差异)"
  - "method_matrix_row(方法族 × 机制证据 × representative witness × downstream controls × 四态)"
  - "verification_stub(基线形态/candidate 形态/negative control/可观察差异)"
  - "status_selector(status 五值之一＋stop_reason 或 open_items)"
---

## 概述

`vuln_route_bypass` 的对象是**路由/访问控制的跨界方法**。它回答：

> 哪些请求构造或语义差异会让访问层把请求视为允许，而路由层把它解析到另一个非预期的 route class？

它不是接口枚举专家，也不是弱点影响专家。必须优先交付可推广的方法族，而不是逐一列举每个 API。

## 下一跳

- [方法族目录](method_family_catalog.md) —— 建立双平面模型、方法族与代表性 witness 时。
- [技法适用矩阵](../techniques/applicability_matrix.md) —— 需要按十二招判 `candidate`/`refuted`/`not_applicable`/`unresolved` 时。
- [中间件解析语义速查](../techniques/middleware_uri_semantics.md) —— 快速核对标准容器、反代与框架默认 URI 解析行为时。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 被指「只找到门放行」「未证明跨 scope」或核对通用踩坑时。
- 基座阅读协议：`common/discipline/reading_protocol` —— 读法与申报口径。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记、熔断执行。
`[本]` ＝ 允许在授权实验节点通过 `plumb_lab_run` 执行只读摸排、归档内配置读取与内置打包/预检脚本（中间产物限写 `$PLUMB_SESSION_WORK`、交付物限写 `$PLUMB_SESSION_OUT`）；严禁向目标发送攻击或探测请求、自行重放、修改目标、反编译第三方标准容器、写 KB 或自封终态 `achieved`。

## 1. 查什么

本档的 sink 是一次 **Access plane 与 Dispatch plane 的语义错配**：

```text
Access plane: request R 被进了某个 allow/exempt/authorized scope
Dispatch plane: R 或 R 的派生形态被解析到另一个 route class
```

要输出的是：

```text
RouteBypassMethod =
  access_semantics × dispatch_semantics × request_transformation × crossed_scope
```

必须同时看到：

1. **A**: 当前系统如何判定请求属于免验、白名单或授权 scope；
2. **D**: 当前系统如何把同一请求解析到 route、handler、静态资源、forward 目标或非 API 派发面；
3. **transform**: 中间是否有解码、规范化、重写、二次转发、method/host/header 选择；
4. **crossed scope**: D 的结果落在 A 意图保护的 scope 或 route 族之外。

只证明 A 放行、只证明 D 存在、只找一个字符串 payload，都不足以产生 candidate。

### 1A. 四段两波正交摸排、全上下文建账与来源并集收口

“材料不足”不是交付状态，也不允许对海量源码树盲目零散读取或仅靠磁盘 grep 漏扫归档包。必须通过 **Wave 0–3 四段正交工作流**把全量上下文覆盖与机理深度同时收口：

1. **Wave 0 内置引擎 1 键摸排**：经 `plumb_lab_stage_capability` 下发并运行 `docs/scripts/route_surface_recon.py`（写入 `$PLUMB_SESSION_WORK/recon/`），1 次调用同步索引：① 接口清单全部前缀与端口分布（同时保留低接口数管理面）；② **磁盘散落配置与部署归档包（`.jar`/`.war`/`.ear`/`.zip`/`.whl` 等）内部**声明式路由/过滤/免验配置；③ 第一方源码中的高危 Access 原语（原始 URI 读取、过滤/匹配器、参数截断、内部转发、非对称方法级鉴权注解）；④ 标准容器/反代/框架版本指纹。常规配置/归档/监听探查全用 `plumb_lab_run`，禁止滥用 `plumb_prerequisite_request` 或仅靠 `plumb_lab_process` 扫磁盘。
2. **Wave 1 三路并发建全量免验账本（`$PLUMB_SESSION_WORK/context_allowlist_ledger.md`）**：基于 `recon/` 并发派发拓扑员、门卫抄录员、派发语义员，取 **`接口前缀 ∪ 磁盘与归档独立注册上下文/端口 ∪ 运行态进程/监听实证`** 全并集，剔除未挂载可选包、客户端与第三方；从磁盘与归档内部**逐条原样抄全**每个活跃上下文的 4 类免验（静态/公开前缀、委派子前缀、通配后缀/正则、方法/头豁免），对父门禁任意委派子前缀（`prefix/*` 等）**强制反查其对应独立子上下文门卫与白名单**；标准容器/反代只确认版本并对照 `techniques/middleware_uri_semantics.md` 固化默认解析语义（禁反编译第三方源码）。活跃 Web 应用抄出 0 个过滤器时必须复查归档包，未补齐禁止进入 Wave 2。
3. **Wave 2 五路按机理跨全上下文深审**：在全部 Wave 1 子 Agent `wait` 回收后，并发派发 5 路机理专员跨账本中**全部已挂载上下文**穷尽 `mf01..mf12`（分别覆盖跨前缀与反代、上下文内规范化、双向参数截断与未锚定、覆盖差集与路由/动词、内部转发与兜底/规则层），杜绝“前缀锚定”与“门卫不剥 `;`”两类反直觉误否，杜绝多点复用同一 `candidate_request_shape`。
4. **Wave 3 对抗复核与并集收口**：汇总 `$PLUMB_SESSION_WORK/audit_draft.json` 后，先派 `W3-QA` 复核子 Agent 逐项质询账本覆盖、反直觉误否、单形态复用与观测 ID 笔误（必要且 `< 65 min` 时最多补派 1 轮），再经 staged `package_static_audit.py` + `prepare_static_delivery.py --preflight` 洁净打包；`route_bypass_method_catalog.evidence_source_check` 与 `source_inventory` 必须登记 source types、access/dispatch 来源、运行态补采尝试和仍未闭合的 gap；`mf05/mf09/mf11/mf12` 属于本档必须补证收口的方法族，不得默认移交 `arch_analyst`。

只有授权数据源/机器不可读、运行态不可读、目标机制明确不存在或 Work Order 明确裁剪范围时，才能保留 `unresolved/not_applicable`；此时仍须记录已尝试的来源和具体失败原因。其他专家产物是线索供应商，不是本档 baseline gap 的替代责任方。

### 1B. 四个高频缺口族的自采清单

以下操作是语言/框架/产品完全中立的，不得把某一具体语言、运行时或产品特性固化为唯一标准。每个族都必须先“活跃 Context + 全量配置 + 授权运行态”再看结论：

1. **mf05 extension/route-type mapping**：检索源码、描述符、插件注册、扩展名/Content-Type/action-type/handler-type 映射、启动参数和运行态注册表；确认“映射存在、映射未由 access plane 覆盖、映射可被请求形态选中”三者或给出机制级反证。
2. **mf09 scope/route set difference**：分别构建 access allow/exempt/授权集与 dispatch 可达 route-class 集，重算差集；不能只贴 grep 命中。重点是类级前缀、方法级路径、版本/租户/host/content-type 选择器、重写后的回填路径。
3. **mf11 static/debug/fallback/non-API dispatch**：清点静态资源、fallback/error、health、debug、管理页、任务/队列/callback、自定义端口或非 HTTP 协议入口，并验证静态/免验 view 是否可落入动态 handler 或副作用 route class。
4. **mf12 rule-layer vs handler-layer input difference**：对照规则层可见的原始输入视图、参数归一化、命名空间、编码或 token 拆分和 handler 实际读取的字段，确认是否存在规则层 input void、二次取值或跨 route token。

如果只完成其中一类来源，结果优先写 `unresolved`；不得把“没有默认材料包”当作机制不存在。若运行态多端口不可用，记录可用端口/进程/配置证据和不可用原因；只有静态/运行态来源均能解释同一平面时才可闭合为 `candidate`/`refuted`/`not_applicable`。

## 2. 证据字段（方法族级）

对每个方法族，至少登记以下字段；语言/框架中立：

| 字段 | 要求 |
|---|---|
| `access_plane_semantics` | 指向当前系统实际的 matcher/allowlist/decision 语义，写出读取的是 raw、decoded、normalized、forwarded、method/host/header 还是另一个抽象视图 |
| `dispatch_plane_semantics` | 指向当前系统实际的 resolver/router/matcher/rewrite/forward 语义，写出实际路由选择依据 |
| `request_transformation` | 请求如何变化、在哪一层变化，以及哪层在其后/此前 |
| `crossed_scope` | A 判为允许的 scope 与 D 落点的 route class 差异 |
| `derivation_rule` | 说清如何将同一机制推广到同系统中发现的其他 route class，禁止只留一个固定 URL |
| `representative_witness` | 说明该机制在当前系统中的具体源码/config 证据；witness 只证明方法族可能发生，不作为具体接口最终结论 |
| `negative_control` | 一个仍留在同一 scope、未命中目标 route class 或被后续层堵住的形态 |
| `downstream_controls` | 指出 session/token/CSRF/tenant/authorization/method 等会后续阻塞的语义，不能只看第一层 |
| `result` | `candidate` / `refuted` / `not_applicable` / `unresolved` |

## 3. 方法族分母（不是接口分母）

正确的分母是**方法族矩阵**，不是接口清单。

基线为技法矩阵中的十二个通用方法族：

1. 尾部/空段/重复分隔/尾点；
2. 解码与 relative-segment；
3. 参数分隔/matrix/path token；
4. case/overlong/alternative encoding/byte-form；
5. 扩展名或 route-type 映射；
6. verb/预检覆盖；
7. internal forward/dispatch/include；
8. proxy location/rewrite/alias 差异；
9. scope/route 集合差；
10. allowlist 未锚定或 token 语义不严；
11. static/debug/fallback/非 API 派发面；
12. 规则层与 handler 层输入面差。

目标可能有额外方法族。当前源码/config 显现出的额外机制应加入矩阵，但不能为了覆盖这些方法族而回归到逐接口全量审计。

## 4. 覆盖矩阵

每一行 = 一个方法族。不要把每个接口都设为行。

```text
行 = method family
列 = access semantics | dispatch semantics | transformation |
      crossed scope | derivation rule | representative witness |
      negative control | downstream controls | result
```

四态说明：

- `candidate`：机制在当前系统可达且能说明 crossed scope；至少一个 representative witness；下游报 residual controls，不宣称动态可利用；
- `refuted`：当前系统的机制级反证，例如两层读取同一抽象视图且 scope/route 语义一致、or portal 在此加了规范化、or fallback 由 protected handler 处理；
- `not_applicable`：本系统没有该方法族对应语义或路由族；
- `unresolved`：证据缺失、缺 representative witness、缺阴性对照或只能运行态判断。

**多上下文覆盖与同族多点纪律**：
- 否定结论（`refuted`/`not_applicable`）的覆盖范围严格等于已完成 Access/Dispatch 核对的活跃 Context 集合；只要仍存在未核对白名单的高危活跃业务 Context，**禁止以单个子上下文的结果对全应用剩余方法族批量下 `refuted`/`not_applicable`**，必须补齐配置或诚实登记 `unresolved`（带真实 `gap`）。
- 12 个基线方法族（`mf01..mf12`）是覆盖分母，**不是候选点数量上限**；当多个独立活跃 Context 分别触发同一方法族时，该矩阵行的 `point_ids` 应绑定多个独立 `point_id`，按“方法族 × 上下文”分别交付六件套与三态 `.burp` 验证桩，严禁在某一子上下文拿到 1 个候选即止损。

**candidate 降级规则（机器性纪律）**： Access / Dispatch / request transformation / crossed scope 四要素任缺一侧真实依据，结果不得是 candidate，必须降级为 `unresolved`，并在 `coverage_reconciliation.gaps` 中登记该方法族的缺失材料。注意：**对于第三方标准 Web 容器、反代或路由框架（如 Jetty/Tomcat/Spring/Nginx），已核验的运行态版本/配置 + `techniques/middleware_uri_semantics.md` 语义对照即为合法的 Dispatch/transformation 静态依据**，无需反编译第三方容器源码；但对于第一方自定义路由/门卫或未知组件，不得凭无依据猜测替代当前源码/配置实证。

禁止只用“没找到 payload”作 refuted；也不得因为某个具体 witness 失败就关闭已证明存在的方法族。

### 4A. 覆盖对象的机器绑定纪律

1. **决策行与未决行分开收口**：`candidate/refuted/not_applicable` 必须绑定当前系统访问层与派发层语义；`unresolved` 不需要伪造双层证据，但必须写 `analysis_state=static_unknown`、真实 `trace_ref` 停止点、`gap_ids`、`unresolved_reason` 和补证 `owner/next_step`。缺证据是合法 partial，不是被静默丢弃的失败。
2. **分组必须可对账**：共享 gate 要求同组所有矩阵行使用该组 `trace_ref`。方法族的 trace 通常彼此独立，因此推荐一行一组：`group_id=group-<coverage_id>`，组成员与 `member_bindings` 使用完全相同的 `coverage_id`。禁止把大量 trace 不同的行塞进泛化 `routes` 组；没有等效结论时留空 `group_id`，不要虚构组。
3. **共享 identity 的闭合口径**：12 个方法族可以共享一个 accepted baseline identity。此时 `closed_identity_count` 只有在该 identity 的全部方法族行都进入 candidate/refuted/not_applicable 时才为 1；只要存在 unresolved 行，该值为 0。候选数量在 `route_bypass_method_catalog.candidate_method_count` 与 `vulnerability_count` 中表达，不能挪用 `closed_identity_count`。
4. **语言中性**：上述绑定规则与 target stack 无关；Java、Go、NGINX、网关、消息 handler、静态资源映射和自定义协议入口都必须生成同构结构，不能因为某个产品的 Java 样本产生专用字段。

## 5. 0 命中的否证条件

若宣称本档无任何 candidate，必须同时满足：

1. 十二个基线方法族全部给出四态结论；
2. 对每个 refuted/not_applicable 给出机制证据；
3. 至少提供一个阳性对照：说明同一证据链可以识别一个故意构造或真实存在的 scope/route 差异；
4. 写清作用域：本目标、本轮输入、当前配置/源码版本；
5. 没有未处理的方法族 residual control。

否则输出 partial/blocked 或 open_items，不得把不允许当作 empty。

## 5A. 门适用性排除与交付自检

`g6` 与 `g7` 不能靠“没看到”静默跳过。`analysis_report.md` 的 `route_bypass_method_catalog` 必须显式登记 `gate_applicability_exclusions`：

- `g6`：Apache/proxy/rewrite/alias/.htaccess 层没有出现时，登记 not_observed/not_applicable 的当前源码/config 证据，并保留 `gap-mf08` 或机制级反证；
- `g7`：没有观察到 page/form/component/service 嵌套派发或初始化后仍保留生命周期向导时，登记 not_observed/not_applicable 的当前证据；若存在迹象但无法闭合，保留 `gap-mf07`。

同一 JSON 块还必须登记 `self_check`：是否发请求、是否出现 confirmed/cross-class 结论、candidate 支持是否完整、g6/g7 排除是否已登记、是否误用接口分母、trace 路径是否核对过。这些布尔值只是交付自检，不替代证据；`candidate_support_complete=false` 时候选必须为空。

## 6. 输出对象

`analysis_report.md` 必须输出 `route_bypass_method_catalog` 摘要；candidate point 必须输出 `route_bypass_method`。字段契约见 [method_family_catalog.md](method_family_catalog.md)。

`status` 与共享 Delivery 顶层状态使用允许值（**严禁专家自封 `achieved`**）：

```text
complete | partial | blocked
```

`stop_reason` 与 `open_items` 沿用共享 contracts。静态 confidence 最高为 `med`；confirmed 与实际执行不得由本档产生。
