---
title: "出站 sink 清点与覆盖矩阵规程"
doc_class: "methodology"
owner: "vuln_ssrf"
must_read: true
source: {kind: "external", ref: "cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html（检索 2026-10-17，置信度 中；落点 annex §8） · contracts:5,54-56,80-82,123,131 · catalog:65,97,160,166,172,177,178 · taxonomy:7,20,46,219-248 · escalation:86,104-117 · vault Confusion Attacks:1389 · 短名与判例 annex §0", at: "2026-10-17"}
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
    - "workdir 可 grep（ro）＋台账本类行可读；deny-by-default -> 回连、302 跟随、二次解析与发出形态非本档输入"
  stop_conditions:
    - "墙不可读／内层未解出／反编译产物缺复验 -> blocked＋NEED_RESTORATION＋墙类型三值 ／ partial＋NEED_EXTRACTION ／ partial＋NEED_SECOND_MEANS"
    - "可控度、消费点或注册点不可定，或库版本查不到 -> partial＋open_items（禁止按语言缺省推）"
    - "校验面 0 命中 -> control_absent 交 bypass_tester，禁止判绕过成立"
    - "须运行态定 -> partial＋待运行实例证据移交 dynamic_prober；同位置双类照常申报，冲突归 kernel、仲裁归 conductor"
  neighbor_boundary: "vuln_http_protocol=入站解析差异｜vuln_file_access=scheme 落读盘｜vuln_route_bypass=保护声明｜vuln_xxe_xml=外部实体｜vuln_server_injection=CRLF/JNDI/env｜vuln_deserialization=出站响应反序列化｜vuln_crypto_misuse=出站 TLS｜api_extractor=接口可达性｜dynamic_prober/review_attack_validator/bypass_tester=发请求/重放/绕过｜chain_analyst/poc_author=链与脚本｜extractor/code_restorer=还原｜禁止本档=清点/单行合格/覆盖面/协议面/终态"
evidence_required:
  - "sink_row_ref（出站调用行）"
  - "taint_path（含消费点与校验点）"
  - "check_point_ref（校验行）"
  - "protocol_face（库＋版本、scheme 面、redirect）"
  - "verification_spec（四必答）"
  - "coverage_statement（分母/分子/未覆盖＋阳性对照）"
---

## 概述

适用:本档(`vuln_ssrf`,E 类,`本地可写`)做**出站 sink 清点、单行合格、校验四查、覆盖矩阵、protocol 面与交验、终态**。不适用:三轴值域与选招(技法篇)、误判负样本(踩坑篇)、发出观测/重放/绕过/链与脚本/他类 sink。

## 下一跳

- [适用性矩阵](../techniques/applicability_matrix.md) —— A/B/C 三轴值域、选招证伪、档边界归属。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 写结论前自查。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

### 1. 清点与单行合格

申报 `findings.kind=vuln-ssrf`{`sink_row_ref`,`taint_path`,`location`,`verification_spec`}(连字符;正源 contracts §4.5:131,禁止§4.1=A 类表、禁止下划线=`expert_id`)。引用走六类前缀(contracts §1)。每个候选另落共享契约六件套;`point_id`=出站入口+sink+协议面+可控级+校验变体。scheme、库 handler、调度路径或校验层变化即拆点;L4 用 `stateful` 的写入/消费请求序列。

- **分母**见 §3 ①;升级路径枚举交 `chain_analyst`(注意:母本升级路径 `S1`–`S12` 与 stage `S1`–`S16` **同名不同域**)。
- **通式三件**=出站调用行 `file:line`/目标串构造处/发起组件;加码件 §13.1、签名表 §2。
- **源面六类**(禁止只查 HTTP)=HTTP 参数与 body/header 与 cookie/`config_key`/DB 存的值/上传与导入内容/上游响应内容。
- **`taint_path`**=源→存值→消费点→构造→发出,逐跳 `file:line` 必含**消费点与校验点**(可写「grep 0 命中」);禁止只给两端或把源侧取值当「无校验」。可控度按技法篇 §1 **L1–L5**。
- **二阶/惰性四问**(缺任一 -> 待定档;禁止判否)=存值与发出分离否(无消费点 -> 禁止记 sink)/谁触发(须注册或调度点行号;未注册=死代码 ->「本形态不触发」;禁止「无 sink」)/有无再校验/时延与前置 -> §4 ④(annex §7)。
- **口径纪律**=自报口径(禁止「站点数」换「命中行数」)/构造 != 出站(只解析或只比较;禁止计 sink)/计数留痕;禁止悄悄减分母(annex §1)。
- **判不合格**(退回;禁止报候选,§4)=缺目标串构造处/函数名 `Test`·`Verify`·`Check` 代可控度证据/`400 Invalid URL` 当「无 sink」。

### 2. 校验四查(g1)

- **一查 有无、哪种**=allowlist/blocklist/全无,证据=校验行或 `config_key`(禁止「统一拦截」代行号)。**external**:webhook 类只能 blocklist(deny-list 易绕)-> 禁止记「已挡」。
- **二查 校什么对象**=解析后规范值;禁止原始串(**external** 用库的**输出值**比对);域名 allowlist 后 DNS pinning/rebinding 面不关闭(**external**),缓解=A 与 AAAA **全部记录**按 IP 判公网,只查单条 A 不算已挡。
- **三查 在跟随重定向前还是后**=是否**显式关闭** redirect following,合格证据=关闭项 API 名+行号(annex §8.4);禁止「没看到跟随」=缺省即跟随(**external**)。
- **四查 库/函数+出口闸**=指名库与版本;出口闸有配置证据即登记,判不出 ->「**待运行实例证据**」+`dynamic_prober`;blocklist 对上**最小应阻清单**(**external** §8.3)。

### 3. 覆盖矩阵(E 类义务)

E 类「必须附**本类 sink 覆盖矩阵**」=g3「覆盖声明」的工件形态(**折算自**上游 catalog:160);「无发现是合法结论但必须附**覆盖缺口**说明」。义务 **①–⑤**(活形式):① **分母**=A 族命中行 × 12 类+台账未走者。② **每行落 C 判级**,静态不可判 ->「**待运行实例证据**」+`dynamic_prober`。③ **分子**=给结论的行,三种:候选/已否证/待定档,已否证带机制与行号。④ **未覆盖**逐项「位置＋为何没走＋谁能补(`[K]`)」,落「已派发」或「显式 skip＋reason」,进 `ar:coverage/matrix.json`。⑤ **0 命中两件套**=阳性对照(同次普查异类命中 >=1)+作用域写死「本资产无」禁止外推产品线。

**功能面 12 类**(annex §5)=连通性与资源测试/集成回调 webhook・OAuth2・OIDC 发现/证书取回 CRL・OCSP・SCEP/更新与补丁下载/备份远端上传 SCP/代理与出站配置/资源发现与探活/媒体与文档取回/导入订阅 远程仓库・联邦成员/监控与可用性作业/内部服务转发面/云元数据与凭据面。

### 4. protocol 面与交验（g4 活形式）

- **scheme 值域**=`http:`/`https:`/`file:`/`jar:`/`classpath:`/`gopher:`/`dict:`/`ftp:`/`data:`/`phar:`;**非 HTTP 出站**=SSH/SCP、SMTP、LDAP/AD、raw TCP socket、JDBC、UDP。母本 taxonomy:240 四 scheme 折进同一 scheme 面。
- **登记三件**(缺一 -> g1 unmet)=客户端库+版本/handler 与协议分发注册点/redirect・代理・超时显式状态。
- **纪律**=scheme 面**由取回时用的库决定;禁止由输入串决定**;handler 可能**绑定阶段即触发**;有代理时反代常自加 header -> 可达与回显推断须带。**external**:首选「禁止收整条 URL」-> 逐 scheme 判,禁止假定只有 http/https。
- **`verification_spec` 四必答**(g4;合格=能产出 contracts:80 `probe{…}`;annex §14)=① **触发形态**=入口+字段或存储键+载荷骨架 ② **预期差异**逐项写,含错误族四类(连接拒・超时・TLS 失败・DNS 失败)③ **对照**=良性同形+消费点确证被调用 ④ **留给对方定的**->「**待运行实例证据**」+`dynamic_prober`。
- **双类交界**(catalog §3.2:166)=可控**出站目标** -> 本档,可控**入站解析差异** -> `vuln_http_protocol`;同位置双类见 frontmatter,禁止`cross_class_verdict`;详表 §13.2。

### 5. 终态值域（g3 活形式）

三枚 token(contracts:54 禁止互替)=`NEED_RESTORATION`+墙类型三值 `packing｜encryption｜obfuscation`/`NEED_EXTRACTION`/`NEED_SECOND_MEANS`。顶层 `Delivery.status` 仅按当前合同枚举填 `complete|partial|blocked`（禁自封 `achieved`）；`stop_reason` 六值 `budget_exhausted｜frontier_stalled｜evidence_unavailable｜out_of_task_scope｜operator_halt｜rework_superseded`。
