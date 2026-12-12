---
title: "对象绑定 sink 清点、覆盖与三证交验"
doc_class: "methodology"
owner: "vuln_object_injection"
must_read: true
source: {kind: "external", ref: "spring.io CVE-2022-22965 · cwe.mitre.org 915/1321 · portswigger prototype-pollution（检索 2026-10-17、置信度 中）· 母本 taxonomy:179-186,433-436,547,550 · escalation:42,186-193,221 · contracts §1,§3,§4.5 · catalog:138-190", at: "2026-10-17"}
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
    - "workdir 可 grep（ro）＋台账本类行可读；定性前 §2 清点与 §3 记账已走完；属性集可读"
  stop_conditions:
    - "墙不可读 -> blocked＋NEED_RESTORATION＋墙类型三值；封装未解出或以反编译产物为证 -> partial＋NEED_EXTRACTION／NEED_SECOND_MEANS"
    - "属性集或副作用读取点不可定 -> 报告覆盖 partial + open_items/gaps（顶层 Delivery.status=complete）；0 命中且 6 单元复算闭合 -> 报告覆盖 complete、顶层 Delivery.status=complete；核心源码不可读 -> blocked"
  neighbor_boundary: "vuln_deserialization=载荷类型标记 | vuln_code_exec=表达式求值与 SSTI | vuln_xxe_xml=XML/SAML parser | auth_auditor=断言校验与松散比较 | vuln_business_logic=状态机与共享状态 | vuln_http_protocol=HPP 与重复参数首末 | vuln_server_injection=配置格式注入 | dynamic_prober=交验执行 | review_attack_validator=confirmed 与重放 | bypass_tester=绕过三态 | chain_analyst=链组合 | extractor/code_restorer=解包 | kernel=派单/台账/门禁 | conductor=双类仲裁 | 禁止本档=清点、覆盖、三证、副作用登记、交验、停止"
evidence_required:
  - "sink_row_ref（file:line＋格号）"
  - "taint_path（逐跳行号）"
  - "attributed_prop（属性名＋声明行）"
  - "side_effect_ref（读取行＋sink 行）"
  - "reachability_precondition（前置态或显式无）"
  - "verification_spec（四项，交 dynamic_prober）"
  - "coverage_statement（分母/分子/未覆盖＋对照）"
  - "baseline_provenance（§3A：materials index 指向的真实基线 key、文件、行身份与快照）"
  - "coverage_reconciliation（§3A：基线身份集合 B/M 逐项差集）"
---

## 概述

适用:源码里做**绑定/映射进对象图类 sink 的普查、覆盖记账、三证定性、交验设计与停止判定**(本档=`vuln_object_injection`,E 类)。不适用:发请求与重放、绕过裁决、链组合、脚本固化、还原解包。清点记账=§1–§3|定性交验=§4–§5|状态停止=§6。

## 下一跳

- [适用性矩阵](../techniques/applicability_matrix.md) —— 选招、取 K/S 值域、证伪。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 报候选或写覆盖声明前自查。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律与申报。

## 正文

### 1. 执行方与定档

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。
申报 `findings.kind=vuln-object-injection`(连字符,禁止下划线=`expert_id`){`sink_row_ref`,`taint_path`,`location`,`verification_spec`};引用走六类前缀 `ev:/dl:/wo:/ar:/env:/ctl:`(contracts §1)。每个候选另落共享契约六件套;`point_id`=通道+入口/接口+属性+副作用+变体。同一入口中不同属性或不同副作用必须拆点;前置态未闭合时 `trigger_style` 至少写 `stateful` 并列全条件。

**定档判据**:只问「被写对象**类型/shape 由谁定**」——**载荷类型标记**(`O:`/`@type`/pickle opcode)-> `vuln_deserialization`|**代码定死**(类名在源码里,攻击者只定键值路径)-> **本档**(§4)|**两可** -> **双类申报**(禁止私了漏报),`[K]` 标冲突、`conductor` 裁(cat§3.2)。禁止**按叫法定档**(一词三用 annex §1-C)。

### 2. 五通道清点(g2)

**五通道**(签名全表 annex §2)① **框架模型绑定/autobinding** ② **对象合并与键路径递归写** ③ **变量作用域注入** ④ **属性名字面可控的属性写** ⑤ **JSON/结构化字段→setter 或 dict 键绑定**,**只取「类型由代码定」的形态**。

**一行证据=六项**:`file:line`+`通道格号`+`绑定调用原文`+`被写类型与属性集来源行`+`净化声明`(有名有行或显式 0)+`认证前/后`;缺任一 -> **待定档**。**绑定型 vs 输出型**:`@ModelAttribute` 挂 **handler 形参**才是绑定面,挂方法上=模型供给;未区分者 -> **未覆盖** 禁止已否证(annex §1-P/§1-Q)。

### 3. 覆盖矩阵(g3)

先做 **§3A 真实基线对账**，再落类别矩阵。独立必交产物为 `coverage_matrix.csv`（或 schema equivalent）与 `coverage_reconciliation.json`；不得只把矩阵放在单个 point 的报告附录里。

**格线**:行=6 运行时(JVM/Java·.NET·PHP·Python·Ruby·Node)× 列=§2 五通道①–⑤ -> **30 格**=4 子类×6 运行时+通道⑤×6(**本档折算**,母本;禁止自带;排除子类 annex §2)。**语义不存在 -> 合法空;禁止未覆盖**(annex §1-P)。

建议 CSV 列（等价 schema 可改键名，不得省略语义）:

```text
baseline_key,baseline_identifier,row_locator,source_path,handler_line,method,path_or_symbol,component_or_surface,runtime,channel,control_level,sanitizer_state,result,group_id,basis,falsify_by,falsify_line,evidence_refs,point_ids,audit_state,unresolved_reason,makeup_owner,next_step
```

结果值域使用 `candidate|refuted|not_applicable|unresolved`；`refuted` 必须带具体技法名、`falsify_by`、机制 `file:line`，`not_applicable` 只能写通道语义在真实入口不存在或主体非对象图绑定的证据。`unresolved` 只能如实写缺口，不得升级为 `refuted`。

义务 **①–⑤ 单一活形式在此**:① **分母**=30 格命中行+台账未走者(框架自带绑定器计入;禁止悄悄减);**口径自报**:高噪声 token 独占 -> 重切并写切出行数,**签名命中数;禁止当调用点数**;② **每行落控度与净化态**(技法篇 §1),不可判 ->「**待运行实例证据**」+移交 `dynamic_prober`(禁止猜默认值);③ **分子**=走完 §2 六项的行,结论三值**候选/已否证/待定档**,已否证须带 `falsify_by`+行号;④ **未覆盖**=差集逐项(位置+缺因+谁能补)进 `ar:coverage/matrix.json`,落已派发或 skip+reason;⑤ **0 命中两件套**=阳性对照(同次普查异类命中 >=1)+作用域写死;禁止外推,**缺失陈述;禁止当否证**。无发现是合法结论但必须附**覆盖缺口**说明,E 类必须附**本类 sink 覆盖矩阵**。

### 3A. 真实基线消费与逐行对账(g3 前置)

每次审计先读 kernel 注入的 `context/product_material_index/static_baselines.json`，按 accepted `interface_inventory` 定位**实际文件**并解析真实表格内容；若注入可选 `attack_surface`，用它补充组件与非接口语义。禁止只用报告摘要、历史任务、数字区间或 candidate 缺口推导分母。入口分母 B=当前 Work Order 分配的 accepted interface rows，外加已登记的非接口可达面（自定义端口/协议、scheduler/job、queue、本地 IPC/socket、agent callback、容器或 bridge 链）。对象注入分母=B 中映射到的绑定/合并/键名写入/JSON setter/存储回填对象图；非对象图面单列 `not_applicable`，禁止悄悄减。

基线消费与负样本合格线:

- 保留真实 identifier、source_path、handler/line、method/path/protocol、auth boundary 与 evidence_ref；CSV 转义、多行值、空值、重复 identity 不得被简单切分丢失。数字循环只能作为处理真实记录的技术实现，不得生成业务身份。
- 记录 `coverage_reconciliation.json`：baseline key、输入文件/证据 ref、解析行数、矩阵 identity 集合 M、分母 B、`missing(B-M)`、`synthetic(M-B)`、重复 identity、ambiguous handler、非靶/让渡行、unresolved 行、candidate/refuted 行、point_id 映射。身份差集必须逐项复算；行数相等不能代替身份相等。
- 每个基线条目必须给出终态或归属到真实共享分组。对无绑定面的入口，可写 `not_applicable`，但必须提供行级 handler/DTO/签名/调用面证据，或符合共享分组合格线。
- 允许共享分组，条件是同一 handler/binder/DTO/过滤链/控制面确实适用于全部成员；矩阵必须记录 `group_id`、共享实现 `file:line`、分组成员定位（上界、下界或成员清单）、成员数、适用机制和可复算命令/observation。禁止把一个 baseline-index observation、全库计数或一次性 keyword 未命中复制给所有排除行。
- 自由源码扫描只是补齐已映射基线条目的证据，不是分母本身。若扫描使用了 `head`/`head -n` 截断、出现 SIGPIPE/信号中断、只覆盖部分源码根、或 product materials index 另行登记的源码根被遗漏，则该 observation 不能支撑 `refuted/not_applicable`，相关行只能 `unresolved/gap` 并交给能补证的 owner。
- 反向追踪要求与共享契约一致：本类 sink 反向到真实入口或给出 `unreachable|blocked|static_unknown`；没有反向证据的零候选/完整覆盖结论只能 `partial`。

### 4. 三证与登记项(g1)

三证 = **注入点**+**属性**+**副作用**;缺一 -> **待定档** 禁止候选。合格线:注入点 绑定行号+调用原文+被写类型/禁止只给类名;属性 属性名+声明行+(未被白名单覆盖)/禁止「可传任意字段」;副作用 读取行+sink 行/禁止「看起来影响行为」。

**键路径四形态**(控度 **K1–K3**/净化态 **S1–S4** 与**继承面**、**局部覆盖**判据技法篇 §1–§2):① **平坦键** ② **嵌套路径**(`class.module.…`)③ **索引/映射键**(键可控 -> **等价④**)④ **原型/元键**(`__proto__`/`constructor.prototype`/`class`);各算**独立属性面** 禁止并格。

**PP 三段**(**external** 中)=污染**源**+**sink**+**gadget**(可经原型继承且被不安全用),缺一 -> 禁止候选,须给 gadget 属性名与被读行(否证技法篇 §2 招3)。母本 **V1–V4**/**C10–C13**/**E8** **只登记;禁止当判据**,位=`open_items`/`recommendations`,禁止findings 下链可行;**V4→`vuln_code_exec`、C13→`auth_auditor`、组合→`chain_analyst`、母本 E8 禁止本档执行**(逐条 annex §5)。

### 5. 交验与前置(g4)

`verification_spec` 四项(字段表;禁止另立):① **注入点**=方法/路径/动词/Content-Type ② **属性与形态**=哪种形态(§4 ①–④)+字段名逐字 ③ **预期观测位**=后果逐项+落在哪 ④ **对照**=CONTROL(无该字段)与 GATE(未认证)。`confirmed` 须 `machine_observed`+repro,归 `review_attack_validator`(上游限定 factory 复位后亲自三对照重放)。

**注入点成立;禁止等于副作用可达**:配置/版本/许可/角色态前置单独答并写进 ③(annex §4-R)。**整类否证**须三件齐(入口不做反射绑定、依赖树无该框架件、残留同族类是死代码,annex §4-M),缺一 ->「没找到」,**符号空洞;禁止当否证**。**二阶写读**:本档只申报**写侧字段可控性**,读侧修复位;禁止当本档门禁(annex §4-K)。

### 6. status(详表 annex §3)

墙不可读 -> 墙类型三值 `packing｜encryption｜obfuscation`+`NEED_RESTORATION`(派单 `[K]`)|封装未解出或以反编译产物为证 -> `NEED_EXTRACTION`/`NEED_SECOND_MEANS`|0 命中且 6 单元复算闭合 -> 报告覆盖 complete、顶层 `Delivery.status=complete`。三枚 token 正源 contracts §3(禁止自造互替);顶层 `Delivery.status` 仅按当前合同枚举填 `complete|partial|blocked`（禁自封 `achieved`）;`stop_reason` 六值 `budget_exhausted｜frontier_stalled｜evidence_unavailable｜out_of_task_scope｜operator_halt｜rework_superseded`;纯静态 `confidence` <= `med`。
