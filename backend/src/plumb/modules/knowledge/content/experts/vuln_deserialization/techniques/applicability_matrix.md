---
title: "反序列化技法适用矩阵（触发面 × 闸门态）"
doc_class: "technique"
owner: "vuln_deserialization"
must_read: true
source: {kind: "external", ref: "公网 external（检索 2026-10-17、置信度 中）：rapid7.com Tomcat CVE-2025-24813 ETR 页 · devco.re The Art of PHP（镜像路径与行号 annex §3）· 内部：母本 taxonomy:93-113,185,547 · pattern-library:92-101,415 · escalation:111 · stoploss:28 · vault 02-Java 9 篇 · black 3 判例 · targets 3 档 · contracts §3,§4.1:81,§4.5 · catalog:95,141,160,172（行号全在 annex）", at: "2026-10-17"}
annex: ["applicability_matrix__gates_and_chains.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  prerequisites:
    - "规程篇 §2 三层清点已走过；闸门与链取证需可读框架版本行与容器内清单"
  falsify_by: "24 格全 0 命中＋阳性对照与作用域写死 -> 整篇不适用，走「无发现＋覆盖缺口」；或每格入口都由强类型 DTO 或固定文本解析承接（逐格给行号）-> 只剩规程篇 §3 登记义务"
  failure_modes:
    - "闸门态未判就选招：「没看到限制」当无闸门，或名义校验当类型闸门"
    - "序列化侧能力面冒充反序列化侧：以为可任选引擎，或以为类型钉死即无洞"
    - "依赖树只扫应用 lib 或把复现环境自加库算命中；越权发请求/重放/自封 confirmed/判绕过成立/跑解包还原工具"
evidence_required:
  - "sink_row_ref（file:line＋格号＋触发面值）"
  - "gate_ref（闸门名＋配置行或版本行，或显式 C4＋移交档名）"
  - "gadget_dep_ref（三原件名＋版本＋路径，或 0 命中＋阳性对照）"
  - "auth_position_ref（filter 链或 pipeline 顺序行号）"
  - "technique_pick／verification_spec（选中招＋证伪反例；载荷形态占位交 dynamic_prober）"
validity: {as_of: "2026-10-17", review_by: "2027-04-17", target_range: "任意含线格式入口的目标：HTTP 字节形参、自研 RPC 与 MQ 端口、持久化面（ViewState/session/cache/DB 列/驱动回读）；跨 6 运行时不预设具体链"}
---

## 概述

适用:本档(`vuln_deserialization`,`sandbox: read-write`)已按规程篇 §2 走完三层清点、要为某格**选招或证伪某招**(stage `S10`/`S11`)。不适用:清点与取证通式(规程篇)、行为验证、`confirmed` 与重放、绕过三态、链组合、脚本固化(§4)。按**触发面 4 值 × 闸门态 4 级**定招;24 格格线在规程篇 §3(活形式;禁止重列)。

## 下一跳

- [三层清点规程](../methodology/investigation_protocol.md) —— 清点与取证前置。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 报候选前自查九族。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律与口径。

## 正文

### 1. 两轴值域(活形式;闸门族与链 annex §1/§2)

**B 触发面 4 值**:`B1 协议头选引擎`=帧头有客户端可写的选择字段(Dubbo `header[2]&0x1f`/Seata `codecType`);`B2 引擎写死`=引擎由栈或配置固定、输入只填内容(Netty `ObjectDecoder`/Spark 反序列化侧);`B3 类型槽注入`=外层类型钉死但信封或钉死类型内有 `Object`/`Any`/`Map<*,Object>` 槽(Flink `Identify.messageId`/kryo `MessageHeaders.headers`);`B4 持久化与异步`=写入与求值分离(会话/ViewState、MQ、缓存、DB 列、驱动回读)。判例 annex §2。
**C 闸门态 4 级**:`C1 无闸门`(逐族 grep 0 命中并留痕);`C2 闸门在且输入侧不可关`(配置行或代码常量);`C3 闸门在但输入侧可切或可降`(选择/分支字段、按类型分支的门控);`C4 判不出`(默认态依运行时版本或部署配置)->「**待运行实例证据**」+移交 `dynamic_prober`,禁止默认填 C1 或 C2。

### 2. 判别表(8 招,逐招可断言)

每点只绑定一个 gadget 链和一个闸门态。`request.burp` 与 `chain.md` 的对象图必须一致;正文用实际 Content-Type 与可复现编码,二进制体给完整 hex/base64 规则。入口、触发面或闸门态变化即拆新点。
| 招 | 适用信号 | 前置 | `falsify_by` | `failure_modes` |
|---|---|---|---|---|
| T1 入口族清点 | 任一格未定(有监听点或字节形参) | 注册处可读 | 三层逐个 grep 0 命中+阳性对照+异类命中 >=1 | 只 grep `readObject`,漏解码器族与 `Framer`;logger 或审计写入当 sink |
| T2 协议头选择器 | B1;帧头含类型/协议/编码/压缩字段 | 头解析与分支表可读(偏移、掩码、值域) | 头字段只作路由或长度、**不选引擎**(逐分支给行号);或反序列化侧引擎写死 | 以序列化侧多引擎推反序列化侧可切;「支持 N 种」当「都无限制」 |
| T3 类型槽注入 | B3;信封或钉死类型含 `Object`/`Any`/`Map` | 属性表可读 | 信封与该类型属性全为强类型标量、无 Object/Map 槽(逐属性给行) | 见 `type` 写死即判关闭;只查一层属性、不进嵌套 value |
| T4 闸门与默认态 | C 轴未定 | 可读运行时/框架版本与配置行 | 闸门存在且输入侧不可关(配置行+代码常量双证);或该格载体族本无多态语义 | 凭 API 或框架名判「已限制」;名义校验当类型闸门;默认态凭记忆(应判 C4) |
| T5 依赖树取证 | 有候选 sink(g1 必答) | 容器清单或 ar:/sca 交付可读 | 三源逐个扫、链前置类 0 命中+阳性对照+死档盘点 | 只扫应用 lib;复现环境自加库当命中;CVE 号当命中;压缩容器字面 grep 得假 0 |
| T6 认证前后定位 | sink 在处理链内 | filter/pipeline 顺序行号可读 | 入口参数确不进入本类 sink;认证、绑定、网关、同主机或未发布状态只登记为授权/触发前置，不作证伪 | 只看 filter 表、漏 pipeline 型;方法名 `Login` 即判已认证;漏「认证行在 sink 之后」 |
| T7 持久化与异步面 | B4;写侧可控且读侧另有求值路径 | 写读两路径已定位 | 读侧不经本类 sink(文本透传或强类型 DTO);或写侧封套由服务端生成 -> **结构性不可控** | 写侧有校验即判安全(门在读侧);「写入成功」当「可求值态」;漏组件回读二阶路 |
| T8 载荷形态登记 | 候选已定,交 `verification_spec` | magic bytes、头偏移长度、压缩编码层可核 | 该格无候选 | 自行构造发送载荷;上游链名当本目标已核;写成可运行脚本(归 `poc_author`) |

### 3. gate 可断言形态(供 `exit_gate` cite)

`check_kind: evidence_ref`:`sink_row_ref`=`file:line`+24 格之一;`gate_ref`=闸门名+配置或版本行、或显式 `C4`+移交档名;`gadget_dep_ref`=**件名+版本+路径**且标出厂树;`auth_position_ref`=顺序行号;`technique_pick`=该招 `falsify_by` 的反向证据。
`check_kind: manual`:核查依赖树/classpath 真实命中（严禁编造不存在的 gadget），7 单元均已落盘且缺口写入 reconciliation/open_items 即报 `met`，顶层 `Delivery.status="complete"`，禁止自封 `achieved`。
**C4 与「默认关闭」的裁定(两条判据 **external**、禁止当 primary fact)**:① 判默认态须给运行时/框架版本行;上游同型判例把可利用性拆成**多条件合取**(清单 annex §3-X),并明示须覆盖**实际部署配置**非只默认配置(rapid7 Tomcat CVE-2025-24813,检索 2026-10-17,置信度 中)。② POP 链可用性取决于**环境中有哪些类**(devco.re The Art of PHP,检索 2026-10-17,置信度 中;只作印证,池边界仍以规程篇 §4 加载面证据为准)。

### 4. 覆盖与档边界（g4 活形式）

**等价关系**:g3「覆盖声明」的工件形态=本类 sink 覆盖矩阵 -> E 类义务「必须附**本类 sink 覆盖矩阵**」**折算自**上游(正源 contracts §4.5、catalog:160);义务 ①–⑤ 与格线活形式在规程篇 §3,本篇;禁止另写或重列(行式=规程篇 annex §4/§5)。
`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。
T1–T8 属 `[本]`;发请求验证=`dynamic_prober`;`confirmed`(须 `machine_observed`+repro)=`review_attack_validator`;绕过裁决=`bypass_tester` 三态 `bypassed/not_bypassed/control_absent`(contracts §4.1:81),本档只登记控制位(走 `ctl:`);解包与还原=`extractor`/`code_restorer`,只登记三枚 token(规程篇 §5),派单归 `[K]`。纯静态 `confidence` 封顶 `med`(catalog:141,本档折算)。
