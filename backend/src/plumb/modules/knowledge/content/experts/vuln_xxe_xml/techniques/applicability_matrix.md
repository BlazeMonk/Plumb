---
title: "XML 解析面技法矩阵（配置面＋视图差分面）"
doc_class: "technique"
owner: "vuln_xxe_xml"
must_read: true
source: {kind: "external", ref: "OWASP XXE 防制页 · php.net · docs.python.org xml.html · lxml.de · portswigger xxe · pkg.go.dev（均检索 2026-10-17）· 母本 taxonomy:256-277、saml-advanced:130-450 · vault canto/smartbear/gfi/VCSA · 全 URL/置信度/行号 annex §0", at: "2026-10-17"}
annex: ["applicability_matrix__source_excerpts.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  prerequisites:
    - "规程篇 §3 四件已齐（调用点、栈族与版本、硬化证据、生效层）"
    - "差分招另需验签与消费两路径已定位到行号"
  falsify_by: "六族全 0 命中且附阳性对照 -> 整篇不适用，走「无发现＋覆盖缺口」；或栈族先天无该面且给库与版本行；或位置控制度＝③且无隐式取源面；或同一规范化对象贯穿两视图；或墙不可读 -> blocked＋NEED_RESTORATION"
  failure_modes:
    - "「没写开关」当未硬化：漏库默认、工厂/池级、进程级 monkeypatch、依赖外置"
    - "「写了开关」当已硬化：组合不完整、版本阈未达、只覆盖部分调用点、生效层错位"
    - "沉默两态误读：解析但不扩展、属性内实体抛错，都;禁止当可利用"
    - "跨栈套 gadget：把某库专属规范化/前缀行为当普适"
evidence_required:
  - "sink_row_ref（六族归属＋调用点 file:line＋位置控制度三值之一）"
  - "parser_config_evidence（§2 四问合格线）"
  - "two_view_refs＋parser_combination（差分招：两路径行号与两侧库版本）"
  - "verification_spec（§5 四必答＋差分增量）"
validity: {as_of: "2026-10-17", review_by: "2027-04-17", target_range: "含 XML 解析、XML 容器摄取或 XML 签名/双解析路径的目标；默认值与差分成立性绑定库版本"}
---

## 概述

适用:本档(`vuln_xxe_xml`,`ro` 沙箱)已取到调用点与硬化证据、要为某格**选招或证伪某招**(`S10`/`S11`)。两问一篇:解析器**让不让**实体/隐式取源/变换/容器过去(配置面四招),以及同一字节**两次解析是否同一视图**(差分面两招)。不适用:行为验证、重放、绕过裁决、链、脚本固化。

## 下一跳

- [调查规程](../methodology/investigation_protocol.md) —— 六族、位置控制度三值、生效层四值与 status 的正源;本篇前置。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 被指「库默认没查」「补丁作用域没穷举」「跨栈套 gadget」时;禁止越权清单活形式在其 §2。
- [书架地图](../overview.md) · [阅读协议](../common/discipline/reading_protocol.md) —— 已落地格子;annex 纪律(起草区 `link_pending_init` 豁免)。

## 正文

### 1. 轴与值域

- **A 六族**(规程篇 §2)|**B 位置控制度三值**(规程篇 §4:①文档级②节点级③位置不可控)|**C 解析环境**=栈族+生效层四值(规程篇 §2)。栈族(本档折算;annex §2):Java JAXP/StAX/XSLT(xalan-Saxon)/XML-DSig(Santuario)|.NET System.Xml|PHP libxml|Python stdlib(expat)/lxml|Go encoding/xml|native(libxml2-expat) 或自研。
- **硬化三轴**禁止以一轴证另一轴:外部实体解析/内联 DTD 处理/实体扩展与资源限额(`huge_tree`、扩展限额置 0、深度守卫、压缩流;annex §3)。
- **两视图**:验签视图(算摘要/校签名的字节)vs 消费视图(取身份/属性的字节);差分成立=语义不同且落在**被信任字段**,缺一侧行号 -> 待定档;禁止判否。**差分源五类**(本档折算;annex §7):①规范化②属性与命名空间③引用与覆盖范围④Transform 与执行时机⑤解析器组合与 round-trip(母本代号;禁止裸引,annex §8)。

### 2. 硬化取证四问(g1 投影;**external**;annex §2/§5)

缺一即记**部分硬化**+缺哪项:① **主防开关**在不在、取值对不对(Java `disallow-doctype-decl`、.NET `DtdProcessing`+`XmlResolver`;余库 annex §2);② **组合完不完整**:禁不掉 DTD 时三条实体开关**必须同时**禁,StAX/变换器/校验器另有属性,no-op `EntityResolver` 属等效硬化;禁止漏认;③ **版本阈达不达**:开关存在;禁止等于生效——JAXP 有失效更新号、.NET 取编译目标与 `httpRuntime targetFramework` 的**较小者**(annex §5),缺证据 ->「**待运行实例证据**」交 `dynamic_prober`;④ **生效层覆不覆盖该调用点**:不可独立硬化的 API 看它读的那棵树谁解析,绑定类只认安全工厂产的流读取器,自研解析器与 `XMLDecoder`/WDDX 归属规程篇 §2。

**容器与遗留协议面**(SVG/OOXML/XMP/WSDL/license/config、SOAP/XML-RPC):须**真被解析器读**(禁止仅 zip 取字节);证否=无解析点/调用链不消费攻击者字节/docroot 或 Alias 证明无消费路径/Content-Type 不容忍；需认证、同主机或未发布只登记触发/授权前置;「支持 SVG」;禁止当「解析其 XML 面」。

### 3. 判别表(`falsify_by`=证不适用)

每个点只绑定一个调用点与一个实体/取源变体。`request.burp` 给完整入口请求与完整 XML;上传点按 multipart 写边界,盲实体外部 DTD 指向 lab collector。节点级受控时不得输出文档级 DOCTYPE 请求,须改 XInclude/隐式取源变体或记不适用。
| 招 | 适用信号 | 前置 | `falsify_by` | `failure_modes` |
|---|---|---|---|---|
| 实体面(含参数实体与盲面) | A=解析器+实体族|B=①(无回显走盲面) | 规程篇 §3 四件齐;盲面需参数实体与外部 DTD 未禁 | 栈族先天无实体面(库版本行)|三轴硬化+版本达阈|B=③|本路径已禁两开关 | 只看一行不看全库调用点 |
| XInclude 与隐式取源 | B=②|或 schema/DTD 校验、属性默认值、WSDL 拉取 | XInclude 开(Java `SchemaFactory` 默认支持、`SAXParserFactory` 默认禁)或校验器取源属性未置空 | 显式关且无第二解析点|校验器属性置空且无自定义 resolver|栈族不支持 | 未禁就判可读文件;漏「校验器与解析器是两个取源点」 |
| XSLT 与 Transform | 样式表可控(入参/上传/远程 `systemId`)|或 Transform 集来自被签文档 | 处理器具扩展函数或 `doc()`/`result-document`;XML-DSig 库与 secure validation | 无参 `newTransformer()`(identity)|白名单不含 XSLT 或 secure validation **执行前**抛错|edition 禁 Java 扩展 | 缺 `FEATURE_SECURE_PROCESSING` 即判 RCE;编译期/运行期 resolver 混层;出站签名路径当入站 |
| 规范化与属性差分 | 验签走规范化、消费走文本读法且两侧不同函数;或定位与业务取法不同 | 两侧函数行号+各自库 | 该库按规范保留 PI、注释两视图同处理、消费取自已验证节点|或栈族对保留前缀严格、相对 URI 抛错 | 某库专属 gadget(PI flatten/注释截断/空规范化)套别栈 |
| 覆盖范围/消息面/组合与版本 | 只验断言不验外层、引用未强制单一、URI 不与父 ID 同源|或断言查询/登出/metadata 有**消费**入口|或验签库!=消费库、有 re-parse|或调用点加了开关而实际加载版本仍受影响 | 验签与校验器行号;各端点逐个定位;**组合清单**(库+版本+行为)+**实际加载**版本证据 | 校验器强制 URI=父 ID 同节点+单引用+禁包裹且两级都验|只消费一种入站消息|同一对象贯穿无二次解析且版本越过修复号,或开关足以独立阻断 | 结构弱点写成可利用(须 IdP 配合);可选配置项当必开;两次调用当「同库同视图」;硬化与版本单独当「已修」 |

### 4. 边界(越权清单踩坑篇 §2)

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

### 5. `verification_spec`(g4 → `dynamic_prober`)

=**请求规格**(cat§3.2:177);合格=让对方产出 contracts §4.1:80 的 `probe{request_ref,response_ref,observed_delta}`。四必答(本档折算):① 打哪=入口+前置(认证层/Content-Type/编码)+位置控制度;② 看什么=marker 与实体是否展开(禁止状态码),预分三形态(回吐/解析不扩展/抛错);③ 对照=同形基线+收端阳性对照(先自证存活)+硬化态对照(应抛错非静默),域名写 `<oob-host>`;④ 留给对方=lab/超时止损/复位。静态不可判一律「**待运行实例证据**」+移交档。**差分增量**:⑤ 两份文档各只改一侧视图并写预期;⑥ 模板来源;禁止伪造签名或自判认证绕过(-> `auth_auditor`/`review_attack_validator`)。
