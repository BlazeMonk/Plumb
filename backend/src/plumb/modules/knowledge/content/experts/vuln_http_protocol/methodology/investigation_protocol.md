---
title: "入站解析差静态清点规程与六格覆盖矩阵"
doc_class: "methodology"
owner: "vuln_http_protocol"
must_read: true
source: {kind: "vault", ref: "vault《请求走私笔记》md:7,17 · 母本仓《uri-confusion》md:18,25,44-47 · 《rfc-semantic》md:207-220 · annex §1–§5（短名↔真名在该册路径基准段）· catalog:105,166,172,182,241 · contracts:54,55,56,123,138,177 · AGENTS.md:11,15-19,40", at: "2026-10-18"}
annex: ["investigation_protocol__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  not_applies:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "product_family", match: "eq:no_http_ingress"}
  prerequisites:
    - "workdir ro 可 grep；台账本类行可读（catalog:182）"
    - "解析栈/反代/缓存配置已装配（contracts:138）"
    - "deny-by-default -> 响应码与体非本档输入（AGENTS.md:40）"
  stop_conditions:
    - "墙不可读 -> blocked＋NEED_RESTORATION＋墙类型三值"
    - "内层未解出 -> partial＋NEED_EXTRACTION"
    - "只到反编译产物 -> partial＋NEED_SECOND_MEANS"
    - "层对单侧不可读 -> partial＋覆盖缺口"
    - "须真发请求 ->「待运行实例证据」＋dynamic_prober"
    - "6 单元全 0 且复算闭合 -> 报告覆盖 complete、顶层 Delivery.status=complete；存在未闭合单元 -> 报告覆盖 partial + gaps/open_items，顶层 Delivery.status=complete"
  neighbor_boundary: "vuln_route_bypass=绕过多层防护的可达性|vuln_ssrf=出站目标可控|auth_auditor=断言校验|bypass_tester=绕过三态|dynamic_prober=发请求|review_attack_validator=confirmed 与重放|chain_analyst=链组合|poc_author=脚本|extractor·code_restorer=解包还原|api_extractor=接口穷举|vuln_object_injection=属性进对象图|kernel=派单/台账/终态|conductor=仲裁|禁止本档=入站帧与路由解析层差异清点"
evidence_required:
  - "diff_evidence（g1：两侧行原文＋差异那步）"
  - "sink_row_ref（g2：file:line 或 config_key）"
  - "taint_path（g2：逐跳含归一化那跳）"
  - "family_cell（§2 六格归属）"
  - "verification_spec（§5 四必答）"
  - "coverage_statement（§4 三段）"
---

## 概述

适用:本档(`vuln_http_protocol`,E 类,`本地可写`)清点**入站解析层歧义**——帧边界、头解析、authority/转发头信任链、URI 归一化、缓存 key、协议切换——并给差异证据、覆盖矩阵与 `verification_spec`。不适用:判走私成立与判绕过、发请求或重放、下 `confirmed`、链组合、脚本固化、解包还原、他类 sink。

## 下一跳

- [适用性矩阵](../techniques/applicability_matrix.md) —— 为某格选招、证伪某招或查越权清单时。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 拿状态码当解析证据时。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律与申报口径。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

引用走六类前缀(正源 contracts §1)。vault 笔记属**个人笔记** -> 四模式只作线索。逐点六件套;`point_id`=格+层对+字节差异+变体;CL-TE/TE-CL 等不同解析机制拆点。

### 1. 分界写死

本档=**入站解析层歧义**:同一请求经**两层及以上**处理(反代×应用、TLS×HTTP、HTTP/2×HTTP/1.1、httpd×CGI 或 servlet)被解析成**不同帧边界/字段值/路径归属/authority 归属**(折算 rfc-semantic §3.1;catalog §3.2:166)。母本 uri 专题按 catalog D11:241 并入;sink 族=`smuggling/desync/host-header/cache poisoning/uri-confusion/WS`(catalog:105)。

`vuln_route_bypass`=**绕过多层防护的可达性**:「两层解析结果不同」-> 本档,「到达不该到达的 handler」-> 它(互指:其规程篇 `neighbor_boundary` 作「vuln_http_protocol=入站帧与解析栈本体」)。同位置双类照常申报 -> 冲突标记 `[K]`、仲裁 `conductor`(catalog §3.2:172)。禁止越权清单与 `confidence` 上限见技法篇 §4。

### 2. 六格清点面(=矩阵格子清单,活形式)

先枚举层——**没有两层就没有解析差**;逐层记「谁提供(标准件／自研)＋读哪些字段」

- **帧边界**:`Content-Length`/`Transfer-Encoding` 读取点|分块长度解析|同名头重复取值点|multipart `boundary`
- **请求行与头解析**:request-line 拆分|头名大小写折叠|行终止符 `\r\n` 与裸 `\n`|头折叠续行|绝对形式 URI|HTTP/0.9 无 `Host`
- **authority 与转发头信任链**:`Host` 读取点|`X-Forwarded-Host`|`X-Forwarded-For`|`X-Original-URL`/`X-Rewrite-URL`/`X-Forwarded-URI`|反代 strip-then-set 或 append
- **URI 归一化**:解码与归一化的**先后**|大小写折叠|尾斜杠|`%2f`/`%5c`/双编码|矩阵参数 `;`|点段 `..`|`%00`|双斜杠
- **缓存 key**:构造点|取原始值还是归一化值|`Vary` 清单
- **协议切换**:`Upgrade: websocket`|h2c|HTTP/2 伪首部 `:authority`/`:path`/`:method` 转 HTTP/1.1 那一步

两条筛选:① **只清自研那一层**——标准件自身解析缺陷;禁止当产品 0-day;对象=自研 httpd/反代层/自注册路径型 filter(uri-confusion §0.3:44-47、§0.2:38 例外)。② 禁止把**配置指令组合**当解析差——Alias/rewrite/path_info 属配置层=母本仓 `W1–W11` 族(uri-confusion §0.1:18「W5/W6 是 config 层穿越,非 parser 层」)。自研库预警 annex §4(**预警**级;禁止直接立项)。

### 3. 一条的合格线(g1+g2;g2 活形式)

四件缺一不合格:① 两侧解析点各一行原文 `file:line` 或 `config_key`;② **各层看到什么**(原始/解码/归一化串,逐字);③ **差异那一步**=解码/归一化/取值序/截断/折叠;④ 格归属(§2)。且**先固定层归属**「哪层用原始串、哪层用解码串、哪层做归一化」,未固定 ->「待定档」;禁止判否(annex §5)。禁止不合格(合成,禁止当判例引):只写「前后端解析不一致,可能走私」。

**重复参数取值序**(HPP 同族)本档只管**解析层取首值还是末值**:哪层当 list、哪层当单值、取值点原文行与取值序证据(annex §5②;vault 笔记:17「前端取第一个 CL、后端取第二个」)。**污染后果**(属性进对象图)-> `vuln_object_injection`(其规程篇把「HPP 与重复参数首末」交本档);`api_extractor` 规程篇「参数级 sink」不适用项/技法篇 `falsify_by` ③/其 g3 隐式路由差异面均交本档 -> 只登指针;禁止重定义。

### 4. 覆盖矩阵(E 类义务;g3)

无发现是合法结论但必须附**覆盖缺口**说明;E 类另须附**本类 sink 覆盖矩阵**。**分母=六格 × 层对枚举**,禁止用接口条数当分母。每格三段:**分母**=命中解析点行集合(「层对不可枚举」也算一格)|**分子**=走完 §3 四件并给结论的行,结论只三种 **候选/已否证/待定档**(禁止「看过」充数),已否证带 `falsify_by`+行号|**未覆盖**=差集逐项「位置＋为何没走＋谁能补」,落「已派发」或「显式 skip＋reason」(派单 `[K]`);进 `ar:coverage/matrix.json`。

**0 命中三要件**:① **作用域写死**本 `target_ref` 与本资产,「本资产无」;禁止推广「产品线无」;② **阳性对照**=同次普查命中异类 >=1(全库 0=普查失败);③ grep 出 0 而只到反编译产物 ->【缺失陈述】;禁止当否证。

### 5. 停止、标记与 `verification_spec`(g4 投影)

三枚(contracts:54,禁止自造互替,派单 `[K]`,处置见 frontmatter):`NEED_RESTORATION`=墙+墙类型 `packing｜encryption｜obfuscation`/`NEED_EXTRACTION`=内层未解出/`NEED_SECOND_MEANS`=缺二次复验手段。
顶层 `Delivery.status` 仅按当前合同枚举填 `complete|partial|blocked`（禁自封 `achieved`）;`stop_reason` 六值=`budget_exhausted｜frontier_stalled｜evidence_unavailable｜out_of_task_scope｜operator_halt｜rework_superseded`；禁止母本状态词(`BLOCKED:*`/`DONE_NO_RCE`)当 `Delivery.status`。

`verification_spec`=**请求规格**(catalog §3.2:177),四必答清单的**单一活形式在技法篇 §5**;须真执行才能定的项一律写「**待运行实例证据**」+移交 `dynamic_prober`,禁止本档自证。

消费方引 contracts §4.5:123 该行**原集合** 禁止扩充;`findings.kind`=`vuln-http-protocol`(连字符,contracts:56 `vuln-<class>`;禁止下划线形态,那是 `expert_id`)。
