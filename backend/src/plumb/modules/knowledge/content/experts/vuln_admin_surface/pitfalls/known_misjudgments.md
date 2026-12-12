---
title: "管理面清点误判自查：八族信号与正反对照"
doc_class: "pitfall"
owner: "vuln_admin_surface"
must_read: true
source: {kind: "vault", ref: "本项目 vault/catalog/contracts 与历史 annex", at: "2026-10-22"}
annex: ["known_misjudgments__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S9"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  misjudge_signals:
    - "结论以状态码收尾而无 body 指纹，或据 200/302/404 定面的存在与可达"
    - "写了「管理面存在」却没有位置四值与其声明依据行"
    - "据鉴权装饰或某配置位断言门为真或为假"
    - "负断言未写死作用域、无阳性对照，或把不同分母的数互换"
    - "研究态自建账号、自加配置键或研究环境绑定被写成产品默认态"
    - "配置键名或旗标默认值取自转述、summary 或推测"
    - "把管理面的文档化功能当漏洞，或反向把 by-design 当挡箭牌"
    - "只证到 auth 门而没证到命令分发；或只清一层分发面"
    - "多个端点、命令、开关、位置或门变体合并在一个点档案;请求序列缺无凭证/同形错凭证对照"
    - "文中出现 confirmed、绕过成立、注入成立、实测请求、还原产物"
  contrast_ref:
    - "experts/vuln_admin_surface/methodology/investigation_protocol"
    - "experts/vuln_admin_surface/techniques/applicability_matrix"
    - "cred_config_hunter"
    - "auth_auditor"
    - "vuln_authz_vertical"
    - "vuln_code_exec"
    - "bypass_tester"
    - "dynamic_prober"
    - "review_attack_validator"
    - "surface_mapper"
    - "api_extractor"
    - "value_assessor"
    - "extractor"
    - "code_restorer"
---

## 概述

适用:本档(`vuln_admin_surface`,`本地可写`)在 stage `S9`/`S10`/`S11` 报候选、写覆盖矩阵或判 `status` **之前**的自查负样本;被指「状态码当可达」「面存在即面可达」「门声明即门真伪」时按对应族处置。不适用:他档误判、真发请求与重放的结论、门能否绕过的裁决。

**自查信号见 frontmatter `misjudge_signals` 十条**(1–9 对应 §1 的 ①–⑨,第 10 条对应 §2)。判例逐字原文在 annex(默认不读)。

## 下一跳

- [调查规程](../methodology/investigation_protocol.md) —— ②③④⑧族判据正源(四件合格线、位置四值、覆盖矩阵三段与 0 命中三要件)。
- [适用性矩阵](../techniques/applicability_matrix.md) —— ①⑤⑥⑦族取招的 `falsify_by`、by-design 可分性判据与越权清单时。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律与申报口径。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

记号 A=annex 判例(§1 状态码/§2 位置/§3 门与分发/§4 负断言/§5 开关账号/§6 标准件与 by-design),P=规程篇,T=技法篇;命中即回 P/T 核。引用走六类前缀(正源 contracts §1)。注意:①–⑧ 是本档**局部族序**,跨档;禁止裸引(`vuln_file_access` 有 `误判①`–`⑨`、`vuln_http_protocol` 有八族序数)。注意:`targets/*/PITFALLS.md` 踩坑编号属**靶档本地域**(上界 >=P29),禁止与母本 deployability `{P1,P2,P3,P4,P9}`、RUNBOOK `P0-P2` 混引;`G<n>` 上游三个码空间,引用须带出处。

### 1. 八族误判(误判信号 → 合格 → 处置;gz 活形式)

| 族 | 怎么知道自己在踩(可观察信号) | 正反对照与处置 |
|---|---|---|
| ① 状态码当存在与可达 | 结论以 HTTP 码收尾而无 body 指纹 | 禁止200 当端点存在(实为 SPA 兜底页);禁止登录页 200 当功能可达;禁止无 302 当登录失败(A§1)。**状态码永不作判据**:用响应体特征串/字节数/md5/配置命中数;取指纹须真发请求 ->「**待运行实例证据**」+移交 `dynamic_prober` |
| ② 面存在当面可达 | 写了「管理面存在」却给不出**位置四值**与**声明依据行** | 禁止只证「声明端口＋有路由＋常驻」就写「远程可达」(静态证据+动态未验)反例向把**研究环境安全绑定**当产品默认回环(A§2)。四值之一+依据行(P§2):`默认回环`/`非网络` -> 登记为同主机/IPC/loopback 触发前置,来源→sink 链存在时保持 candidate;`研究绑定` -> 按对外判并注明;「不对外故无价值」;禁止当否证 |
| ③ 门声明当门真伪 | 据鉴权装饰、某配置位或注解断言门为真、为假或可绕 | 禁止认证开关位取值即断言未授权可访问;禁止「opt-in 过滤器＋空的安全配置类」即断言无认证强制;禁止某处有鉴权约束就当门在生效路径上(A§3)。只登 `gate_declared` 原文行+「禁止本档判真伪」(P§1);真伪 -> `bypass_tester`/`auth_auditor`/`vuln_authz_vertical` |
| ④ 负断言失精度 | 写「无该面／无内置账号」却没写死作用域与阳性对照,或相近的数互换 | 禁止grep 0 就写「无 X」(`stripped` 制品下属**缺失陈述**);禁止「本资产无」推广成「产品线无」(余例:措辞与三分母互换 A§4)。0 命中三要件(P§4);缺前置的失败只记「方法无效／未判定」;禁止记否证 |
| ⑤ 研究态当产品默认态 | 台账出现自建账号、自加配置键、自改绑定,或键名与默认值无处可核 | 禁止为跑通实例**自建的账号**写成出厂账号(纪律=逐字段标「我选的」/「代码默认」);禁止**自加的键或许可**当「默认即启用」(处置=删键重测);禁止**自造键名**进台账或默认值取自上一轮 summary(A§5)。面开关四问(T§2);须运行实例定的 ->「**待运行实例证据**」+移交档名 |
| ⑥ by-design 与漏洞互混 | 把管理面文档化功能当漏洞报;或反向拿 by-design 挡掉真有增益的链 | 禁止见「admin 能跑脚本／改配置」就报 RCE(管理面本就是设计上的高权入口)反例向用 by-design 挡掉注入型缺陷(A§6)。**可分性判据**三条(折算 rce-pattern:423+stoploss:127):出厂身份是否已最高权(**增益 0 -> 不计**)、厂代码是否知情设防、进程是否自建降权;计不计 -> `value_assessor`/`review_severity_ranker` |
| ⑦ 标准件本体缺陷当产品 0-day | 证据行全落在标准件自身调试端点实现或其上游版本缺陷 | 禁止标准件自身端点的上游 CVE 当产品 0-day(母本仓;禁止分析标准服务)反例向把整个面丢掉:三条豁免命中任一仍须清点(清单 A§6);禁止「内部 DB／调试端口非远程可达」当「无凭据可泄」。每条标载体轴四值(T§1);本体版本情报转 `sca_analyst`/`intel_scout`(A§6) |
| ⑧ 只证门不证分发 | 报「未授权可达某管理面」却没给命令分发或参数入口的行 | 禁止证到端点无鉴权装饰就断言可达某能力(命令名硬编码、分发按**字符串长度**选分支 -> 结构性不可达);禁止只清一层分发(另一层命令集**更大**不在角色门表内);禁止只走到 sink 就收尾(校验器在 sink **之后**若干字节,A§3)。逐命令一行+参数入口行+分发依据行(T§2);「门遗漏 handler」;禁止写成「门被绕过」 |
| ⑨ 独立点合并 | 一个档案覆盖多个端点、命令、开关、账号位点、位置、门或转发变体;或请求执行清单缺失 | 按 g5 拆点并各交六件套;HTTP 保留候选与错凭证对照,本地/未启用面列全部触发条件。 |

### 2. 档边界类误判(越权=交付无效)

`forbidden`(AGENTS.md:11)kernel 强制,命中即作废,禁止以「为了闭环」正当化。**可观察信号**(归属清单=T§4):① 出现 HTTP 码/响应体/监听 socket 实测而 TaskPack 未给 lab;② 出现「未授权可达已证实／绕过成功／注入成立／`confirmed`」字样;③ 出现默认口令、序列号、维护账号口令、license key、调试 token 的**值**(只登 `file:line`+形态);④ 引解包物或反编译产物却未登记三枚 token(值域=P§5);⑤ **纯静态 `confidence` 写成 `high`**(上限 `med`,catalog:65,141)。

无发现是合法结论但必须附**覆盖缺口**说明+本类 sink 覆盖矩阵(P§4);「候选／已否证／待定档」属**结论类** 禁止当 `Delivery.status`(五值=P§5)。禁止自封 `achieved`(gz)。「不可达」;禁止等价「无漏洞」:环境缺件造成的不可达记 `NEED_EXTRACTION` 或「待运行实例证据」。
