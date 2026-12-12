---
title: "解析差误判自查：八族信号与正反对照"
doc_class: "pitfall"
owner: "vuln_http_protocol"
must_read: true
source: {kind: "retro", ref: "母本仓 targets 判例（根见 annex 路径基准）：mikrotik-chr/PITFALLS.md:72,73,118 · searchblox/PITFALLS.md:15-17,50-52 · parasoft-ctp/PITFALLS.md:19 · poste-io-mailserver/PITFALLS.md:26,27,30 · wavestore-vms/PITFALLS.md:36 · cacheguard/PITFALLS.md:25-28,31-34 · acoem-congrego/PITFALLS.md:12 · soti-mobicontrol/PITFALLS.md:40,41 · microsoft-system-center-2025/PITFALLS.md:17,19 · docs/uri-confusion-bypass-methodology.md:18,44-47 · docs/rfc-semantic-differential-methodology.md:207-220 · docs/unauth-rce-pattern-library.md:193-196 · vault《请求走私笔记》md:7,17,148", at: "2026-10-18"}
annex: ["known_misjudgments__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  misjudge_signals:
    - "用 4xx/5xx/2xx 判解析器行为或门是否答话，无 body 指纹"
    - "写「前后端解析不一致」却没写死哪层用原始串／解码串／归一化串"
    - "编码变体跳过 filter 即记候选，未判路由侧是否命中同一目标"
    - "引一条反代或 httpd 配置项就否证整条链"
    - "见转发头读取点即报可绕，或见剥离即报真门"
    - "用探针（curl 类）打变体后据 404 否证解析差"
    - "证据行全在 Alias/rewrite/path_info 配置里"
    - "候选指向标准件自身的解析缺陷"
    - "多个格、层对或解析机制被合并成一点，走私后续请求缺失"
    - "文中出现走私成立、绕过成功、实测请求、还原产物"
  contrast_ref:
    - "experts/vuln_http_protocol/methodology/investigation_protocol"
    - "experts/vuln_http_protocol/techniques/applicability_matrix"
    - "vuln_route_bypass"
    - "auth_auditor"
    - "bypass_tester"
    - "dynamic_prober"
    - "review_attack_validator"
    - "extractor"
    - "code_restorer"
---

## 概述

适用:本档(`vuln_http_protocol`,`本地可写`)在 stage `S10`/`S11` 报候选、写覆盖矩阵或判 status **之前**的自查负样本;被指「状态码当解析证据」「绕过与路由互斥」时按对应族处置。不适用:他档误判、真发请求与重放的结论、绕过是否成立的裁决。

**自查信号统一见 frontmatter `misjudge_signals` 九条**(1–8 对应 §1 的 ①–⑧,第 9 条对应 §2)。判例逐字原文在 annex(默认不读)。

## 下一跳

- [调查规程](../methodology/investigation_protocol.md) —— ①②③⑤⑥⑦族判据正源(四件合格线、层归属、覆盖矩阵、`verification_spec`)。
- [适用性矩阵](../techniques/applicability_matrix.md) —— ④⑧族取三轴值域、招的 `falsify_by` 与越权清单时。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律与申报口径。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

记号 A=annex 判例(§1 状态码/§2 层归属与序/§3 转发头三态/§4 探针与配置/§5 标准件与自研/§6 变体矩阵),P=规程篇,T=技法篇;命中即回 P/T 核,核不过即降级。引用走六类前缀(正源 contracts §1)。注意:§1 的 ①–⑧ 是本档**局部族序**,跨档;禁止裸引(`vuln_file_access` 有 `误判①`–`⑨`、`vuln_sqli` 有八族序数,同字不同档)。注意:`targets/*/PITFALLS.md` 踩坑编号属**靶档本地域**(上界 >=P29),禁止与母本 deployability 层 `{P1,P2,P3,P4,P9}`、RUNBOOK `P0-P2` 混引。

### 1. 八族误判(误判信号 → 合格 → 处置)

| 族 | 怎么知道自己在踩(可观察信号) | 正反对照与处置 |
|---|---|---|
| ① 状态码当解析证据 | 结论以 HTTP 码收尾而无 body 指纹;或据 4xx/5xx 写「解析器拒绝／没进解析」 | 禁止405/415 当「未授权可达」(A§1:动词匹配与 Content-Type 协商在 `ContainerRequestFilter` **之前**,只证「路径存在」);禁止500 当「解析失败」(A§1:真因是 `Content-Length` 校验拒绝,**根本没进 multipart 解析**);禁止5xx 当「未发火」(A§1:4xx/5xx 都不能单独当阴性)。用 body 指纹分层判「哪道门答的话」(A§1 `LEN` 鉴别器 14/146/817、444->`CODE=000`);取指纹须真发请求 ->「**待运行实例证据**」+移交 `dynamic_prober` |
| ② 未固定层归属 | 写了「前后端解析不一致」却找不到「哪层用原始／解码／归一化串」三问答案 | 禁止只报「存在双重解码」;禁止见 `getRequestURI()` 就当前缀匹配(A§2:`matches(regex)` 是 Java **全串**匹配 ≡ `^…$`,该串是 Tomcat **已归一化点段**的**未解码**串)。三问写死(P§3),未固定 ->「待定档」;禁止判否 |
| ③ 绕过与路由当同一件事 | 编码变体「跳过了许可门」即记候选可利用 | 禁止把「跳过门」当「打到目标」(A§2②:`%76` 能跳过许可门,但 Jersey 路由用**同一未解码串** -> 路由不到目标,实测 95B 404 -> **绕过与路由互斥**)。两侧各给行号;互斥 -> 记「待定档」+说明,禁止记候选 |
| ④ 配置整包外推 | 引一条 `fastcgi_params`/`nginx.conf` 项就否证或坐实整条链 | 禁止用 `HTTP_HOST $host` 否证 Host 头重定向(A§4:它只管 `$_SERVER['HTTP_HOST']`,而 `return 301 https://$host$request_uri` 本身就把 Host 反射进 `Location`)。逐条链看「用哪个变量、在哪个指令里」;禁止整包外推;门真伪归 `auth_auditor`/`bypass_tester` |
| ⑤ 假门槛与真门槛不分 | 见 `X-Forwarded-For` 读取点就写「可绕」,或反向见反代有 strip 就写「真门」 | 禁止静态断言 XFF 可绕(A§3:三态取决于反代对客户端 XFF 是强制覆盖/未剥离/不动,母本仓明写「必须动态验证…**不静态断言**」)。落三态+两侧行号,判定交 `dynamic_prober`/`bypass_tester`;只登读取点、比较点、剥离证据 |
| ⑥ 探针侧归一化 | 用 curl 类打变体,据 404 否证解析差 | 禁止客户端已折叠 `..`(A§4:curl/HTTP 库发送前规范化 -> 服务端收到折叠串,假否证);禁止尾斜杠差异未分辨(A§6:`/console` 无尾斜杠 302 到 `/console/`,两者是不同请求)。`verification_spec` 写死「原样发出、禁止客户端路径归一化」(T§5①);本档;禁止自己发请求 |
| ⑦ 配置层当 parser 层 | 证据行全在 Alias/ScriptAlias/rewrite/path_info/DocumentRoot 里 | 禁止把标准 httpd **配置指令组合**当解析差(A§5:母本仓 `W1–W11` 族管配置层,`W5/W6` 是 config 层穿越**非 parser 层**)。只登 parser 本体与自研中间层;配置族候选转 `vuln_route_bypass`/`vuln_admin_surface` 并**照常双类申报** |
| ⑧ 变体矩阵全否即面不存在 | 写「试了 N 种变体全不绕 -> 无解析差」 | 禁止把「这组变体不绕」外推成「该格无差异」(A§6:`%2f`/尾斜杠/矩阵参数/查询串全不绕,真结论是**匿名不可达**禁止「无解析差」)。逐格给作用域+阳性对照(P§4);变体用母本仓已登记矩阵(A§6:末尾斜杠/大小写/编码/`..`/双斜杠类 10 变体);禁止自造一小撮 |

### 2. 档边界类误判(越权=交付无效;gz 活形式)

`forbidden`(AGENTS.md:11)kernel 强制,命中即作废,禁止以「为了闭环」正当化。**信号 → 归属**:

- 出现 HTTP 码/响应体/请求日志而 TaskPack 未给 lab -> 命中 `forbidden` 三项(清单=T§4);证明写进 `verification_spec` 交 `dynamic_prober`,重放归 `review_attack_validator`。
- 出现「走私成立/绕过成功/绕过 WAF 或认证」-> 绕过三态归 `bypass_tester`、`confirmed`(须 `machine_observed`+repro)归 `review_attack_validator`;**纯静态 `confidence` <= `med`**(T§4)。
- 主体是「到达不该到达的 handler」-> `vuln_route_bypass`(P§1 分界);「属性被绑定进对象图」-> `vuln_object_injection`。
- 引用解包物/反编译产物 -> `extractor`/`code_restorer`,只登记三枚 token(值域=P§5 禁止自造互替),派单 `[K]`;「链打通」-> `chain_analyst`。

未按格/层对/机制拆点或走私后续请求缺失=g5 unmet。无发现是合法结论但必须附**覆盖缺口**说明+本类 sink 覆盖矩阵(P§4);「已否证」/「待定档」属**结论类** 禁止当 `Delivery.status`(五值=P§5)。禁止自封 `achieved`(gz)。
