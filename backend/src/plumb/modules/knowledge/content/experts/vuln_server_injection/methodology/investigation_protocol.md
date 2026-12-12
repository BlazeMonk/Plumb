---
title: "服务端其他注入：定档、清点、覆盖矩阵与字符集分析规程"
doc_class: "methodology"
owner: "vuln_server_injection"
must_read: true
source: {kind: "manual", ref: "config-injection-methodology.md:7,22-30,62-121,179-197 · sink-taxonomy §D/F/J:148,160-161,197,205-207,307,316-321 · catalog:94,104,160,165,172 · contracts §3,§4.5:123,137 · 长表见 annex", at: "2026-10-18"}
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
    - "源码 workdir 可 grep(read-only)、台账本类行可读;deny-by-default -> 错误回显非本档输入"
  stop_conditions:
    - "墙不可读->blocked＋NEED_RESTORATION＋墙类型三值;内层未解出->partial＋NEED_EXTRACTION;缺二次复验->partial＋NEED_SECOND_MEANS"
    - "污点源/构造点/字符集判不出->报告覆盖 partial + open_items/gaps（顶层 Delivery.status=complete）；0 命中且 7 单元复算闭合->报告覆盖 complete、顶层 Delivery.status=complete；核心源码不可读->blocked"
  neighbor_boundary: "vuln_sqli(SQL/NoSQL,三处交界见其规程篇§8)|vuln_code_exec(字符串进命令/代码/模板解释器)|vuln_deserialization(线格式)|vuln_object_injection(原型污染/绑定)|vuln_xxe_xml(XML tag-breakout)|vuln_http_protocol(双端解析/走私)|dynamic_prober·review_attack_validator·chain_analyst|kernel·conductor(派单仲裁)|本档=值→语法meta边界注入八族"
evidence_required:
  - "sink_row_ref（file:line 或 config_key）"
  - "taint_path（源→净化→构造点逐跳行号，含净化那一跳）"
  - "reverse_trace（sink→source 反向链，终态=entry|unreachable|blocked|static_unknown）"
  - "charset_analysis（§4 meta charset＋净化是否覆盖）"
  - "verification_spec（§6 四必答，交 dynamic_prober）"
  - "coverage_statement（§3 八族矩阵＋0命中两件套）"
  - "baseline_provenance（§3A accepted attack_surface/interface_inventory 来源）"
  - "coverage_reconciliation（§3A B/M 身份差集与非接口面 ledger）"
---

## 概述

适用:本档(`vuln_server_injection`,E 类,`本地可写`)清点**服务端「其他」注入**——注入面=「值→宿主解析/查询/格式语法 meta 边界」(母本 config-injection §0.2「值变指令」),**非 SQL、非命令、非反序列化**;判真实基线覆盖、sink→source 反向链、注入字符集(g1)、值变指令回溯、交验设计。不适用(详 §1):SQL/NoSQL→`vuln_sqli`、命令/代码执行→`vuln_code_exec`、反序列化/原型污染→`vuln_deserialization`·`vuln_object_injection`、XML→`vuln_xxe_xml`、走私/双端解析→`vuln_http_protocol`。

## 下一跳

- [适用性矩阵](../techniques/applicability_matrix.md) —— 选招/证伪/取 payload 与字符集值域。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 交付前自查误判信号。
- [书架地图](../overview.md) —— 看已落地格子。
- [阅读协议](../common/discipline/reading_protocol.md) —— 读法与申报口径,起草区豁免。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

### 1. 定档判据(越界=交付无效)

凡「一个**值**跨过宿主语法 meta 边界」、宿主**非** SQL/OS 命令/反序列化线格式者归本档。primitive=母本 config §0.2「**值变指令**」(writer 当字面·parser 当 meta,annex §1)。
**八族(覆盖矩阵行,格子清单)**:①LDAP 查询 ②XPath 查询 ③SMTP·邮件头 ④CRLF·HTTP 头·响应拆分 ⑤日志伪造 ⑥配置格式(env/prop/yaml/INI/DSL) ⑦JNDI-lookup 串 ⑧模板·表达式(SSTI/SpEL/OGNL/EL)。
**归邻档(逐条,出处 annex §0)**:SQL/NoSQL(含 `$where`)→`vuln_sqli`(**LDAP/XPath/`$where` 三处交界正源=其规程篇 §8**;taxonomy §D 同表 -> SQLi 禁止清点、归本档);命令/代码执行→`vuln_code_exec`(入口「字符串进解释器」-> **⑧ SSTI/EL/JNDI 达成 exec 属它**,本档只清点位置+字符集、**双类申报**§7);原型污染/绑定→`vuln_object_injection`;线格式反序列化→`vuln_deserialization`;XML tag-breakout→`vuln_xxe_xml`;走私/双端解析/路由→`vuln_http_protocol`;开放重定向→`vuln_authz_*`/`chain_analyst`。

### 2. 清点规程

按族取 sink 签名(**grep 表+行号 annex §2**):LDAP/XPath·模板/JNDI·CRLF/邮件头·日志写·配置 setter→write path(母本 §3.1/§3.2)。**一条**=`sink_row_ref`=拼接原文行 `file:line`+值来源+净化函数名或「grep 0 命中」;配置族给 `config_key`+write path。禁止清单条数当有效面。**申报**=`findings.kind=vuln-server-injection`(连字符,正源 contracts §4.5 本档行,禁止下划线),消费方引 §4.5:123 原集合(禁止扩充)。逐点六件套;`point_id`=族+入口+sink+charset+变体;filter/DN、reload、日志读者均拆点。

### 3. 本类 sink 覆盖矩阵(g3;E 类专属义务)

「无发现」合法但必须附**覆盖缺口**说明,E 类**必须附本类八族覆盖矩阵、真实接口/攻击面 coverage matrix 与 reconciliation**(折算自 contracts §4.5:137+catalog:160;禁止写「覆盖说明」)。**矩阵=行(真实 baseline identity × 八族适用性)× 列(字符集是否判出 §4+消费/回显面+reverse_trace 终态+结论)**。结论值域:**candidate|refuted|not_applicable|unresolved**(禁止「看过」充数),`refuted` 带 `falsify_by`+行号(技法篇)。**分母**=accepted `interface_inventory` 真实 identity ∪ 八族命中行中的已映射面;如注入可选 `attack_surface`,其 identity 只作语义补充;切出行计入分母、单列「非靶」;禁止悄悄减。**未覆盖**=差集逐项「位置＋为何没走＋谁能补」落「已派发」或「显式 skip＋reason」(`[K]` 派),进 `ar:coverage/matrix.json`。**0 命中两件套**:①阳性对照(同次普查命中异类 >=1);②作用域写死「本资产无」;禁止外推产品线;缺「值→meta 升级验证」的 0=**缺失陈述;禁止当否证引**(annex §4)。

### 3A. 真实基线消费、sink→source 反向链与非接口面(g3)

每次审计先读取 `context/product_material_index/static_baselines.json` 中 accepted 的 `interface_inventory`，并把其真实 identifier 集合记为接口分母 `B`；如注入可选 `attack_surface`，仅将其作为组件与边界语义补充。不得先从全库 grep 生成分母，也不得用数字循环、历史报告、非 materials-index 文件或接口名启发式替代。每个 interface row 必须定位到真实源码/配置文件与 handler/symbol；来源或入口不清时只能 `unresolved/gap`，不得静默排除。

审计工作从本类八族 sink 开始反向追：先定位 sink 行，再逐跳追构造、参数封装、调用者、路由/协议入口或配置导入入口；每跳给出 `file:line` 与真实控制/数据语义。反向链不得停在 handler、facade、service、DAO、注解或配置 setter 就终止；只有得到映射回 accepted baseline 的 `entry`、有作用域与拒绝态语义的 `blocked`、有调用图/常量证据的 `unreachable`，或明确补证 owner 的 `static_unknown` 时才能定稿。反向终态必须与正向 taint path 一致。只给正向链或只给 sink 计数，g3/g5 不允许写 `complete/achieved`。

非 HTTP 入口与接口外可达面必须单独建 ledger：自定义 TCP/UDP 端口与二进制协议、本地 IPC/socket、scheduler/job/queue 消费、agent callback、内部管理 probe、配置导入/restore、容器或 bridge 内部入口均按 accepted `attack_surface` identity 登记。无法映射到当前 baseline 的面写 `unmapped_baseline_gap` 并交给 surface_mapper/api_extractor，不得删除分母。每条非接口面记录 `baseline_key`、identifier、入口/监听位置、协议或调度语法、输入来源、sink/reverse_trace 终态、证据 refs 和补证 owner。

`coverage_matrix.csv` 每行使用真实 baseline identity，建议列：

```text
baseline_key,baseline_identifier,row_locator,source_path,handler_line,method,path_or_symbol,
family,source_input,construction_line,sanitizer_state,charset_state,sink_location,
consumer_or_oracle,result,group_id,basis,falsify_by,falsify_line,evidence_refs,
point_ids,audit_state,unresolved_reason,makeup_owner,next_step
```

结果值域固定为 `candidate|refuted|not_applicable|unresolved`。八族矩阵只能作为类别轴叠加在这个真实分母上，不得替换接口/攻击面身份。同一过滤链、同一入口或同一配置解析器允许共享分组，但必须给出 `group_id`、共享实现的 `file:line`、分组成员定位、成员数、适用条件；一个泛化 grep observation 或一个控制区间不得复制给全部行。出现 `head`/`head -n` 截断、SIGPIPE、遗漏材料索引登记的源码/配置根、字符集只部分验证时，相关行只能 `unresolved/gap`，不能 `refuted/not_applicable`。

`coverage_reconciliation.json` 必须记录：baseline key、输入文件/evidence、解析行数、矩阵 identity 集合 `M`、分母 `B`、`missing(B-M)`、`synthetic(M-B)`、duplicate/ambiguous identity、非接口面 ledger、candidate/refuted/not_applicable/unresolved 计数、point_id 映射、共享分组引用和未消费/未解析清单。`analysis_report.md` 顶部的接口与非接口覆盖率必须由该 JSON 或同一 source 数据计算；两者不一致时按低者并置 `partial/top_gaps`。

### 4. 注入字符集分析(g1;特有输出增量 contracts:137)

每族判其宿主语法 **meta charset**(哪些字符是边界)+净化是否**覆盖该 charset**。**各族完整 charset 值域=技法篇 §1,本篇给判据+LDAP 内样**。LDAP:**search filter**(RFC2254 `\ * ( ) NUL`)与 **DN**(RFC2253 `\ # + < > , ; " =`+首尾空格)是**两套**(判例 annex §5),**只滤一套=漏判**。他族 charset=技法篇 §1(XPath/CRLF 单双/配置 V1–V10/模板探测集)。净化对照须给**函数名+定义行** 或「grep 0 命中」;黑名单不全(只滤 `\n` 漏 `\r`)=未覆盖。**判不出 charset -> 待定档**,禁止默认「已净化」。

### 5. 值变指令回溯与二阶

按 §1「值变指令」逐 sink 问:writer 是否当字面落盘/拼串、parser 是否按语法 token 化(`\n`=新行、`]`=section、`(`=filter 边界)?不对齐=根因。**源面**禁止只查 HTTP:参数/header/cookie/body、上传文件名、**数据库二阶值**、消息队列、配置 restore/import(annex §3)。`taint_path`=逐跳 `file:line` **且必含净化那一跳**。污点源须**攻击者可控**:源自 `uniqid()`/int/硬编码者**非可控 -> sink 存在不成立注入**(判例 annex §5)。二阶:写侧「成功」;禁止等于「被下游 parser 重解析」(须查 trigger 重载/重启/restore)。

### 6. `verification_spec`(g4,交 `dynamic_prober`)

=**请求规格**(catalog §3.2:177);合格=让 `dynamic_prober` 产 `probe{…}`。四必答(本档折算,annex §6):①输入形态=入口+字段/构造点+该族 payload(含 charset 编码态);②预期差异=错误族文本/结果形状/响应头新增(CRLF)/日志新增行/带外产物(JNDI 回连·poison→include);③对照=良性同形+消费者确证跑过;④留给对方定的(写「**待运行实例证据**」+移交 `dynamic_prober`)=值是否真跨 meta 边界、引擎/容器是否拒换行(annex §6)。

### 7. status·停止·双类（g2 活形式）

三枚 token(正源 contracts §3,禁止自造互替,派单 `[K]`):`NEED_RESTORATION`=墙不可读->墙类型三值 `packing｜encryption｜obfuscation`(→`code_restorer`/`extractor`)/`NEED_EXTRACTION`=内层未解出(→`extractor`)/`NEED_SECOND_MEANS`=引还原产物缺二次复验。顶层 `Delivery.status` 仅按当前合同枚举填 `complete|partial|blocked`（禁自封 `achieved`）；`stop_reason` 六值=`budget_exhausted｜frontier_stalled｜evidence_unavailable｜out_of_task_scope｜operator_halt｜rework_superseded`。**双类申报**:同位置多类->照常申报(`[K]` 标冲突、`conductor` 按 catalog §3.2 仲裁),禁止因「另一档大概也会报」就不报、禁止自裁。日志 poison→LFI/JNDI→RCE 链(含 Log4Shell ⑤×⑦)归 `chain_analyst`(annex §7)。`retro_adversary`=「**T 类**判负 100% 复核、**其余抽查**」(catalog §3.1)优先级高于本档。
