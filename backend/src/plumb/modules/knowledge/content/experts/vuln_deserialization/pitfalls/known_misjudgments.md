---
title: "反序列化静态研判误判自查：九族信号与正反对照"
doc_class: "pitfall"
owner: "vuln_deserialization"
must_read: true
source: {kind: "external", ref: "公网 external（检索 2026-10-17、置信度 中）：rapid7.com Tomcat CVE-2025-24813 ETR（annex §3-X）· 内部：母本 taxonomy:93-113,547 · pattern-library:92-101,405-415 · stoploss:12,28 · reverse-guide:252-262 · vault 02-Java 本类 9 篇 · black 3 判例 · targets 4 档 · contracts §3 · catalog:141,160,165,172（行号全在 annex）", at: "2026-10-17"}
annex: ["known_misjudgments__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  misjudge_signals:
    - "以序列化侧多引擎推断反序列化侧可切引擎"
    - "见 type 写死即判入口关闭，不进一层查 Object/Map 槽"
    - "凭配置声明的引擎或开关判实际路径，无调用栈行"
    - "帧长判断不满足即判不可达，未核分帧器是否累积扩充"
    - "把复现环境自加的 gadget 库算目标依赖树命中"
    - "依赖树只扫应用 lib，或扫到库即报有链（无版本行与死档盘点）"
    - "凭 API 或框架名判已限制；名义校验当类型闸门；默认态凭记忆"
    - "只看 filter 表或方法名 Login/Authorize 即判 sink 在认证后"
    - "覆盖只有分子或只写「无反序列化」；0 命中无阳性对照与作用域写死"
    - "以「默认关闭」否证一格而无部署配置或版本行"
    - "多个入口、触发面、闸门态或 gadget 链被合并成一点"
    - "文中出现 confirmed、绕过成立、实测请求、解包或反编译产物"
  contrast_ref:
    - "experts/vuln_deserialization/methodology/investigation_protocol"
    - "experts/vuln_deserialization/techniques/applicability_matrix"
    - "dynamic_prober"
    - "review_attack_validator"
    - "bypass_tester"
    - "extractor"
    - "code_restorer"
---

## 概述

适用:本档(`vuln_deserialization`,`sandbox: read-write`)在 stage `S10`/`S11` 报候选、填覆盖矩阵或判 status 前的自查负样本;被指「gadget 命中即 RCE」「配置声明当实际路径」「类型钉死即无洞」时按对应族处置。不适用:他档误判、真发请求与重放的结论、绕过是否成立的裁决。

九族信号=`misjudge_signals` 前 10 条(①–⑨),第 11 条=§2 越权。判例在 annex(不读);活形式判据在规程篇与技法篇。

## 下一跳

- [三层清点规程](../methodology/investigation_protocol.md) —— ④⑤⑦⑧族通式与覆盖义务活形式。
- [适用性矩阵](../techniques/applicability_matrix.md) —— ①②③⑥⑨族值域与逐招 `falsify_by`。
- [书架地图](../overview.md) —— 看格子。
- [阅读协议](../common/discipline/reading_protocol.md) —— 读法与口径。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。
**本档加严**:禁止解包或反编译(只登记三枚 token)、禁止自下 `confirmed`、禁止判绕过成立。
记号 A=annex 判例(A§1-*=vault Java 九篇、A§1-Dep=复现环境自加依赖、A§2-*=black 三判例 Maps/Cinegy/Kayako、A§3-*=targets 与母本 Jfrog/Visus/IbmMQ/Kaazing、A§4=external),P=规程篇,T=技法篇。命中即回 P/T 核,核不过即降级;引用走六类前缀 `ev:/dl:/wo:/ar:/env:/ctl:`(contracts §1)。

### 1. 九族误判(禁止误判 → 合格 → 处置;gz 活形式)

| 族 | 对照与处置 |
|---|---|
| ① 引擎能力面(两向) | 禁止报「客户端可切引擎」而证据只有**序列化侧**多引擎(假阳,A§1-Spark:该栈反序列化侧只允许一个引擎,故不能借换引擎绕过已修库版本);反例向:见 `type`/目标类写死即判关闭(假阴,A§1-Kryo:钉死类型内 `Map<String,Object>` 二次引入即达任意 `hashCode`)。找**反序列化侧实际调用点那一行**(判 `B1`/`B2`);钉死类型进一层查 `Object`/`Any`/`Map<*,Object>` 槽(`B3`,判例 A§1-Flink) |
| ② 配置声明当路径 | 禁止grep 到配置声明「用安全引擎」「关闭 java 序列化」即判该格闭合。以**容器层入口调用栈原文行**为准:上游判例为配置生效前容器已先用 JDK 序列化器处理字节流(A§1-Akka)。配置行只作 `gate_ref`;禁止当路径证据 |
| ③ 分帧与长度门 | 禁止帧长或可读字节判断不满足即判「不可达」。核分帧器是否**累积或自动扩充**(A§1-HSF:首次可读不足 return null、扩到两倍后第二次进 sink);核长度字段语义(是否含头长、可否写超实际,A§1-Seata) |
| ④ 复现环境自加依赖 | 禁止把上游判例或自跑复现里**加进去**的 gadget 库算依赖树命中(母本三判例复现前都加库:A§1-Dep)。只看**出厂**树(P§4 三源+版本行+路径),自加库记 `open_items`;禁止记命中 |
| ⑤ gadget 池边界 | 禁止只扫应用 lib 就报「无链」(漏 BCL/GAC/安装目录程序集与 vendor autoload,A§2-Cinegy/A§2-Kayako);反例向:扫到库即报有链(无版本行、无前置类核、无死档盘点)。池边界由**加载面**定(P§4 纪律③);前置类逐类核 magic 方法与三项前置;死档逐条给死因 |
| ⑥ 闸门默认态与名义校验 | 禁止凭 API 或框架名判「已限制」;禁止名义格式校验当类型闸门(放行对象 token 的 `is_serialized` 型;底层调用无 `allowed_classes`,A§2-Kayako);禁止默认态凭记忆(异向判例:老运行时默认全功能、新运行时默认禁用,A§2-Cinegy)。闸门给**配置行或版本行**;判不出记 `C4`+「**待运行实例证据**」+移交 `dynamic_prober`;重激活条件(注册制开关被改等)登记进矩阵(stoploss:28) |
| ⑦ 认证前后位置 | 禁止只看 HTTP filter 表;禁止方法名叫 `Login`/`Authorize` 即判已认证。三类顺序都给行号:filter 链、消息 pipeline 注册顺序(decoder 在 auth handler 之前,A§2-Cinegy)、**同一 handler 内 sink 行与认证行的相对位置**(真登录校验在反序列化之后 -> 认证永远到不了,A§2-Maps)。母本模式 6:认证前 sink -> 未授权;认证后 -> 认证后(目标 B)(pattern-library:92-101) |
| ⑧ 覆盖率当命中率与 0 命中记法 | 禁止未覆盖格静默跳过、「看过」充数、清单条数当有效面、0 命中只写「无反序列化」;禁止「gadget 在容器内」当「有洞」(A§3-Jfrog:WAR 内有 gadget 但全量接口 401、无未授权入口)。401/无未授权入口只能登记为 `auth_precondition`/`trigger_preconditions`/`blocking_controls`;存在已证明的写读链时保持 candidate 并交后续绕过/动态验证;没有具体反序列化消费链时写 unresolved+搜证缺口,禁止把认证或可达性写成否证依据。。24 格逐格有值、三段齐(P§3 义务 ①–⑤)、0 命中带**阳性对照**(探针计数+异类命中 >=1,A§3-Visus)+**作用域写死**「在手这份资产内无」;禁止外推产品线;有效 0=消费者确证跑过+异常文本能到观测面(A§3-IbmMQ) |
| ⑨ 默认关闭即判不可达(**external**) | 禁止以「默认关闭/默认不用」否证一格而无部署配置或版本行。逐条件给配置或版本证据;上游同型判例把可利用性拆成**多条件合取**(清单 A§4)并明示评估须覆盖**实际部署配置**非只默认配置(rapid7 Tomcat CVE-2025-24813,检索 2026-10-17,置信度 中;**external** 禁止当 primary fact)。缺项 -> `C4` 或**未覆盖** 禁止「已否证」 |

### 2. 档边界类误判(越权 = 交付无效)

`forbidden` 为 kernel 代码级强制,命中即结论作废、禁止以「为了闭环」正当化;活形式在技法篇 §4,本节只给**自查信号**:出现 HTTP 码/响应体/请求日志而 TaskPack 未给 lab -> 自作验证(`network_request`/`execute_in_target`/`self_replay_request`);用「已确认/可利用」而证据无 `machine_observed`+repro -> 自下 `confirmed`(纯静态封顶 `med`,catalog:141 本档折算);出现「绕过成立」-> 越过 `bypass_tester` 三态;引用本档产出的解包物或反编译产物 -> 越过 `extractor`/`code_restorer`。处置一律:改 `verification_spec`/`ctl:` 登记+三枚 token(值域 P§5),派单归 `[K]`。
未按 gadget/闸门/写读路径拆点=g5 unmet。无发现是合法结论,但必须附**覆盖缺口**说明(⑧族),E 类必须附**本类 sink 覆盖矩阵**。「候选／已否证／待定档」=矩阵结论三值;禁止当 `Delivery.status`(五值正源 contracts §3);`stop_reason` 六值;禁止用旧四值(P§5)。
