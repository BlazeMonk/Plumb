---
title: "加密原语误用：静态清点、合格线与覆盖规程"
doc_class: "methodology"
owner: "vuln_crypto_misuse"
must_read: true
source: {kind: "vault", ref: "本项目 contracts/catalog/taxonomy 与历史 annex", at: "2026-10-22"}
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
    - "workdir 可 grep（ro）＋台账本类行可读；deny-by-default -> 密码学后果非本档输入"
  stop_conditions:
    - "墙不可读 -> blocked＋NEED_RESTORATION＋墙类型三值"
    - "内层未解出 -> partial＋NEED_EXTRACTION"
    - "反编译产物缺复验 -> partial＋NEED_SECOND_MEANS"
    - "调用点无原文行或来源跳断 -> partial＋open_items"
    - "须判可解性/扩展/oracle ->「待运行实例证据」移交 bypass_tester"
    - "须行为差异 ->「待运行实例证据」移交 dynamic_prober"
    - "0 命中且 8 个加密误用语义单元均复算闭合 -> 报告覆盖 complete、顶层 Delivery.status=complete；存在未闭合单元 -> 报告覆盖 partial + gaps/open_items，顶层 Delivery.status=complete；核心源码不可读 -> blocked"
  neighbor_boundary: "cred_config_hunter=秘密本体|auth_auditor=会话流程与重放|sca_analyst=组件版本面|vuln_ssrf=出站目标可控|bypass_tester=密码分析成立|dynamic_prober=行为验证|review_attack_validator=confirmed 与重放|chain_analyst=链组合|poc_author=脚本|extractor、code_restorer=还原|kernel=派单/台账/终态/门禁/冲突标记|本档=清点、回溯、覆盖与 verification_spec 设计;禁止本档=执行、发请求、重放、还原、自记终态"
evidence_required:
  - "sink_row_ref（file:line/config_key）"
  - "primitive_form（算法/模式/IV 形态，禁止值）"
  - "secret_origin_hop（来源跳或 grep 0 命中）"
  - "verify_path（验签失败与缺失分支行号）"
  - "verification_spec（§5 四必答）"
  - "coverage_statement（§6）"
  - "per_point：完整请求或触发条件与 CU/SR/US/分支绑定（§5）"
  - "baseline_provenance（§1A：真实基线 key、文件、行身份与快照）"
  - "coverage_reconciliation（§6：基线身份集合 B/M 逐项差集）"
---

## 概述

适用:本档(`vuln_crypto_misuse`,E 类,`sandbox: read-write`)在源码目录做**加密原语与协议校验误用**的清点、单条合格线、覆盖声明与停止判据(stage `S10`/`S11`);秘密本体登记、会话流程、组件版本面、行为验证与密码分析成立判定不适用(§8)。骨架=清点(§1–§2)→回溯(§3–§4)→交验(§5)→覆盖/停止(§6–§7)→定档(§8)。

## 下一跳

- [适用性矩阵](../techniques/applicability_matrix.md) —— 取 CU/SR/US 值域、选招或证伪某招。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 交付前自查九族与越权信号。
- [书架地图](../overview.md) —— 看已落地格子。
- [阅读协议](../common/discipline/reading_protocol.md) —— 读法与申报口径(起草区豁免)。

## 正文

交付效率：终稿文件不少于两个时，优先生成一个批量提交计划并用 `plumb_artifact_submit_batch`（若已注册）；计划只列本档最终文件，计划和输出文件都留在当前 session。跨类不变性由宿主在 taskpack 中的 `cross_class_integrity` 快照独立核查，专家引用该 evidence_id 即可，不要自造跨类 manifest 或把可主机核查义务转成等待外部材料。
交付状态分层：Delivery 顶层 `status` 是本执行/交付完成度 token；研究覆盖 partial 固定表达在 static-audit-summary 的 `full_analysis_status`、reconciliation 的 blocking gaps、`top_gaps` 与 open_items 中。已完整保留全部 baseline 行、真实 result、候选/无候选和 next owner 时，顶层 status 用 `complete`；不要将合法 partial 覆盖误写为协议级 incomplete。旧产物修复：复用宿主指派的 previous attempt 帧和 retry feedback，逐字段修复机器指名的问题；`common/scripts/normalize_static_delivery.py` 只是 KB 规则参考，不是远端可执行文件，不要上传或在 /home/product 搜索它。

### 增量分析与不适用证据

接口身份台账保持完整，实际分析按源码快照下的实现方法、配置消费者与可信调用关系推进；同文件不等于同安全语义。允许单行分析单元，只有能证明共同消费者、参数来源和生效条件时才归等价组。未分析的单行组不是格式错误，不应为通过检查而编造组例外或合并不同方法。

无本类 sink 的排除使用真实方法及必要下游的 applicability_trace，不虚构 sink-to-source 链；存在密码消费者时才沿其反向追踪。尚未检查实现写 not_analyzed；已检查但在具体定义、配置或分派处受阻才写 static_unknown。两者都保留 gap，不计闭合。

返工先读取宿主指派的前序 matrix、reconciliation 与 point 制品，不到原始源码生产会话猜测报告路径。复用来源快照一致的索引和已核实证据，优先处理未闭合分析单元；复用不等于继承验收。最终报告、Delivery 和门禁自评必须一致，未闭合不得把 partial 改成 complete。其他专家文件不修改是执行范围约束；缺少宿主指派的历史证明时，不编造跨类文件不变的证据。

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

### 1. 清点与格线(g3 投影)

CU 九格值域=技法篇 §1(禁止另立)。分母**折算**=taxonomy §M 子类 7 行(:382-388,上游无计数)并 catalog:107 七形态去重成 CU1–CU9(annex §1);taxonomy:384「详见 R3」-> 秘密本体让渡 §8。禁止抄密钥/IV/salt/证书/token 值,只写形态(长度+字符集)。申报=`findings.kind=vuln-crypto-misuse`(连字符;禁止下划线)+contracts §4.5:123 原集合(禁止扩充);六类前缀(正源 contracts §1)。

### 1A. 真实基线消费与分母对账(g3 前置)

每次审计先读 kernel 注入的 `context/product_material_index/static_baselines.json`,按 accepted `interface_inventory` 定位**实际文件**并解析真实表格内容;若注入可选 `attack_surface`,仅用于补充组件/信任域语义。禁止只用报告摘要、历史任务或数字区间生成分母。入口分母=当前 Work Order 分配的 accepted interface rows;密码学分母=这些入口映射到的加密调用、配置消费者与验证分支，再按 CU/SR/US 折算。两分母可以一对多/多对一，但必须用 `coverage_matrix.csv` 显式记录映射和差集。

基线消费基线:

- 解析的 CSV 不得假设固定列或固定行数;空值、多行字段、转义、重复 identifier 都必须保留。
- 记录 `coverage_reconciliation.json`:`baseline_key`、输入文件/证据 ref、解析行数、矩阵行数、`missing(B-M)`、`synthetic(M-B)`、重复 identity、让渡行、未追踪 row。
- 无密码学信号的入口可写 `audit_state=reviewed/result=not_applicable|not_observed`,并给行级或分组依据;**禁止为这类行伪造 CU/SR/US**。轴值用 `n/a:<reason>` 结尾表达,并保留原因。
- 批量生成 coverage rows 可以,但必须从真实基线行复制 identity 和 method/path/symbol;数字循环只能作为技术实现，不得作为业务身份来源。
- 同一证据 observation 可被多行引用，条件是这些行确实共享同一代码/配置/控制面,并且矩阵记录分组范围、成员定位与适用依据。禁止把 baseline-index observation 或单一关键词未命中复制给所有负样本。
- 初筛结论和完整追踪结论必须分开;仅由字符串过滤形成的“无面”结论只能开 `unresolved/gap`，不得升格为已否证。

对账必须以身份集合，而不是数量:分配基线集合 B、矩阵 identity 集合 M,逐一报告遗漏、越界、伪造、重复、身份碰撞与映射冲突。

### 2. 单条合格线(g1、g2;g2 活形式)

g1「oracle 或误用配置双证其一」=其一落原文行:**误用配置**=原语选择错误可静态断言(技法篇 §2)|**oracle**=给可区分判定面行号(padding 可分/`equals` 布尔/时间差),禁止断言可解性。g2 四件:① 调用点原文行(算法串或常量形态+`file:line`);② **来源跳**(到定义行或「grep 生成函数 0 命中」);③ **US 归属**(技法篇 §1);④ **判定档三值**(§6③)。缺 ② -> `partial`+`open_items`;缺 ④ -> 禁止计分子。

### 3. 秘密与生命周期回溯(CU4/CU5/CU6 四问)

逐问答,缺一 -> 待定档;禁止判否:① **来源态**=编译期常量/出厂占位符未替换/运行期派生;② **轮换判据**=`kid` 并存、部署期生成、跨版本是否替换;③ **熵来源**=CSPRNG 还是 `Math.random`/`java.util.Random`/`rand()`/时间种子/`uuid` v1/`new Random()`;④ **阴性对照**=per-install 随机+服务端存储+HMAC ->「已否证」+行号,禁止记「密钥面不存在」(判例与签名表 annex §2–§3)。分界 §8。

### 4. 验签路径回溯(CU8 三问+两构型)

① **算法从哪来**=固定配置/`header.alg`/消息内嵌证书(abb:147,425);② **失败与缺失分支**=无签名元素、签名段空、抛异常、返回值未用、`catch` 后继续 -> fail-open,须给分支 `file:line`(判例 annex §4);③ **覆盖范围**=签名覆盖元素与被取值字段是否同一(Response/Assertion、Reference 外)。**构型 A 长度扩展**:`H(secret ‖ data)`+Merkle-Damgård -> 成立;`H(data ‖ secret)`;禁止成立(前后缀分列 annex §4)。**构型 B 编码规范化差**:验签原文取解码前还是后、归一是否在验签后。两构型只登记;真做/稳定/可解 ->「**待运行实例证据**」+`bypass_tester`。

### 5. `verification_spec`(g4,交 `dynamic_prober`)

合格=能产出 `probe{request_ref,response_ref,observed_delta}`。**逐点拆分(g5)**:`point_id`=`CU`族×入口×`SR`×`US`×验证分支×变体;独立调用点、来源、消费环境、失败分支或 oracle 通道成一点。HTTP 给候选、良性同形与非恶意请求;本地点写触发式及输入格式、密钥/证书、算法开关、执行与权限。

**g4 静态终态口径**：静态审计阶段不执行请求，也不代派动态任务。只要每个受影响点发布完整 `probe{request_ref,response_ref,observed_delta}` 四必答、指明 `handoff_owner=dynamic_prober`，g4 即为 `met`；不得仅因“动态验证尚未执行/动态工单尚未生成”把本次静态交付置为 `partial` 或把 g4 记为 `unmet`。未执行的动态验证只能写入 `open_items` 并描述后续触发条件，不降低静态交付状态，除非 verification_spec 本身缺失或不完整。

每个 `point.json` 除共享契约外,还必须显式包含并保持与 `audit_report.md`/`chain.md`/矩阵行一致:

```json
{
  "class_axes": {
    "cu": "CU1-CU9 之一",
    "sr": "SR1-SR4 之一",
    "us": "US1-US4 之一"
  },
  "baselines": {},
  "baseline_coverage": "covered|partial|unclear",
  "unreached_baseline_entries": [
    {"baseline_key":"interface_inventory","identifier":"...","reason":"partial/gap 具体原因","next_owner":"...|none"}
  ]
}
```

`unreached_baseline_entries` 描述本点影响但未完成必要追踪的**真实基线身份**;没有缺口时给 `[]`,不得写“600 减候选数”或通用占位说明。四必答:①入口与被验字段及载荷三型;②错误族/时间差/带外差异;③良性与非恶意对照、消费者确证;④行为验证交 `dynamic_prober`,密码分析成立交 `bypass_tester`。

### 6. 覆盖矩阵(g3 活形式)

「无发现是合法结论但必须附**覆盖缺口**说明」。独立必交产物为 `coverage_matrix.csv`（或 schema equivalent）+ `coverage_reconciliation.json`，不得只把矩阵放在单个 point 的报告附录里。

固定 CSV 列（等价 schema 可改键名，不得省略语义）:

```text
baseline_key,baseline_identifier,sub_item_id,row_locator,method,path_or_symbol,component_or_surface,cu,sr,us,group_id,group_condition,exceptions,analysis_state,audit_state,result,basis,reverse_trace,source_or_config_location,evidence_refs,point_ids,lateral_scope,unresolved_reason,makeup_owner,next_step
```

行式纪律:

1. **侧向分母**:`interface_inventory` 真实行+当前派单的排除项与让渡行;可选 `attack_surface` 行只做语义对照;`cred_config_hunter` 辖区单列，禁止悄悄加减。多个 sink 或变体允许多行;不得算术展开 `入口×CU×SR×US` 权重来充值。
2. **类别格**:CU/SR/US 来自技法篇 §1 值域;不适用/未观察到时保留真实方法、路径或符号，并写 `n/a:<reason>`，禁止杜撰轴值。
3. **分子**:`audit_state=traced_complete` 或 `reviewed_grouped`;`result=candidate|warning|refuted|not_applicable|not_observed|unresolved`。静态不可判写“待运行实例证据”+owner。review 研究结论与 status token 分开，`unresolved` 禁止伪装成已否证或 achieved。
4. **行级/分组依据**:无密码学信号的入口需要真实基线行身份+实际消费证据;可按共享实现分组，但必须提供共享 source/config/control 位置、分组范围、成员定位和工具/命令 observation，禁止只引用 baseline-index observation 或全库 grep 0 命中。
5. **差集**:`unresolved/uncovered` 和 `unreached_baseline_entries` 逐项给「位置＋为何没走＋谁能补＋下一步」，并写 `已派发/显式 skip/待上游材料`;未完成大小写全量正则不算必经词，只算规则文件中的证据。
6. **审查口径**:0 命中=真实分母逐行复算完成+阳性对照(同次普查异类 ≥1)+作用域写死;否则只能 partial。覆盖负结论必须可由 reviewer 使用同一基线文件重新定位并复算 B/M 差集。

7. **基线补证 pass**:在把大量行落为 `static_unknown/gap` 前，必须先做一轮入口→真实代码/配置消费者补证；同一批接口可以先构建 entry-to-source map,再按 handler 方法、服务实现、配置键或调用分支归并。每个未闭合身份要补：真实入口映射、已读源码/配置位置、剩余断点、缺失文件/类/配置，以及能推进闭环的 next owner;确无可密码消费时写 `not_applicable/excluded`，而非保留泛化 `downstream reachability unresolved`。

### 6A. 覆盖结论、认证前提与 blocking_controls(伪闭合禁止)

1. **覆盖及反向链**:`reviewed_grouped` 只表示组织方式，不代表闭合。凡声明 `covered/refuted/not_applicable`，必须提供可复算的行级或等价组级 **reverse_trace**，从实际密码操作、密钥使用、TLS 配置消费或真实方法实现反向追踪到 accepted baseline identity 或显式 `unreachable/blocked/static_unknown` 终态。`not_applicable` 须给真实方法实现、必要下游调用与不适用依据;接口名、通用 generator basis、全库检索零命中或“本组无密码功能”不能闭合。
2. **等价分组**:允许共享 handler、filter chain、密码封装或配置消费路径的接口复用同一组证据；但每行保留 baseline identity、真实方法定位、`group_id`、适用条件与例外。组证据必须说明共同链路、关键配置/参数来源和成员匹配条件；组内认证范围、密钥来源、算法参数或调用分支不同则拆组或补差异链，不得把代表行结论推广到全部成员。无法证明等价的行保留 `gap/unresolved`。
3. **认证前提与 blocking_controls**:`auth_precondition=user|admin|internal` 时，必须登记支撑该前提的真实控制：auth filter/interceptor、被消费的认证注解、必需 header/session/cookie 字段与校验代码，或网络访问限制；给定义位置、注册/调用位置、生效范围与拒绝行为。字段名或注解存在本身不代表 enforced。`blocking_controls` 不得为空；证据不足时写待核控制并令 `blocker_state=unclear`、`blocking_control_coverage=partial|unclear`，不得补造位置或写 `covered`。确无认证限制时，应依据证据修正 `auth_precondition`，不得保留 user/admin/internal 与空控制表的矛盾组合。
4. **控制语义**:认证控制即使不能阻止已到达该身份的候选链，也要登记其入口访问前提;不能以“无需额外控制”为由省略已有认证控制。在 chain/audit_report 中区分“限制谁能到达入口”与“是否阻断同身份下候选”。
5. **结论自洽**:未分析身份、缺反向链、未证明分组等价、未核实认证前提或其他未闭合缺口，必须同步进入 coverage matrix、reconciliation、analysis_report `top_gaps`、open_items 和相关 gate；此时 `full_analysis_status` 不得写 `complete`。候选数量、静态闭合和后续动态验证分别表达:存在候选不自动 partial，完整 `verification_spec` 未执行动态不自动 partial，但上述静态覆盖缺口必须如实降低状态。

不合规而静态无利用路径 -> `warnings`,禁止当候选(注意:归属折算 contracts §4.1:68;判例 annex §6)。

### 6B. 负样本闭环与 `no crypto sink` 分组复证

大量 `not_applicable` 不是通过标签完成的;`n/a:no crypto sink` 只能是真实方法/配置消费复证后的结论。禁止用一个全库 `no-crypto-observed-group` 覆盖 600 个接口行。闭环规则:

1. **先按真实消费面分组**:从旧矩阵或当前候选矩阵中，把负样本按实际 source file/implementation class/config consumer/control branch 分组;baseline identity 只用于行级成员定位，不作为分组键。一个真实源文件中的多个 handler 可以共享一组，但该源文件中的调用路径、配置消费、认证/协议范围或下游分支不同必须拆组。
2. **每组一次真实负样本 pass**:读取该源组真实 handler、DTO、服务实现或配置消费者;记录检查范围(file:lines/config keys)、检索过的 crypto API/常量/配置键类别、实际到达的下游调用、以及用于排除噪声的阳性对照。组对象必须声明 `member_coverage_ids`、`equivalence_conditions`、逐行 `member_bindings` 和 `exceptions`。
3. **行级回填**:确无可消费面时保留 `not_applicable`,但 `class_reason` 必须指明真实方法/配置与被排除的消费类别，例如本方法只按会话派生 ID 读对象、已检查固定 AES 封装未到达、或本配置键只被日志消费;仅写 `no crypto sink`、`no attacker-selected crypto input` 或 baseline-index 级别结论不合格。
4. **不可判定的行不得伪装成负样本**:源文件/配置缺失、调用无法解析、下游分支读不到、或只能从入口名推测时，写 `static_unknown/unresolved` 并挂 `gap_ids`、`makeup_owner`、`next_step`。
5. **候选与负样本互不扩张**:已判定 candidate 保持原 point/chain;负样本分组不得把 candidate 的同一 handler 或同一密钥/验签分支悄悄声明为不适用。reconciliation 与 `analysis_report.md` 必须报告每个负样本组的成员数、真实组数、缺口与复核入口。


### 7. status selector

三枚 token(contracts §3:54;派单 `[K]`):`NEED_RESTORATION`=墙不可读 -> 墙类型三值 `packing｜encryption｜obfuscation`/`NEED_EXTRACTION`=内层未解出/`NEED_SECOND_MEANS`=引反编译产物缺复验(详表 annex §7)。加密墙熵判据归 `extractor`,禁止本档自算(plb:185)。顶层 `Delivery.status` 仅按当前合同枚举填 `complete|partial|blocked`（禁自封 `achieved`）；`stop_reason` 六值=`budget_exhausted｜frontier_stalled｜evidence_unavailable｜out_of_task_scope｜operator_halt｜rework_superseded`。

### 8. 定档与双类

辖区(活形式):**原语/算法/oracle/trust-all=本档**|会话流程=`auth_auditor`|秘密本体登记(原值+28列凭据清单)=`cred_config_hunter`(cat:168,186;禁止重复定义)|JWT 原语层(签名算法/密钥混淆/密钥强度)在本档、会话管理/重放/流程在 `auth_auditor`(cat:176)|出站 TLS:目标可控=`vuln_ssrf`(其规程篇已写「`vuln_crypto_misuse`=出站 TLS」)、校验弱化=本档|组件版本与 advisory=`sca_analyst`、误用形态与后果=本档,禁止互抄。他档移交口径=技法篇 §4(活形式)。同行双类 -> 照常申报,`[K]` 标冲突、`conductor` 仲裁(cat:168)。`retro_adversary`「**T 类**判负 100% 复核、其余抽查」(cat:80)可推翻「已否证」;优先级 cat:196(禁止P5)。
