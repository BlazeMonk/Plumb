---
title: "对象级授权面清点、归属校验跳与覆盖规程"
doc_class: "methodology"
owner: "vuln_authz_horizontal"
must_read: true
source: {kind: "retro", ref: "contracts §1,§3:54-55,§4.1:79-81,91,§4.5:121,123,136 · catalog §3:102,§3.1:160,§3.2:167,177 · AGENTS.md g1–gz · 判例见 annex §0–§7", at: "2026-10-18"}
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
    - "workdir 可 grep（ro）＋台账本类行可读；接口清单（§4.1:79）或自清点路由注册点可用；资源表/ACL 声明可读"
  stop_conditions:
    - "墙挡校验逻辑 -> blocked＋NEED_RESTORATION＋墙类型三值；内层未解出/以反编译产物为证 -> partial＋NEED_EXTRACTION／NEED_SECOND_MEANS"
    - "属主列/ACL/归属函数定义读不到 -> partial＋open_items＋「待运行实例证据」交 dynamic_prober；校验落在外部制品（反代、DB 权限表、许可档位）-> 只登记面;禁止判否"
    - "0 命中且语义单元/对象绑定与拒绝态逐项复算完成 -> 报告覆盖 complete、顶层 Delivery.status=complete；任一单元未闭合 -> 报告覆盖 partial + gaps/open_items，顶层 Delivery.status=complete；核心源码不可读 -> blocked"
  neighbor_boundary: "vuln_authz_vertical=跨角色/管理功能下放|vuln_route_bypass=到达错 handler|auth_auditor=认证与会话|api_extractor=接口存在性|dynamic_prober=行为验证|review_attack_validator=confirmed|bypass_tester=绕过三态|chain_analyst=链|poc_author=脚本|extractor/code_restorer=解包还原|kernel=派单/台账/门禁/终态|conductor=双类仲裁|禁止本档=消费行清点、校验跳定位、覆盖记账、验证设计、停止"
evidence_required:
  - "sink_row_ref（file:line＋三格值）"
  - "taint_path（取值路径逐跳行号）"
  - "ownership_check_ref（归属函数＋定义行＋出现次数，或 grep 0 命中）"
  - "identifier_acquisition（可获取度值＋证据或组合空间估算）"
  - "verification_spec（§5 四必答）"
  - "coverage_statement（§4 全量基线与差集）"
  - "baseline_provenance（§1A 真实 interface/attack-surface 基线来源）"
  - "coverage_reconciliation（§4 B/M 身份差集）"
  - "reverse_trace（§3A 对象消费 sink 到真实入口反向链）"
---

## 概述

适用:本档(`vuln_authz_horizontal`,E 类,`本地可写`)清点**对象级授权(IDOR/水平越权)面**——按「标识符从哪来、绑定谁的属主、哪一跳校验归属」逐行定性、记覆盖、设计交验。不适用:认证缺陷、跨角色下放、到达错 handler、行为验证、链组合。

## 下一跳

- [适用性矩阵](../techniques/applicability_matrix.md) —— 选招、取可获取度与实现环境值域、证伪某招时。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 报候选或写覆盖声明前自查时。
- [书架地图](../overview.md) —— 看已落地篇目与读序。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律与申报口径。

## 正文

交付效率：终稿文件不少于两个时，优先生成一个批量提交计划并用 `plumb_artifact_submit_batch`（若已注册）；计划只列本档最终文件，计划和输出文件都留在当前 session。跨类不变性由宿主在 taskpack 中的 `cross_class_integrity` 快照独立核查，专家引用该 evidence_id 即可，不要自造跨类 manifest 或把可主机核查义务转成等待外部材料。
交付状态分层：Delivery 顶层 `status` 是本执行/交付完成度 token；研究覆盖 partial 固定表达在 static-audit-summary 的 `full_analysis_status`、reconciliation 的 blocking gaps、`top_gaps` 与 open_items 中。已完整保留全部 baseline 行、真实 result、候选/无候选和 next owner 时，顶层 status 用 `complete`；不要将合法 partial 覆盖误写为协议级 incomplete。旧产物修复：复用宿主指派的 previous attempt 帧和 retry feedback，逐字段修复机器指名的问题；`common/scripts/normalize_static_delivery.py` 只是 KB 规则参考，不是远端可执行文件，不要上传或在 /home/product 搜索它。

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

### 1. sink 与申报(g2)

sink = **对象引用消费行**:用请求侧可达的资源标识符取/改资源行的那一行(注意:折算,§4.5:123 只说「本类 sink 自枚举」)。四形态各须 `file:line`(annex §1):**取数行**(标识符为键)/**令牌或 OTP 签发行**(标识符为参)/**会话或凭据句柄复用行**/**路径段行**(标识符即 URL 段)。

申报=`findings.kind=vuln-authz-horizontal`(**连字符**,正源 contracts §4.5 词表 `vuln-<class>`;禁止下划线=`expert_id`,禁止混写)。产出与消费方一律引 §4.5:123 **原集合**(禁止扩充);门禁「对照证据必填」(§4.5:136)=`g1`。引用走六类前缀(正源 contracts §1)。**同位置双类**照常申报(`[K]` 标冲突、`conductor` 裁),禁止私了(annex §1)。逐点六件套;`point_id`=接口+对象类型+标识来源+变体。同一接口不同对象类型或标识来源必须拆点;批量接口按逐项校验缺失拆点。

### 1A. 真实基线消费与请求对象提取

每次审计必须从 `context/product_material_index/static_baselines.json` 定位当前 accepted 的 `interface_inventory` 条目并读取其真实文件；若注入可选 `attack_surface`，仅作为语义补充。禁止硬编码任何产品名、历史行数或非 materials-index 接受的替代路径。CSV 解析必须保留 `interface_id`、`source_path`、`notes` 的 handler/line、auth boundary、protocol、entry path、bind/ingress 与 evidence_ref。字段中的多行值、引号、CRLF、空值和重复 action 不得被简单切分丢失。

对每个接口行先打开真实 `source_path` 与 handler 定位源；没有源或 handler 不匹配时该行只能 `unresolved/gap`。然后从方法签名、注解、request DTO、body bean、query/form/header/cookie/tenant claim 与批量集合中提取对象引用。**禁止仅以路径括号判断对象面**: body 中的 id/tenant/key、嵌套 DTO、批量数组和二阶引用必须进入分母。`BND4`/无对象面允许单列为非靶，但必须写真实方法与理由，不得用启发式接口名推定。

`coverage_reconciliation.json` 必须记录: baseline key、真实输入文件/evidence、解析行数、矩阵 identity 集合 M、分母 B、`missing(B-M)`、`synthetic(M-B)`、重复 interface/ambiguous 源行、body-parsed/failed 行数、非靶/让渡行、unresolved 行、candidate/refuted 行、point_id 映射。数字循环只能用于处理真实记录，不得从 `0001..0600` 推导业务身份。

### 1B. 行级分析状态与证据准入(不得以 unknown 替代未分析)

1. **未分析**：尚未读取真实 handler 实现，或尚未检查必要的 DTO、调用链、对象消费与归属逻辑时，写 `result=unresolved, audit_state=gap, analysis_state=not_analyzed`，并给出尚未读取的位置与下一步。此类行不计入已分析数或闭合分子，不得伪装成 `static_unknown`。
2. **静态不可判定**：只有已经读取实现并追踪到具体阻断点后，才允许 `result=unresolved, audit_state=static_unknown`。必须给出已读位置、已确认链路、停止位置、缺失的定义/实现/配置、该缺失为何阻止判定，以及下一步静态补证动作。单独的「request object ownership not statically resolved」不构成合格理由。
3. **无对象或无同权属主维度**：实际读取方法及必要下游后，确证没有本类对象消费或不存在同权级属主边界时，写 `result=not_applicable`，附方法/行号、行为摘要和排除依据；`BND4` 必须有这种真实证据。确无本类对象消费时，不得虚构 SRC/HOP。若表达为 `excluded`，仅指本类不适用，identity 仍保留在 B/M 对账中。
4. **不得混淆安全控制与不适用**：对象存在但使用当前用户限定查询、ACL 或其他正确控制，应继续分析其有效性；证据充分时写 `refuted`，不得写 `BND4`。无路径参数、无 owner 字段、接口命名、要求登录或管理员角色，都不能单独证明不适用。
5. **共享证据按等价条件复用**：允许同一 handler、filter 或 scoped query 归组；每行保留 baseline identity、真实方法位置、`group_id` 与组内差异。组证据必须说明共同调用链、控制生效范围、对象/键来源、拒绝行为与例外；只有成员满足同一判定条件才能复用结论，同属一个类或同带一个注解不构成等价证明。
6. **禁止批量占位**：相同的 `unresolved_reason` 可以复用真实共同阻断原因，但必须关联可核验的共享阻断证据及逐行成员映射；不得仅凭循环模板、接口名称或缺省分类生成大量 unknown。无法完成的部分如实写为 `audit_state=gap` 并以 `analysis_state=not_analyzed` 区分，整体保持 partial。
7. `coverage_reconciliation.json` 必须分别给出基线身份数、矩阵数据行数、已分析身份数、闭合身份数、未分析数与静态未知数。行数不等不必然错误：可以是额外 surface 或合法子项，但必须用 B/M 身份差集、`sub_item_id` 与重复清单解释；接口闭合要求其全部适用子项闭合。

8. **基线补证 pass**:在把大量行落为 `not_analyzed/gap` 前，必须先把每个 accepted baseline entry 映射到真实 handler、DTO/body、参数解析或服务端派生对象消费面；可用共享入口/服务实现归组,但组证据必须列出成员 identity、共同代码位置、对象/键来源、拒绝行为与例外。仍未闭合的行需记录真实断点、缺失源码/配置和可推进的 next owner;不得用「初步扫描、接口命名或调用关系未展开」替代未分析。

### 1C. partial rework 与逐源文件闭环协议

当 rework 输入包含已被打回的 `coverage_matrix.csv`/`coverage_reconciliation.json` 时，禁止把 600 行分母重启为一个空矩阵，也禁止用历史摘要代替逐行身份。闭环单位按以下顺序生成:

1. **先读旧矩阵，不读替代摘要**:从 host-assigned旧矩阵逐行恢复 baseline identity、`coverage_id`、真实 `source_path`/`row_locator`、既有 `point_ids` 与既有结论;从 reconciliation 复算 B/M 差集。上一轮已接受的 candidate point 与其六件套原样保留，除非独立复核给出具体新证据。
2. **只选择未闭合行**:派生 `result=unresolved` 或 `analysis_state=not_analyzed` 的行集合，并保留这些行的原始 baseline identity;不得把 summary 里的数量重新展开为 `0001..0600`，也不得把上一轮 `candidate/refuted/not_applicable` 重新变成 unknown。
3. **按真实实现分组**:以实际 source file/implementation class 为工作单位，而不是以 interface_id 或数字分片。`group_id` 必须能稳定映射到真实源文件或实现类，例如 `authz-src:<stable-source-key>`,且同一组内方法的 DTO、服务实现、对象消费、归属控制或拒绝分支不同即可拆组。
4. **每组做一次真实 pass**:读一个真实接口/handler 及其必要下游，提取请求对象、服务端派生对象和批量集合;定位实际实现对象、归属键来源、归属校验调用与拒绝状态;形成一条 group trace，并把 `member_coverage_ids`、`equivalence_conditions`、逐行 `member_bindings` 与 `exceptions` 全量落进 reconciliation 的 `groups`。禁止「读一行推所有行」或仅复用 baseline-index observation。
5. **逐行回填**:能在真实实现上判定的行更新为 `candidate|refuted|not_applicable`;仍不可判定的行只能写 `static_unknown`,附具体缺失类/配置/实现、已读位置、停止位置、`gap_ids`、`makeup_owner` 和可执行下一步。通用 `implementation ownership check and rejection state not traced`、`unknown`、`not analyzed` 不是终态。
6. **保持身份与计数同步**:不新增 synthetic identity，不减少分母；旧 candidate/新结论/仍不可判定三类都要保留在同一 600 行矩阵中，并重新复算 reconciliation、`analysis_report.md` 摘要与 `top_gaps`。禁止因为 599 个负样本或大量同类行未分类而默认整体 partial 后又不给出逐组 earlier pass 证据。


### 1D. 源索引与可复用工作目录协议

partial rework 需要批次映射、handler 定位或实现类选择时，禁止把入口逐行变成全库检索。执行约束:

1. **先建立一次 source index**:在当前 `work-{session_id}` 下生成一个可复用索引文件（JSON/CSV 均可），至少记录 canonical source root 的一次遍历结果:`relative_path`、`basename`、可选择的最小方法声明映射（`method`、`line`）。索引生成和后续读取都要有 host observation 可追溯。
2. **索引只建一次并持续复用**:同一会话内映射接口→实现类、对象行分组、方法定位、例外复核，都从该索引出发；禁止在循环体中反复对同一 canonical source root 执行全库 `find`/`os.walk`。按真实 source group 分批读取时，应以索引中的具体文件为单位，不得回头重启全库扫描。
3. **多行分析代码落盘执行**:超过一行的 Python/awk 分析必须写入 `work-{session_id}/` 下的脚本文件或使用明确 heredoc 生成脚本后执行。禁止用嵌套转义的 `python3 -c 'exec("""…"""'` 承载几十行代码；这类命令因引号/大括号转义失败重跑不计入研究进展。
4. **索引只服务分析过程**:该索引不是替代报告，也不是必须提交的最终产物；若其映射被某行结论使用，在 matrix/reconciliation 中保留源文件位置与可复算组条件即可。索引不存在或生成失败且尚未读取实现时，将受影响行记为 `not_analyzed/unresolved`，注明待读位置和下一步；只有实际追踪后受阻才使用 `static_unknown`。来源快照变化或索引损坏允许有据重建，不能把重复扫描当作覆盖进展。
5. **启发式失败要显式收敛**:实现类名称映射、版本目录优先、handler 正则失败等启发式只允许在固定索引上执行；失败时记录该行的例外条件与下一次可执行动作，不得为单一启发式再遍历源树。

返工优先使用宿主指派的前序制品引用，不能在源码生产会话路径中猜测上一轮审计报告。索引应按源码快照复用，跨会话复用须保留来源和有效性说明。每批只更新实际分析的单元及受影响例外，始终保留完整身份台账；不同方法可保留单行单元，不强制合组。未分析行不预填 same_role_cross_object；已证无对象边界的行使用对应类别状态和 applicability_trace，不虚构归属链。输入不可用时准确交付 partial/blocked，不把环境故障归因成方法已分析但静态未知。

### 2. 三轴值域(格子清单 · 活形式)

每行落 **3 格+1 结论**,每格带 `file:line`/`config_key`;缺格 -> **未判**。注意:三轴码是**本档自造**(上游无此名;声明=annex §0、判例=annex §2),禁止跨档裸引。

- `SRC` 来源面 **6**:`SRC1` 查询/body 字段|`SRC2` 路径段|`SRC3` header/cookie|`SRC4` 服务端会话派生|`SRC5` 二阶值|`SRC6` 能力型令牌/共享哈希。
- `BND` 绑定面 **5**:`BND1` 属主=用户/账户列|`BND2` 租户/域|`BND3` 组/角色/项目成员|`BND4` 无属主概念 -> 水平面**不适用**,须写「本资产无同权级属主维度」|`BND5` 属主服务端派生(配 `SRC4`)。
- `HOP` 校验跳 **5**:`HOP1` handler 内联|`HOP2` 具名策略/工具函数|`HOP3` 声明式/过滤器层|`HOP4` 查询作用域化(属主键取会话而非请求参数)|`HOP5` 全路径无归属校验。
- 结论 **3**:`候选`|`已否证`|`待定档`(禁止第四值)。`已否证` 必带 `falsify_by`+行号;`待定档` 必写缺哪格、谁能补。

### 3. 归属校验跳合格线(g1)

「找到权限检查」;禁止等于「找到归属校验」。合格四件(缺一 -> 最高只 `待定档`):① **位置**=校验函数名+定义行+调用行;② **键来源**=属主键取自 `SRC1–SRC3`(请求侧)还是 `SRC4`(会话),取错侧 -> 不构成对照;③ **对象同一性**=校验键与消费键是**同一对象标识**,禁止以端点级能力行替代(annex §3-A);④ **拒绝态证据**=否定分支的返回/异常/错误串(annex §3-B)。

### 3A. sink-anchored reverse_trace（g2/g3 机器可复核）

对象边界的 `candidate` 与 `refuted` 不是只登记一个通用 filter/gate。每个声明了 `point_ids` 的此类结果必须让机器能复算「声明 sink → 对象归属/拒绝态 → 入口或阻断」:

1. **声明 sink**: `point.json` 必须给出本点实际对象消费/铸造 `sink.location`（`file:line`; 若一个点含多个真实 sink location 可并列）。
2. **trace 锚定**: `reverse_trace.hops` 的开头必须先落在本点声明的 sink 上；多个 sink 的组合点允许在 prefix 内命中任一真实 sink。禁止第一跳直接写成通用 identity gate、annotation、filter 或全库 0 命中。
3. **candidate**: `reverse_trace.kind=reverse_trace` 且 `stop_state=entry`，并继续回溯到 accepted baseline entry。
4. **refuted**: `stop_state=blocked`。trace 至少先给 sink 消费 hop，再给同一对象键的归属比较、对象同一性、拒绝分支或可复算 no-owner/scoped-query 证据；不得用一个通用 control 位置替代 sink 与拒绝路径。
5. **共享组**: 等价组复用同一 trace 时也必须声明组内代表的真实 sink 与 grouping 条件；同一文件/同一注解不足以证明全部成员等价。机器校验失败时补真实源码/配置证据，禁止只改字段名或复制 gate 文案。

### 4. 覆盖矩阵与差集（g3 · 活形式）

「无发现是合法结论但必须附**覆盖缺口**说明」。独立必交产物为 `coverage_matrix.csv` 与 `coverage_reconciliation.json`。建议列:

```text
baseline_key,baseline_identifier,sub_item_id,row_locator,source_path,handler_line,group_id,analysis_state,method,path_or_symbol,object_ref_location,src,bnd,hop,result,ownership_check_location,object_binding,rejection_state,evidence_refs,point_ids,audit_state,unresolved_reason,makeup_owner,next_step
```

1. **分母 B**=materials index 指向的 600 个真实接口行∪攻击面中的非接口可达面;自 grep 只能补充由该行映射出的消费点，不得替换 baseline。带对象引用、批量集合、聚合引用或嵌套 DTO 的行保留；无对象面单列为非靶，禁止悄悄减。
2. **矩阵 M**=每个 `interface_id`/surface identity 的终态行或共享分组证据；`missing(B-M)`><0 时必须 partial。行数相等不能代替身份相等。
3. **结论**: `candidate|refuted|not_applicable|unresolved`;`refuted` 必须提供对象同一性、校验位置、拒绝态或 no-owner 证据;`candidate` 仍未动态 confirmed。`unresolved` 禁止伪装成已否证。
4. **共享分组**: 允许同一 handler/同一过滤链/同一 scoped query 分组，但行级仍保留成员定位、key 来源、对象类型和 batch relation;不得把一个控制行号区间或角色字段当作所有行的所有权证明。
5. **未覆盖**: `missing/unresolved` 逐项给位置、原因、补证 owner、下一步；0 命中必须给阳性对照与作用域，否则缺失陈述。

Candidate point.json 除共享契约外,必须包含 `reverse_trace`、`class_axes:{src,bnd,hop}`、真实 `baselines`、`baseline_coverage` 和 `unreached_baseline_entries`;与矩阵、audit_report、chain 使用同一 identifier 对账。没有缺口时 `unreached_baseline_entries=[]`，不得写通用占位说明。

### 5. `verification_spec` 四必答(g4)

`verification_spec`=**请求规格**(cat§3.2:177),合格=让 `dynamic_prober` 产出 §4.1:80 的 `probe{…}`。四必答(注意:折算):① **两个对照身份**=**同权级、不同属主**的账号或租户(禁止一侧匿名,见 §6);② **标识符取值路径**=对方对象 id 从哪来(泄露/枚举/自造)+行号;静态定不了 ->「**待运行实例证据**」+移交 `dynamic_prober`;③ **预期差异**=成功/失败观测差(内容/错误串/长度;「不存在」vs「无权」可否区分);④ **留给对方定的**=真响应差、批量与聚合接口是否逐项校验(annex §5-A)。禁止发请求或重放;禁止自下 `confirmed`(须 `machine_observed`+repro -> `review_attack_validator`,§4.1:91;**纯静态置信 <= `med`**)。

### 6. 定档

cat§3.2:167:「到达正确 handler 但判定可跨」才归 authz 两档,到达错 handler 归 `vuln_route_bypass`(折算 :167)。同权级=本档;跨角色或对象级在而功能级缺 -> `vuln_authz_vertical`;端点不在认证门后 -> `auth_auditor`(cat§3:102「authN ⋔ 归此」),本档只登记消费面。annex §6。

### 7. 状态与停止

`open_items` 三枚(正源 §3,禁止自造、禁止互替;派单 `[K]`):`NEED_RESTORATION`=墙挡校验逻辑 -> 墙类型三值 `packing｜encryption｜obfuscation`(→`extractor`/`code_restorer`)/`NEED_EXTRACTION`=内层未解出/`NEED_SECOND_MEANS`=以反编译产物为证+「二次复验未做」。顶层 `Delivery.status` 仅按当前合同枚举填 `complete|partial|blocked`（禁自封 `achieved`）；`stop_reason` **六值**=`budget_exhausted｜frontier_stalled｜evidence_unavailable｜out_of_task_scope｜operator_halt｜rework_superseded`。
