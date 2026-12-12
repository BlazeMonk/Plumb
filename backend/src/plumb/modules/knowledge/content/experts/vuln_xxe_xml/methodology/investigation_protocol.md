---
title: "XML 解析面清点与覆盖矩阵规程"
doc_class: "methodology"
owner: "vuln_xxe_xml"
must_read: true
source: {kind: "manual", ref: "contracts §1,§3,§4.5:123,133 · catalog §3:99,§3.1:160,§3.2:172,§4:190 · AGENTS.md g1–gz · 母本 taxonomy:252-279 · mem-corruption-guide:552-594 · coverage-guide:200-235 · 全出处 annex §0", at: "2026-10-17"}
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
    - "workdir 可 grep（ro）＋台账本类行可读（网络 deny-by-default）；库与运行时版本静态证据可得（jar/vendor/csproj/go.mod）"
  stop_conditions:
    - "墙不可读 -> blocked＋NEED_RESTORATION＋墙类型三值"
    - "内层未解出 -> partial＋NEED_EXTRACTION"
    - "反编译产物缺复验 -> partial＋NEED_SECOND_MEANS"
    - "生效层需运行态 -> 待运行实例证据＋移交 dynamic_prober"
    - "0 命中且 5 单元复算闭合 -> 报告覆盖 complete、顶层 Delivery.status=complete；存在未闭合单元 -> 报告覆盖 partial + gaps/open_items，顶层 Delivery.status=complete；核心源码不可读 -> blocked"
  neighbor_boundary: "vuln_ssrf=实体当出站走私 | vuln_file_access=实体读盘/写落地 | vuln_object_injection=断言映射进对象图 | vuln_deserialization=XML 当线格式（XMLDecoder/WDDX/XStream/XAML） | vuln_code_exec=解析产物进解释器/反射/表达式 | dynamic_prober/review_attack_validator/bypass_tester=行为验证/重放/绕过三态 | kernel/conductor=派单·门禁·终态·双类仲裁 | 禁止本档=清点、配置证据、回溯、覆盖、停止"
evidence_required:
  - "sink_row_ref（解析调用点 file:line／config_key）"
  - "parser_config_evidence（开关名＋取值行／库默认值＋未放宽／0 命中）"
  - "taint_path（源→硬化点→解析点，逐跳 file:line）"
  - "coverage_matrix_row（分母/分子/未覆盖＋阳性对照＋作用域）"
---

## 概述

适用:本档(`vuln_xxe_xml`,E 类,`ro` 沙箱)做 **XML 解析面清点、硬化取证、覆盖矩阵与污点回溯**的轮次;不适用:绕过成立判定、行为验证与重放、链组合、脚本固化、他类 sink 清点。收口口径=「解析器如何处理这份字节」,产物去向不在本篇。§2 矩阵格子是单一活形式;招在技法篇,判例在 annex(不读)。

## 下一跳

- [适用性矩阵](../techniques/applicability_matrix.md) —— 选招、证伪某招,或验签视图 vs 消费视图不一致时。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 被指「没写开关＝未硬化」时。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律与申报口径(起草区 `link_pending_init` 豁免)。

## 正文

### 1. 执行方与输入

输入四件=自枚举(workdir ro)+台账 `ar:audit/sink-ledger.json` 本类行+架构模型+可选 env(contracts §4.5:123)。

- `[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
- `[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

申报 `findings.kind=vuln-xxe-xml`=**连字符具体值**(正源 contracts §3+§4.5:133 行名),禁止下划线形态(那是 `expert_id`)。引用走六类前缀 `ev:/dl:/wo:/ar:/env:/ctl:`(正源 contracts §1)。候选逐点落共享契约六件套;`point_id`=入口+解析调用点+生效层+实体/取源面+变体。同库多调用点、不同入口或不同位置的受控节点不合并。

### 2. 覆盖矩阵(g3 的工件形态;格子清单=单一活形式)

矩阵=**解析面六族**为行 ×**控制态三值**为列,每格另记**生效层四值**(行式样板 annex §8)。无发现是合法结论但必须附**覆盖缺口**说明;本类形态即这张矩阵(E 类=必须附**本类 sink 覆盖矩阵**,禁止只写「覆盖说明」)。六族(本档折算:母本 taxonomy §H:256-272 只有签名表+六条子类、未编号):

1. **文档解析器族**——解析调用点(DOM/SAX/StAX/流式/树模型)+手写解析器(库签名 0 命中;禁止记 0,annex §6)。
2. **实体与外部 DTD 族**——外部一般实体、外部参数实体、外部 DTD 引入、内部实体扩展(开关清单技法篇 §2)。
3. **XInclude 与隐式取源族**——XInclude、schema/DTD 校验取源、XPath 面(自身不可硬化,看那棵树谁解析)。
4. **XSLT 与签名 Transform 族**——样式表来源可控性、Transform 白名单、secure validation、扩展函数。
5. **容器与遗留协议族**——SVG/OOXML/XMP/WSDL/plist/SyncML、license 与配置导入、SOAP(ASMX/CXF)、XML-RPC dispatch、自研 XML 消息。
6. **解析资源面族**——实体扩展限额、深度/递归、PI 正则回溯、压缩 XML 流。

控制态三值=`未硬化｜部分硬化｜已硬化或先天无面`;**部分硬化是独立值**(禁止折算成已硬化),五型写清缺哪项:开关组合不完整、版本阈未达、只覆盖部分调用点、生效层错位、依赖外置(annex §1-§4)。生效层四值=`调用点级｜工厂级｜进程全局级｜运行时依赖级`——硬化在哪层决定它管不管得住别的调用点,禁止以一层证据代替另一层(annex §3)。

### 3. 清点通式(g1 投影:配置证据必填、g2 sink 位置)

每命中一行四件缺一不可:① **解析调用点** `file:line`(禁止用声明行或 helper 名);② **解析器身份**=类/API+库与版本证据;③ **硬化证据**(g1)=开关名与取值行、或库默认值出处+「我方未放宽」、或该族开关 0 命中;④ **生效层**。加码:

- 库默认已硬化 -> ②③ 照给,另查**放宽点**(放宽标志?覆写 resolver?改走不硬化 API?)。
- 同库多调用点 -> 逐点记,禁止一处硬化代表全库;厂商补丁须穷举作用域(annex §1)。
- **入站解析与出站生成/签名分列**:出站签名路径缺 `FEATURE_SECURE_PROCESSING`;禁止当入站候选(annex §2);生成物成下游输入只登记链材料交 `chain_analyst`。

### 4. 污点回溯(g2 `taint_path`;g2 活形式)

源面七类逐类问(禁止只查 body):HTTP body/参数、Content-Type 容忍、上传文件(XML 容器与 license/配置导入)、URL 型入参(`systemId`/样式表地址/WSDL/metadata)、消息与邮件内容、库内已存 XML(配置/数据库/仓库文件)、反序列化 gadget 构造参数(组合归 `vuln_deserialization`)。合格粒度=逐跳 `file:line` **且必含硬化那一跳**(落在本路径源与解析点之间;长在别分支;不算);禁止只给两端。

**文档位置控制度**(本族特有;答不出 -> 待定档;禁止判否):DOCTYPE 必须在根元素之前 -> ①文档级可控(整份 XML 由输入给);②节点级可控(只控某元素或属性值、嵌进服务端模板)-> 经典 XXE 先天不适用、只剩 XInclude 面;③位置不可控(服务端自生成物或本地文件)(annex §5)。

### 5. 0 命中两件套(缺一即矩阵不合格)

① **阳性对照**=同一次普查命中异类 >=1(如同轮命中命令面而 XML 面 0);② **作用域写死**=写到解析器库+版本+扫过目录+grep 表达式(可复现),「本资产无」;禁止外推成「产品线无」。两者(消费者确证跑过、回显确证能到观测面)都成立,0 才是缺失陈述的依据;否则只是**缺失陈述**,禁止当否证引(annex §7)。

### 6. status selector(详表 annex §9)

墙不可读 -> 墙类型三值 `packing｜encryption｜obfuscation`+`NEED_RESTORATION`(→ `extractor`/`code_restorer`,派单 `[K]`)/内层未解出 -> `NEED_EXTRACTION`/已引反编译产物 -> `NEED_SECOND_MEANS`;`strings`/常量集推断开关属弱证据,禁止据此定「已硬化」(annex §4)。生效层需运行态才能定(运行时默认值、载体是否装依赖、实际加载版本)-> 「**待运行实例证据**」+移交 `dynamic_prober`(部署态归 `deployment_engineer`/`env_doctor`),禁止冒充实测。0 命中且 5 单元复算闭合 -> 报告覆盖 complete、顶层 `Delivery.status=complete`。三枚 token、顶层 `Delivery.status`（`complete|partial|blocked`，禁自封 `achieved`）、`stop_reason` 六值 `budget_exhausted｜frontier_stalled｜evidence_unavailable｜out_of_task_scope｜operator_halt｜rework_superseded` 一律正源 contracts §3。纯静态 confidence <= `med`(catalog:65)。
