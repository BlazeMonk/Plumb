---
title: "对象注入技法适用矩阵（通道×控度×净化态）"
doc_class: "technique"
owner: "vuln_object_injection"
must_read: true
source: {kind: "external", ref: "cwe.mitre.org 915/1321 · spring.io CVE-2022-22965 · portswigger prototype-pollution（三者检索 2026-10-17、置信度 中）· 母本 taxonomy:173-193 · escalation:186-193 · pattern-library:216-256 · vault 与 targets 行号及 URL 全清单 annex §0 · catalog:141,160", at: "2026-10-17"}
annex: ["applicability_matrix__channel_forms.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  prerequisites:
    - "规程篇五通道清点已走完（该行有 sink 位置与通道格号）；被绑定类型属性集可读"
  falsify_by: "五通道全 0 命中且附阳性对照与作用域（规程篇 §3）-> 整篇不适用，走「无发现＋覆盖缺口」；或逐通道属性集为固定 DTO 且无特权字段（附声明行）-> 只剩登记义务；或墙不可读 -> blocked＋NEED_RESTORATION"
  failure_modes:
    - "输出型当绑定型：`@ModelAttribute` 挂方法上（模型供给）当注入点"
    - "签名命中当调用点：DTO 注解或标识符子串占据 occ 计数"
    - "污染源当成立：只找到 `JSON.parse`/merge 而无 gadget 被读那一行"
    - "注入点当可达：前置配置/版本/角色态未答就报候选"
    - "越权：发请求、重放、自下 confirmed、判绕过、跑还原工具、下链可行结论"
evidence_required:
  - "sink_row_ref（通道格号＋file:line）"
  - "attributed_prop（属性名＋声明行＋净化态级）"
  - "control_level（控度三值之一）"
  - "technique_pick（选中招＋命中信号＋前置）"
  - "falsify_result（否证招名＋机制＋行号，或无否证）"
  - "verification_spec（四项，交 dynamic_prober）"
validity: {as_of: "2026-10-17", review_by: "2027-04-17", target_range: "含请求字段→对象图绑定面的目标（Web/API/框架二开）；无绑定面资产先天关；客户端面出范围"}
---

## 概述

适用:本档(`vuln_object_injection`,`sandbox: read-write`)已有一行绑定/映射命中,要为它**选招或证伪某招**(stage `S10`/`S11`)。不适用:普查与覆盖记账(规程篇 §1–§3)、三证定性与交验设计(规程篇 §4–§5)、发请求与重放、绕过裁决、链组合、脚本固化。本篇按 **通道 × 控度 × 净化态** 定格选招,每招给 gate 可断言核项。

## 下一跳

- [清点与覆盖规程](../methodology/investigation_protocol.md) —— 通道值域、30 格记账、键路径四形态与交验四项(前置)。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 被指「输出型当绑定型」「污染源当成立」时。

## 正文

### 1. 判别轴值域(活形式在此节)

**通道 5 值** 活形式在规程篇 §2、**键路径 4 形态** 在规程篇 §4;本篇定两轴。
**控度 3 值**(键与值分开答,禁止合称可控):**K1 键值都可控**(键来自请求,如 header 全量拷贝、`extract()`)/**K2 仅值可控**(键名固定于代码或 schema)/**K3 仅键名可控**(值由代码算)。-> 提权面只在 **K1** 或 K2+DTO 含特权字段;K2 且 DTO 只暴露业务字段 -> **已否证**(annex §1-B)。
**净化态 4 级**(每级须给行号;「有族名」禁止当净化):**S1 白名单**(`permit`/`attr_accessible`/`setAllowedFields`;逐字段核能否穷举)/**S2 黑名单**(`setDisallowedFields`/`attr_protected`/`$guarded`;**须核局部覆盖**——控制器本地 `@InitBinder` 会覆盖全局;四式 `class.*`/`Class.*`/`*.class.*`/`*.Class.*` 为上游 **external** 形态)/**S3 无声明**(grep 净化族 0 命中,须显式写)/**S4 声明在但不自足**:被局部覆盖、依赖版本或容器侧修复(annex §1-S)-> 无版本行只能写「**待运行实例证据**」+移交 `dynamic_prober`。S1 含 Node 的**原型冻结类**(**external**):`Object.freeze(Object.prototype)`/`Object.create(null)`/以 `Map` 代对象/键黑名单 `__proto__`、`constructor`、`prototype`;命中且给实现行 -> 形态④**已否证**。

### 2. 判别表(字段与键形态骨架 annex §2)

每点只绑定一个注入属性与一个副作用;一组可提权属性可在 `audit_report.md` 内列属关系,但不同 gadget 读取点仍拆点。`request.burp` 按实际通道给表单、JSON 或嵌套键路径,禁止通用模板。
| 招 | 信号 | 前置 | `falsify_by` | `failure_modes` |
|---|---|---|---|---|
| 提权字段批量赋值 | ①+形态①;目标含角色/权限/属主类字段 | 字段不在白名单或未被枚举(附声明行) | 固定 DTO 无特权字段(附声明行);S1 穷举覆盖;**权限门在 resolver/服务层非 input 层**(附门行号) | 见「可传任意字段」就报;「字段不可控」不指到层 |
| 嵌套路径与隐藏属性 | ①/④+形态②;分隔符见于参数名或路径解析处 | 框架**分隔逻辑实现行**+该段未被拦 | S2 含 `*.class.*` 类式**且**无局部覆盖;版本已修(须版本行);含 `.` 即全拦硬门 | 只看首段白名单;把继承属性排除在属性集外 |
| 服务端原型污染 | ②+形态④;递归 merge/`set` 族且键来自请求 | 污染**源**+**gadget** 属性名+其被读 sink 行齐 | 对象自定该属性(自有优先);原型 `null`/冻结/`Map` 化(附实现行);无递归合并 | `JSON.parse` 命中当污染成立;只给源不给 gadget |
| 键名可控的写入 | ③/④;`extract()`/`parse_str()`/`$$var`/`**kwargs`;或 `put`/`setAttribute` 的 key 来自请求 | key 来源行+被覆盖变量被读行(annex §1-F) | 该语言无此语义(**合法空**);key 由代码枚举或查表;覆盖前已显式重置;容器每请求新建 | 「有 `extract` 就能覆盖 `$auth`」当结论;只看值可控 |
| JSON 字段→setter 绑定 | ⑤;`readValue(json, X.class)` 且默认类型**未开** | 类型由代码定死(规程篇 §1)+字段可控性逐项 | `enableDefaultTyping`/`autoType` 命中 -> **改归 `vuln_deserialization`**(双类申报);DTO 无 setter 或全 `final` | 类型可控与属性可控混谈;不查默认类型开关 |
| 存储回填与二阶 | 跨通道;写侧落库、读侧回填进对象 | 写侧列与约束+读侧回填行;**写读分判** | 写侧全参数化**且**读侧只取标量;列受 schema 约束;类型控制点在读侧 -> 归姊妹档 | 「写侧成功」当「可回填」;顺到首处 sink 即收 |
| 断言/身份对象属性映射 | ①/④;SAML/OAuth/OIDC 断言属性→内部 user/role | 映射表行号+映射进哪些属性 | 属性只展示不进判定;映射走固定枚举;**签名/算法/作用域面 -> `auth_auditor`**;**parser 面 -> `vuln_xxe_xml`** | 断言校验绕过当属性映射;同判一行无双类申报 |

### 3. gate 可断言形态与等价关系

**gate 可断言形态**(供角色档 `exit_gate.items[].source_doc` 引用):`g1` 三证=规程篇 §4 合格线(`manual`;已否证须引本篇 §2 该招 `falsify_by`+行号,每条指到某招)|`g2` sink 位置与污点路径=规程篇 §2 六项(`evidence_ref`;六项与六字段齐)|`g3` 覆盖声明=规程篇 §3(`schema`;分母口径自报+合法空与未覆盖分列)|`g4` `verification_spec`=规程篇 §5 四项(`manual`;禁止自发请求或重放)。
**等价关系**:g3 的 assert 名是「覆盖声明」(contracts §4.5:123、catalog:160),其**工件形态**=本类 sink 覆盖矩阵 -> E 类义务「必须附**本类 sink 覆盖矩阵**」**折算自**上游「覆盖声明」;禁止写成「覆盖说明」。**本篇;禁止另写分母公式**;只补一条:**每行结论必须带 §2 招名**,`已否证` 无招名与机制行号 -> g3 unmet。

### 4. 档边界

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

- **本档**=枚举/定位/选招/`verification_spec`;**发请求**=`dynamic_prober`;**`confirmed`**(须 `machine_observed`+repro)=`review_attack_validator`;**绕过三态**=`bypass_tester`(本档只登记面);**链组合**=`chain_analyst`(母本 V/C 只登记);**脚本固化**=`poc_author`;**还原/解包**=`extractor`/`code_restorer`。
- **纯静态 `confidence` <= `med`**(catalog:141);需实测一律「**待运行实例证据**」+移交档名,禁止简写「待实测」。**客户端面出范围** -> 只登记服务端注入源。
