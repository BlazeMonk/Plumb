---
title: "服务端其他注入误判自查：九族信号与正反对照"
doc_class: "pitfall"
owner: "vuln_server_injection"
must_read: true
source: {kind: "external", ref: "targets 判例(全 file:line 见规程篇 annex §5)：nagios-fusion·ad360·dpa·softaculous·cfengine·unifi·lightstreamer·bb-advantech·axxon · 母本 taxonomy:38,205,207,212,316-321 · external 2026-10-18 置信度中：PortSwigger SSTI·OWASP LDAP(URL 见技法篇 annex §0) · 规程篇/技法篇正文", at: "2026-10-18"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  misjudge_signals:
    - "报候选而污点源是 uniqid()/int/config/硬编码(非攻击者可控)"
    - "「已过滤」只给净化函数名、无覆盖该族 charset 的定义行"
    - "净化只在单一 charset 或 V1–V10 子集验证(LDAP 只 filter 漏 DN、CRLF 只滤 \\n)"
    - "报 CRLF/头注入候选但无 PHP header()/容器 setHeader 版本证据"
    - "报日志注入为高危而无 LFI/JNDI 下游消费者"
    - "报配置注入而未核 reload/restore trigger、或格式是 JSON(newline 非 meta)"
    - "覆盖声明只有分子无分母;「grep 0」无阳性对照就外推产品线、或缺失陈述当否证"
    - "对 SSTI/JNDI→RCE 下 confirmed 或自裁归属;据单个 {{7*7}} 定引擎;{{7*7}} 当 XSS"
    - "多个族、charset、sink 或消费面被合并成一点"
    - "文中出现 HTTP 码/响应体/请求日志(TaskPack 未给 lab)、「已确认/绕过成立」、还原产物"
    - "以全库 grep、数字循环、历史报告或接口名启发式生成分母，未消费 accepted interface_inventory（attack_surface 只是可选语义）"
    - "反向链缺失，或只给正向 taint path；追到 handler/facade/service/DAO/注解就停止而不标 static_unknown"
    - "矩阵行数等于分母，但没有 B/M 身份差集、重复/伪造/未解析清单和 point_id 映射"
    - "同一 grep observation、控制区间或 head 截断预览被复制给大量 refuted/not_applicable 行"
    - "只审计 HTTP interface,未建立自定义端口/协议、本地 IPC、scheduler/job/queue、agent callback、配置导入等非接口面 ledger"
    - "analysis_report 顶层缺 vulnerability_found、vulnerability_count、full_analysis_status、接口/非接口覆盖率或 top_gaps"
  contrast_ref:
    - "experts/vuln_server_injection/methodology/investigation_protocol"
    - "experts/vuln_server_injection/techniques/applicability_matrix"
    - "vuln_code_exec"
    - "review_attack_validator"
    - "bypass_tester"
    - "extractor"
    - "code_restorer"
---

## 概述

适用:本档(`vuln_server_injection`,`本地可写`)在 stage `S10`/`S11` 报候选、写覆盖声明或判 status 之前的自查负样本;被指「sink 存在当注入成立」「净化名当已净化」「SSTI 越权判 RCE」时按对应族处置。不适用:他档误判、真发请求与重放的结论、绕过是否成立的裁决。

**九族自查信号统一见 frontmatter `misjudge_signals`**(1–8 对应 §1 的 ①–⑧,第 9 对应 §2 越权族)。判例原文/payload/长表在 annex(默认不读)。

## 下一跳

- [调查规程](../methodology/investigation_protocol.md) —— ①②③④⑤⑥⑦族判据正源(清点、字符集、值变指令、覆盖矩阵、缺失陈述)。
- [适用性矩阵](../techniques/applicability_matrix.md) —— ①–⑧族取八族值域、每招 `falsify_by` 与档边界清单时。
- [书架地图](../overview.md) —— 看已落地格子。
- [基座阅读协议](../common/discipline/reading_protocol.md) —— 读法与申报口径(起草区豁免)。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。
**本档加严**:禁止执行/解包写盘/跑还原工具/自下 `confirmed`/判绕过成立/对 SSTI·JNDI→RCE 自裁归属(§2)。

记号 A=规程篇 annex §5 判例(全 file:line 在那,禁止另册),P=规程篇,T=技法篇。命中即回 P/T 核,核不过即降级,禁止靠印象维持;引用走六类前缀(正源 contracts §1)。

### 1. 八族误判(禁止怎么知道正踩在里面 → 合格 → 判例;gz 活形式)

| 族 | 禁止可观察信号(踩在里面) | 合格与判例(A=规程篇 annex §5) |
|---|---|---|
| ① sink 存在当注入成立 | 报候选而 `taint_path` 源定义行是 `uniqid()`/int/枚举/config 项/硬编码常量(**非攻击者可控**) | 污点源须请求可控+给源定义行;不可控->**已否证**(否证依据=源行)。A:`nagios-fusion`(uniqid 源)·`dpa`(XPath int)·`axxon`(filter 是配置项) |
| ② 净化名当已净化 | 写「已过滤/已转义」只给函数**名**、无覆盖该族 charset 的**定义行**,或凭黑名单存在即判净化 | 指名净化函数+**定义行 `file:line`**+「逐字覆盖该族 metachar 全集」,或「grep 净化 0 命中」。A:`ad360` `ldapEscape` 覆盖 filter 全集->无 sink |
| ③ 字符集漏判 | 净化只在**单一 charset** 或 V1–V10 **子集**验证:LDAP 只滤 filter 漏 DN(或反之)、CRLF 只滤 `\n` 漏 `\r`、配置只测 V1 raw `\n` | 逐 charset 全覆盖(T §1 值域);LDAP=filter(`\ * ( ) NUL`)+DN(`\ # + < > , ; " =`+空格)**两套**;配置须 V1–V10 全跑(母本 §3.3)。禁止默认「已净化」 |
| ④ 运行时拒当可注入 | 报 CRLF/头注入候选而**无 PHP `header()`/容器 `setHeader` 版本证据**,或把「无 Set-Cookie 回显」直接当否证 | 给 PHP/容器版本证据(PHP `header()`>=5.1.2 拒 `\n`;容器抛 `IllegalArgumentException`);判不出->「**待运行实例证据**」+移交 `dynamic_prober`。A:`softaculous`(回显 `Warning`)·`pam360`(容器异常)·`raritan-emx`(值不进 header) |
| ⑤ 日志写当 RCE/高危 | 报日志注入为高危而**无 LFI/JNDI 下游消费者**,或把「logger 写了字符串」当「日志被执行」 | 登记为「日志伪造」候选+charset;**链后果归 `chain_analyst`**(P §7);无下游->低危。A:`cfengine`(log_message 无 exec、无 include 链) |
| ⑥ 见 setter 当配置可注入 | 报配置注入而**未核 trigger**(reload/restore/save&reboot),或格式是 **JSON**(newline 非 meta),或 write 侧「成功」即当生效 | 值变指令须 writer 不解析 meta+parser 重解析+**有 trigger**(P §5);仅启动解析无 reload->已否证;JSON 禁止本档(母本 §1 I)。A:否 `lightstreamer`(无 config-write MBean)·正 `bb-advantech`(ConfigImport 绕 `inet_pton`) |
| ⑦ 覆盖率当命中率 | 覆盖声明只有分子无分母;「grep 0 命中」 无**阳性对照**就外推「产品线无」;用全库 grep、数字循环或历史报告替代 accepted `interface_inventory`（`attack_surface` 只是可选语义补充）;矩阵只行数相等、无 B/M 身份差集;反向链缺失或中途停止;非接口面被删除或合并 | 三段齐(真实分母/分子/未覆盖,P §3/§3A)+差集逐项「位置＋为何没走＋谁能补」+coverage_reconciliation+非接口面 ledger+sink→source reverse_trace;**0 命中两件套**=阳性对照(同次命中异类>=1)+作用域写死「本资产无」;禁止外推。A:真否证 `unifi`(全树 grep 0+阳性对照);缺失陈述(消费者没跑);禁止当否证 |
| ⑧ SSTI/JNDI 越权判 | 对 SSTI/JNDI→RCE 下 `confirmed` 或**自裁归属**;据**单个** `{{7*7}}`/`${7*7}` 就定引擎;把 `{{7*7}}` 回显当 XSS | 本档只清点 sink+charset,**达成 exec 者入口类型属 `vuln_code_exec`->双类申报**(`[K]`/`conductor` 裁,P §7/T §4);`{{7*'7'}}`=Twig49/Jinja2 7777777->单 payload 禁止定引擎(**external** PortSwigger);logic-less(Mustache)/data 传入->已否证。A:`unifi`(Mustache 无逻辑非 RCE) |

### 2. 档边界类误判(越权 = 交付无效)

`forbidden` kernel 代码级强制,命中即结论作废,禁止以「为了闭环」正当化。

- **自己发请求/重放**:信号=出现 HTTP 码/响应体/请求日志而 TaskPack 未给 lab。-> `forbidden`(AGENTS.md);证明只写进 `verification_spec` 交 `dynamic_prober`,重放归 `review_attack_validator`。
- **自己下 `confirmed`**:信号=用「已确认/可利用」而证据无 `machine_observed`+复现包引用。-> `confidence` 三值 `low｜med｜high`(contracts §3),**纯静态封顶 `med`**(catalog §3);裁决权优先级(禁止P5 不可改,catalog §5.2)-> 禁止推翻 `machine_observed`、禁止与 `review_falsifier` 对判。
- **判绕过成立**:信号=出现「绕过成立/绕过了 WAF/黑名单」。-> 裁决归 `bypass_tester`(自证成立亦须 `review_attack_validator` 重放,catalog §5.3);本档只登记绕过**面**与控制位,走 `ctl:`/`verification_spec`。
- **对 SSTI/JNDI→RCE 自裁归属**:信号=在 finding 里自判「模板注入＝本档 RCE」而不申报双类。-> 入口类型定档归 `conductor`(catalog §3.2),本档;禁止自裁(⑧/§1 与 P §7)。
- **自己跑还原/反编译工具**:信号=引用本档产出的解包物/反编译产物。-> 归 `extractor`/`code_restorer`;只登记三枚 `NEED_*` token(正源 P §7,禁止自造互替),派单归 `[K]`。

未按族/charset/消费面拆点=g5 unmet。无发现是合法结论,但必须附**覆盖缺口**说明(⑦族)。「已否证」/「待定档」=P §3 结论三值;禁止当 status;`status` 五值与 `stop_reason` 六值=P §7(禁止母本状态词、禁止旧 4 值)。
