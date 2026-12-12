---
title: "服务端其他注入技法矩阵（八族 × 可控度 × 消费面）"
doc_class: "technique"
owner: "vuln_server_injection"
must_read: true
source: {kind: "external", ref: "OWASP WSTG LDAP·XPath＋Injection Prevention Cheat Sheet · PortSwigger SSTI · Invicti CRLF（检索 2026-10-18，置信度 中；URL/RFC charset 见 annex §0）· 母本 config §1/§3.3 · sink-taxonomy:160-161,205,207,316-317 · catalog:94,165 · contracts §4.5:123,137", at: "2026-10-18"}
annex: ["applicability_matrix__payload_forms.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  prerequisites:
    - "workdir 可 grep(read-only)＋台账本类行可读;规程篇已走完清点与值变指令回溯"
  falsify_by: "八族全 0 命中且附阳性对照 -> 整篇不适用,走「无发现」＋覆盖缺口说明;或各族净化逐字覆盖该 charset(逐族给定义行)-> 只剩 §3 登记义务;或墙不可读 -> blocked＋NEED_RESTORATION"
  failure_modes:
    - "sink 存在当注入成立:污点源非可控(uniqid/int/config)却报候选"
    - "净化函数名当已净化:无覆盖 charset 的定义行,或只滤一套 charset(LDAP 只 filter 漏 DN)"
    - "越权:发请求/重放、自封 confirmed、对 SSTI/JNDI→RCE 下跨类裁决(双类应交 [K]/conductor)"
evidence_required:
  - "sink_family(§1 八族之一)＋charset_analysis(该族 meta charset＋净化覆盖,行号)"
  - "technique_pick(选中招＋命中信号 A×B×C＋前置证据)"
  - "falsify_evidence(已否证招带 falsify_by＋行号)"
  - "coverage_matrix_row(§3 行式;未覆盖格含谁能补)"
  - "verification_spec(四必答,交 dynamic_prober)"
validity: {as_of: "2026-10-18", review_by: "2027-04-18", target_range: "含 LDAP/XPath/CRLF/日志/配置/模板/JNDI 解析面的目标(Web/API/固件/Java),不预设引擎"}
---

## 概述

适用:本档(`vuln_server_injection`,`本地可写`)已有构造点与净化对照、要为某格**选招或证伪某招**(stage `S10`/`S11`)。不适用:清点/覆盖/值变指令回溯/定档(规程篇)、行为验证(`dynamic_prober`)、`confirmed` 重放(`review_attack_validator`)、绕过裁决(`bypass_tester`)、链组合(`chain_analyst`)、脚本固化(`poc_author`)。本篇按「八族 × 可控度 × 消费面」定格选招,每招给 `falsify_by`。

## 下一跳

- [调查规程](../methodology/investigation_protocol.md) —— 还没清点、没走值变指令回溯与定档判据时(前置;八族/邻档/矩阵活形式在那)。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 报候选前自查「sink 存在当成立」「净化名当已净化」时。
- [书架地图](../overview.md) —— 看已落地格子。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律与申报口径(起草区豁免)。

## 正文

### 1. 三轴值域 + 各族字符集(正文可达;payload 样例 annex)

**A sink 八族**:①LDAP 查询 ②XPath 查询 ③SMTP·邮件头 ④CRLF·HTTP 头·响应拆分 ⑤日志伪造 ⑥配置格式(A–L 族,母本 config §1;JSON-I禁止) ⑦JNDI-lookup 串 ⑧模板·表达式(SSTI/EL/OGNL)。
**B 输入可控度 4 值**:完全可控/部分可控(前后缀固定)/**仅类型或长度可控**(int·enum·uniqid hex·CHECK)/**不可控**(config·硬编码)——后两值 -> 已否证(源定义行)。
**C 消费·回显面 5 值**:in-band(结果/错误串)/差分(响应随真假变)/无回显(盲,写日志/配置/mail)/带外(OOB·JNDI 回连)/二阶(需下游 parser 重解析)。判不出 ->「**待运行实例证据**」+移交 `dynamic_prober`。
**各族 meta charset(g1 值域;禁止默认已净化;payload 样例 annex)**:LDAP=**filter**(RFC2254 `\ * ( ) NUL`)+**DN**(RFC2253 `\ # + < > , ; " =`+首尾空格)**两套**(OWASP)/XPath=`' " [ ] ( ) / @ =`/CRLF=`\r\n`,头注入**单**·响应拆分**双 CRLF**(Invicti;taxonomy:316-317)/邮件头=`\r\n`+头字段换行/日志=`\n\r`伪造行/配置=变体 V1–V10(规程篇 annex §3)/JNDI=`${jndi:<proto>://}` 的 `rmi|ldap|dns`(taxonomy:207)/模板=探测集 `${{<%[%'"}}%\`+定界 `{{ }}`·`${ }`·`<% %>`·`#{ }`(plaintext vs code,PortSwigger)。

### 2. 判别表(八招;external 载荷属 OWASP/PortSwigger/Invicti,判例行号见规程篇 annex §5)

每点绑定一个族、charset 与消费面;`request.burp` 按入口给编码后完整载荷。配置或日志二阶补 reload/读者触发;JNDI/SSTI 逐点标注双类。
| 招 | 适用(A×B×C) | 前置 | `falsify_by` | `failure_modes` |
|---|---|---|---|---|
| LDAP filter | ①×可控×差分/in-band(条目数·bind) | filter 拼接+值来自请求 | escape 逐字覆盖 filter metachar 全集 `\ * ( ) NUL` 每构造点/值来自 config/int 类型 | 无报错当无注入而无条目数差分;净化名当已净化无定义行;**只滤 DN 漏 filter 或反之** |
| XPath | ②×可控×布尔差分 | `evaluate` 拼串+字符串值 | 被拼值全 int/常量枚举/XPath 参数化 | 「含拼接」当可注入不核被拼值类型;int 槽当字符串槽 |
| CRLF 头·响应拆分 | ④×可控×in-band(响应头) | 值进 `setHeader`/`AddHeader`/`header()` | PHP `header()`>=5.1.2 拒 `\n`/容器 `setHeader` 抛异常(须版本证据)/值不进 header | 未核 PHP·容器版本判可注入;无 Set-Cookie 回显当否证而无版本证据;单/双 CRLF 混判 |
| 日志伪造 | ⑤×可控×无回显(写日志) | logger/审计写可控字段 | 日志 strip `\n\r` 后写/**无 LFI·JNDI 下游消费者** | 写日志当 RCE(链归 `chain_analyst`);有日志 sink 当危险而无下游 include/lookup |
| SMTP·邮件头 | ③×可控×无回显/带外(收信人) | `mail()`/`sendmail()` 头字段可控 | mail 库 strip 头换行(PHPMailer)/头字段不可控 | `mail()` 存在当头注入无字段可控证据;sendmail `-X`/第 5 参当普通头注入(配置/命令面,双类) |
| 配置值变指令 | ⑥×可控×二阶(需 reload/restore) | setter→config-write+writer 不解析 meta+有 trigger | setter 全滤 newline(V1–V10 全否)/config 仅启动解析无 reload/JSON 格式 | 见 setter 当可注入不核 trigger;JSON 当 newline 面;write 侧成功当生效(未查 reload) |
| JNDI-lookup | ⑦×可控×带外(回连) | `InitialContext.lookup`+用户 URL/log4j lookup+出站 | 无 lookup sink/log4j>=2.15/出站封禁(带外禁止证不可注入) | lookup 存在当可注入而 URL 不可控;grep 0 JNDI 当否证无阳性对照;**JNDI→RCE 结果自判**(双类→code_exec §4) |
| 模板·表达式(SSTI) | ⑧×可控(拼进模板非 data)×in-band(数学回显) | 引擎有逻辑(非 logic-less)+拼进模板 | logic-less 引擎(Mustache)/输入作 **data** 传入非拼串/全树 0 引擎 sink | 单 payload 成功即定引擎(`{{7*'7'}}`=Twig49/Jinja2 7777777 歧义);`{{7*7}}` 当 XSS 未分 context;**SSTI→RCE 结果自判**(双类→code_exec §4) |

### 3. 覆盖矩阵投影 + `check_kind` 分型(供 gate cite)

**等价关系(全档写死)**:g3 assert 名「本类 sink 覆盖声明」(contracts §4.5:137、catalog:160),工件形态=覆盖矩阵 ->「必须附**本类 sink 覆盖矩阵**」折算自上游「覆盖声明」,禁止写「覆盖说明」。**分母/分子/未覆盖/0命中两件套活形式在规程篇 §3**(禁止另立);本篇给每招**投影**:行=八族、列=适用信号+结论三值(候选/已否证/待定档),已否证填 `falsify_by`+行号。
`check_kind`(供 gate cite):**`evidence_ref`**=五项 `evidence_required` 各带行号/`config_key`、charset 给覆盖定义行、或「**待运行实例证据**」+移交档名;**`manual`**=g1–g4 逐条 met/unmet+理由、0 命中带阳性对照与作用域写死、八族矩阵逐格给结论。

### 4. 档边界(越权即交付无效)

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。
- 枚举/定位/选招/`falsify_by`/`verification_spec`=`[本]`;**发请求**=`dynamic_prober`;**`confirmed`**(须 `machine_observed`+repro)与重放=`review_attack_validator`;**绕过裁决**=`bypass_tester`;本档只登记绕过面,**纯静态 confidence <= `med`**(catalog §3)。
- **⑦JNDI/⑧模板达成 exec 者**入口类型「字符串进解释器」属 `vuln_code_exec`(catalog:94,165)->**双类照常申报**(`[K]` 标冲突、`conductor` 裁),禁止自裁 RCE 成立。
- **还原工具**(`javap -c -p`/GoReSym/de4dot/`unsquashfs`/`binwalk -eM`)=`extractor`/`code_restorer`;本档只登记三枚 token(规程篇 §7),派单归 `[K]`。
