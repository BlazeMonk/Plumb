---
title: "XML 解析面研判误判自查：六族信号与正反对照"
doc_class: "pitfall"
owner: "vuln_xxe_xml"
must_read: true
source: {kind: "external", ref: "docs.python.org xml.html、OWASP XXE 防制页、php.net（检索 2026-10-17，置信度 中高）· vault black 六册 VULN-001（smartbear/gfi/vimar/brekeke/joget/cornerstone）· docs/saml-advanced-differential-methodology.md:426-431 · taxonomy:256-277 · targets 三档（kerio/openvpn-as/poste-io）· 全行号 annex §0", at: "2026-10-17"}
annex: ["known_misjudgments__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  misjudge_signals:
    - "我方代码没写开关，或只看解析那一行，就判硬化状态"
    - "见某 CVE 已修或见一处开关，就判该类全面关闭"
    - "用声明默认值当运行时默认值；不查外置依赖"
    - "响应无变化当无面或当命中；判据用状态码而非 marker"
    - "带外收端未自证存活就下否证结论"
    - "解析器未硬化即报候选，未答位置控制度与是否解析攻击者字节"
    - "受限档/白名单收敛当「面已关闭」，默认关闭当永久不可达"
    - "文件名带 xml 就归本档；凭记忆写 CVE 号；母本签名表当穷尽"
    - "多个调用点、硬化层或实体/取源变体被合并成一点"
    - "文中出现 confirmed、绕过成立、实测请求或还原产物"
  contrast_ref:
    - "experts/vuln_xxe_xml/methodology/investigation_protocol"
    - "experts/vuln_xxe_xml/techniques/applicability_matrix"
    - "dynamic_prober"
    - "review_attack_validator"
    - "bypass_tester"
    - "intel_scout"
    - "vuln_deserialization"
    - "extractor"
---

## 概述

适用:本档(`vuln_xxe_xml`,`ro` 沙箱)在 `S10`/`S11` 报候选、填覆盖矩阵或判 status 前的自查负样本;被指「没查库默认」「补丁作用域没穷举」「沉默当否证」「跨栈套 gadget」时按对应族处置。不适用:他档误判、真发请求与重放的结论、绕过是否成立的裁决。

自查信号见 frontmatter `misjudge_signals` 九条(1–8 对应 §1 ①–⑥,第 9 条对应 §2);判例原文在 annex(默认不读)。

## 下一跳

- [调查规程](../methodology/investigation_protocol.md) —— ①②③⑤族判据正源(清点四件、矩阵、位置控制度、status)。
- [适用性矩阵](../techniques/applicability_matrix.md) —— ①②④族的硬化取证四问、逐招 `falsify_by`,以及跨栈套 gadget 的差分面判据。
- [书架地图](../overview.md) · [阅读协议](../common/discipline/reading_protocol.md) —— 已落地格子;annex 纪律(起草区 `link_pending_init` 豁免)。

## 正文

记号 A=annex 判例(§1 硬化与补丁作用域/§2 沉默与位置/§3 归属与编号/§4 面归属/§5 external),M=技法篇,P=规程篇。命中即回对应篇核,核不过即降级;引用走六类前缀 `ev:/dl:/wo:/ar:/env:/ctl:`(正源 contracts §1)。

### 1. 六族误判(禁止误判 → 合格)

| 族 | 对照与处置 |
|---|---|
| ① 硬化状态判错(含只看 sink 行) | 禁止「我方没写开关」就记未硬化;禁止只看 `Load(stream)`/`fromstring` 那一行而 resolver 置空写在同函数上方十几行(A§1);反例向:见一处开关就记全库已硬化。**逐解析器判**+查所用库**默认值**(上游解析池可自带禁 DOCTYPE 等四项硬化而第一方一行未写,A§1);回看**构造点到调用点**全段+同 API 其他调用,硬化证据给赋值行 `file:line`、每调用点一行 |
| ② 补丁作用域当全面硬化 | 禁止见「某 CVE 已修」就判本类关闭;禁止见一处未修调用点就判可利用。穷举同库该 API 全部调用点并与补丁作用域逐点比对(A§1:补丁只覆盖一个类的 5 处、另一类的另一 API 幸存);未修点仍须过 ⑤ 三问 |
| ③ 生效层错位 | 禁止只查自带代码:硬化可来自进程级补丁、全局配置标签、JVM 属性或**外置系统包**(A§3);禁止用**声明默认值**当**运行时默认值**、禁止用待装目录新件当实际加载版本(A§3)。四层各一行(调用点/工厂池/进程全局/运行时依赖);定不了 ->「**待运行实例证据**」+移交 `dynamic_prober`(部署态归 `deployment_engineer`) |
| ④ 沉默两态与状态码误读 | 禁止「响应没变」当无面或当命中;禁止用状态码判展开;禁止收端未自证存活就写否证(A§2:收端被自己的清理命令杀掉 -> 首轮否证无效)。预分三形态——展开回吐/声明被解析但不扩展/直接抛错(机制 A§2);判据=marker 与展开证据,对照三件齐(P§5) |
| ⑤ sink 存在当可利用 | 禁止见未硬化解析器就下候选。三问:① **位置控制度**(DOCTYPE 须在根元素前;受控字节被嵌进模板时经典实体面先天不适用、只剩隐式引入面,A§2);② 是否真读**攻击者字节**(自生成物/本地文件/出站签名路径不算);③ 入口可达性只登记 taint 链路可靠后的触发/授权前置。反向;禁止**白名单收敛**当「面已关闭」(A§3);禁止默认关闭当永久不可达(记作用域;禁止止损) |
| ⑥ 面归属与引用类误判 | 禁止文件名带 `xml` 就归本档:字符数据进 `eval`、属性驱动反射、报表模板表达式 -> `vuln_code_exec`;XML→对象线格式(`XMLDecoder`/WDDX)-> `vuln_deserialization`;断言属性映射进对象 -> `vuln_object_injection`(A§4)。禁止凭记忆写 CVE/公告号(A§3 两例:转引公告号复核不存在、别家 XXE 编号记到本产品)-> 核验与补丁 diff 交 `intel_scout`。禁止母本签名表当穷尽:母本 Python 行与官方文档冲突(A§5,**external**)-> 以官方为准、母本行标折算 |

### 2. 档边界与;禁止越权清单(单一活形式;M§4 指回此处)

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

`forbidden` kernel 代码级强制,命中即结论作废,禁止以「为了闭环」正当化。信号:

- **自己发请求/重放**:出现 HTTP 码/响应体/请求日志而 TaskPack 未给 lab -> 归 `dynamic_prober` 与 `review_attack_validator`(重放);本档证明只写进 `verification_spec`(M§5)。
- **自己下 `confirmed`**:出现「已确认/可利用」而无 `machine_observed`+复现引用 -> confidence 三值 `low｜med｜high`、纯静态封顶 `med`(contracts:56、catalog:65);裁决权优先级;禁止改(catalog §5.2)-> 禁止推翻 `machine_observed` 或与 `review_falsifier` 对判。
- **自己判绕过成立**:出现「绕过了黑名单/WAF/认证」-> 三态 `bypassed/not_bypassed/control_absent` 归 `bypass_tester`、其自证亦须重放(catalog §5.3);本档只登记控制位与残余控制。
- **自己跑还原工具或写脚本**:引用本档产出的解包物/反编译产物/利用脚本 -> 归 `extractor`/`code_restorer` 与 `poc_author`;本档只登记三枚 token(正源 contracts §3,禁止自造、禁止互替):`NEED_RESTORATION`(+墙类型 `packing｜encryption｜obfuscation`)、`NEED_EXTRACTION`、`NEED_SECOND_MEANS`;派单归 `[K]`。
- **按入口类型交档**(cat§3.2:172):实体出站走私 -> `vuln_ssrf`、读盘写落地 -> `vuln_file_access`、XPath/LDAP 构造 -> `vuln_server_injection`、实体展开内存后果 -> `vuln_mem_primitive`、认证流程绕过成立与否 -> `auth_auditor`、签名算法与信任配置 -> `vuln_crypto_misuse`、上游库 CVE 归属 -> `sca_analyst`、跨类组合 -> `chain_analyst`。双类同位各自申报、台账标冲突+`conductor` 仲裁,禁止自判归属。

### 3. 收束(gz 活形式)

未按调用点/生效层/变体拆点=g5 unmet。无发现是合法结论,但必须附**覆盖缺口**说明;本类形态=**本类 sink 覆盖矩阵**(分母与格子正源 P§2、0 命中两件套 P§5)。禁止把「已否证/待定档」当 `Delivery.status`:五值 `achieved｜partial｜blocked｜refuted｜skipped` 与 `stop_reason` 六值正源 contracts §3(详表 P§6,禁止母本状态词)。禁止用「邻档会兜」替代覆盖登记——`retro_adversary` 是「**T 类**判负 100% 复核、其余抽查」(catalog:148),本档判负不必然被全量复核。
