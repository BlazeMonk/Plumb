---
title: "出站面误判自查：取证·结论·动作三面"
doc_class: "pitfall"
owner: "vuln_ssrf"
must_read: true
source: {kind: "vault", ref: "escalation:86,107,110,117 · anti-stagnation:56,90 · vault black/leostream/VULN-002-…:34-39,70,97,182-189 · vault black/spring-boot/VULN-001-…:23,47,151 · targets 6 份 SSRF 审计＋maptiler/omnis/pdfRest PITFALLS＋citrix nitro（`:155` 邮箱;禁止引）· 短名与 file:line 见 annex §0", at: "2026-10-17"}
annex: ["known_misjudgments__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  misjudge_signals:
    - "以 `new URL(` 类命中数当 sink 数，或以 `400 Invalid URL` 当「本无 sink」"
    - "只写「有 URL 字段」即报 host 可控，无 host 来源行号"
    - "写「某作业会请求该 URL」而无调度注册点行号"
    - "以函数名或黑名单存在记「已过滤」，无实现定义行"
    - "`verification_spec` 里出现目标库不支持的 scheme"
    - "文中出现 confirmed、绕过成立、实测请求、监听器日志、解包产物"
    - "写「有 allowlist/黑名单 -> 不可利用」而未答 302、再解析、双 parser 三问"
    - "C 判级写「全回显」而证据只有一条错误文本或一个布尔"
    - "覆盖声明只有分子，或一轮 grep 0 命中即写「本资产无出站面」/外推产品线"
    - "多个 scheme、handler、校验层或调度路径被合并成一个候选点"
    - "以「本地实例没有元数据服务」否证该面，或把「本形态不触发」写成「无 sink」"
  contrast_ref:
    - "experts/vuln_ssrf/methodology/investigation_protocol"
    - "experts/vuln_ssrf/techniques/applicability_matrix"
    - "dynamic_prober"
    - "review_attack_validator"
    - "bypass_tester"
---

## 概述

适用:本档(`vuln_ssrf`,`read-only`,stage `S10`/`S11`)三面自查负样本——**取证面**(证据形态对不对)→ **结论面**(据证据写下的「已挡／可利用／无发现／否证」)→ **动作面**(有没有越权)。被指「存 URL 字段当 sink」「构造当发出」「scheme 面按输入串判」「有 allowlist 就当已挡」「0 命中当否证」时按族处置。不适用:判据正源(规程篇/技法篇)、他档结论、真发请求与重放得出的结论。

信号见 frontmatter `misjudge_signals` 十条:1–5 → §1 ①–⑤,6 → §3,7–9 → §2 ⑥–⑧,10 → §2 ⑨ 与 §4。判例原文 annex A§n(默认不读)。

## 下一跳

- [清点与覆盖矩阵规程](../methodology/investigation_protocol.md) —— 命中族后回核判据正源。
- [适用性矩阵](../techniques/applicability_matrix.md) —— 三轴值域、六招 `falsify_by`、档边界归属(§4)。
- [本库书架地图](../overview.md) —— 看已落地格子。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

A=annex 判例(§1 manageengine/§2 navixy・graphdb/§3 nsm・iris/§4 母本与升级面/§5 其余靶档与 vault/§6 结论词转译表),P=规程篇,T=技法篇;**误判族 ①–⑨**(①–⑤ 取证、⑥–⑨ 结论;本档折算;禁止跨档裸引),命中回 P/T 核,核不过即降级。

### 1. 取证面五族

| 族 | 禁止误判 →处置 |
|---|---|
| ① 构造当发出 | 禁止以 `new URL(` 类命中数当 sink 数(A§1);禁止只解析/只比较的行报成候选;禁止以 `400 Invalid URL` 当「本无 sink」(A§5)。通式三件齐(P§1),工具类封装给定义行。 |
| ② host 可控度看错 | 禁止见「有 URL 字段」即报 L1(A§2);禁止host 是常量即判本面无洞,漏「有端点覆盖常量」(A§3)。按 T§1 B 轴五级给行号,L3/L5 记「禁止本档」。 |
| ③ 消费点与调度 | 禁止写「某作业会请求该 URL」而无**调度注册点行号**;反例向:从未被调度的作业报成可触发(A§2)。P§1 四问逐问落证据;**首访问惰性初始化** != 写入即发出(A§2);写法见 §4。 |
| ④ 函数名当净化 | 禁止凭函数**名字**记「已过滤」;禁止见黑名单存在即记「已挡」而不核段覆盖(仅 4 项,A§5);禁止不查「允许连到哪些目标」型配置白名单键。指名校验函数+**定义行**或「grep 0 命中」;段覆盖 P§2。 |
| ⑤ 协议面按输入串判 | 禁止见 `file://`/`gopher://` 字样就报可读盘或可注入(A§1–A§3);禁止库版本查不到就按缺省假定当已判。P§4 登记三件与版本缺项记法。 |

### 2. 结论面四族

| 族 | 禁止误判 →处置 |
|---|---|
| ⑥ 「已挡」结论 | 禁止「有 allowlist/黑名单 -> 不可利用」而不答三问:校验在**跟随 302 之前还是之后**(母本 escalation:108);校验与发出之间是否**再解析**(母本 escalation:107);**校验侧与取用侧是否两个 parser**。禁止把「校验面 0 命中」写成「不可利用」——那是 control_absent(归 `bypass_tester`)。P§2 四查逐查落行号,缺一 -> g1 unmet。 |
| ⑦ 可利用性结论 | 禁止把「响应里有错误文本」记成全回显;禁止连接拒、超时、TLS 失败、DNS 失败四类混记一种;禁止把「无回显」写成「不可利用」而不写带外路径;禁止把出站 TLS 的回连写成「可读到明文响应」。按 T§1 C 轴四级判级各给一条证据行;判不出 ->「**待运行实例证据**」+`dynamic_prober`;上限 T§4(纯静态;禁止超 `med`)。 |
| ⑧ 「无发现」结论 | 禁止覆盖声明只有分子、无分母与未覆盖格或「看过」充数;禁止一轮 grep 0 命中即写「本资产无」或外推产品线;禁止把**参数被静态忽略**当「已否证出站面」(A§3)。P§3 五义务自答,0 命中两件套=阳性对照(异类命中 >=1)+作用域写死;**哪些 0 有证明力**=消费点确证被调用+出站差异能到观测面双成立,否则只是**缺失陈述**。 |
| ⑨ 「否证」结论 | 禁止用「本地实例或 Docker 无元数据服务」否证——母本原则:云元数据是**部署形态**非产品属性,「本地无」是断言(escalation:110,A§4);禁止把取值须先 PUT 取 token 说成「元数据面全关」而不写清门禁级(A§1)。逐面写「依赖哪种部署形态＋证据」;判不出 ->「**待运行实例证据**」+`dynamic_prober`。 |

### 3. 动作面误判(越权=交付无效)

`forbidden` kernel 代码级强制,命中即结论作废;禁止以「为了闭环」正当化(`g4`/`gz` 核第一条);**归属与三态正源 T§4**,本节只给信号。

- **自己发请求验证**:信号=交付出现 HTTP 码、响应体、请求日志或监听器字节 -> 只写进 `verification_spec` 交 `dynamic_prober`;注意:上游判例常混静态与 curl/listener 观测 -> 引用须切分,动态那半;禁止当本档产出。
- **自己下 `confirmed`**:信号=「已确认/可利用/SSRF-CONFIRMED」而无 `machine_observed`+复现包(A§1/A§5)-> 纯静态封顶 `med`(catalog:65);禁止推翻 `machine_observed`(正源 T§4)。
- **自己跑还原工具**:信号=引用本档产出的解包物或反编译产物(A§2/A§3)-> 只登记三枚 token(详表 P§5),禁止据符号空洞下「本组件无出站能力」。
- **把绕过写成结论**:信号=「绕过成立」「绕过了 allowlist/黑名单」-> 只登记控制位与残余控制,走 `ctl:`;裁决归 `bypass_tester`(须重放,catalog:197)。
- **抢入站解析差异**:信号=request-target、反代与后端 URI 视图不一致、缓存键混淆 -> 归 `vuln_http_protocol`(catalog:166),本档只留出站侧两 parser(P§4);开放重定向(A§3)禁止当本档 sink。

### 4. 终态与状态词(gz 活形式)

禁止把「本形态不触发」写成「无 sink」或 `blocked`——它是**已否证**(带机制与行号);禁止把「已否证」/「待定档」(P§3 三值)当 `status`。`status` 五值与 `stop_reason` 六值正源 P§5(禁止母本状态词 `BLOCKED:*`/`DONE_NO_RCE`;转译 A§6)。收口写「非 RCE 供披露」前须先给**升级穷尽证明**(母本 escalation:86:禁止断言「应该不能升级」),链归 `chain_analyst`、可达性归 `dynamic_prober`。

未按 scheme/handler/校验层/调度路径拆点=g5 unmet。「无发现是合法结论但必须附**覆盖缺口**说明」(⑧族,禁止简写「覆盖说明」)。
