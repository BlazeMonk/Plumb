---
title: "SQLi 静态研判误判自查：八族信号与正反对照"
doc_class: "pitfall"
owner: "vuln_sqli"
must_read: true
source: {kind: "external", ref: "vault（根见 annex 头路径基准）：black/telaeris-xpressentry/VULN-001-…/01-技术分析全过程.md（annex §1）· black/dlink-dap-1350/VULN-001-…/01-技术分析全过程.md（annex §2；后门口令;禁止抄录只登行号）· 母本：unauth-backend-sink-taxonomy.md:137,150,156-162,166,167 · category-level-fast-stoploss-patterns.md:11,49,92,94,152 · coverage-anti-stagnation-guide.md:90（annex §4）· external 2026-10-17 检索、置信度中：shiflett.org 2006 addslashes 文、baeldung.com/sql/mysql_real_escape_string-injection、bugs.mysql.com/bug.php?id=8378（annex §3）· AGENTS.md 导读段 · 规程篇 §1–§8", at: "2026-10-17"}
annex: ["known_misjudgments__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  misjudge_signals:
    - "整条模板记「已参数化」，标识符槽未单独判"
    - "类型化入参（intval/枚举/DTO 数组）当字符串注入面"
    - "写侧参数化即判无二阶，读侧未查是否拼进 SQL 文本"
    - "凭净化函数名或黑名单存在判净化，无实现定义行"
    - "响应无 SQL 错误即判无注入，差异只列错误回显"
    - "「框架已收敛」缺版本证据或逃生口签名扫描"
    - "覆盖声明只有分子，无分母/未覆盖格；清单条数当有效面"
    - "sink 行是 logger/审计写入 API，不在执行签名表内"
    - "文中出现 confirmed、绕过成立、实测请求、还原产物"
  contrast_ref:
    - "experts/vuln_sqli/methodology/investigation_protocol"
    - "review_attack_validator"
    - "bypass_tester"
    - "extractor"
    - "code_restorer"
---

## 概述

适用:本档(`vuln_sqli`,`sandbox: read-write`)在 stage `S10`/`S11` 报候选、写覆盖声明或判 status 之前的自查负样本;被指「ORM 参数化当拼接」「日志输出当查询执行」「0 命中当否证」时按对应族处置。不适用:他档误判、真发请求与重放的结论、绕过是否成立的裁决。

**自查信号统一见 frontmatter `misjudge_signals` 九条**(1–8 对应 §1 的 ①–⑧,第 9 条对应 §2)。判例原文/payload 实录/长表在 annex(默认不读)。

## 下一跳

- [调查规程](../methodology/investigation_protocol.md) —— ①②③⑤⑦⑧族判据正源(构造点合格线、四问、方言、覆盖矩阵、缺失陈述)。
- [适用性矩阵](../techniques/applicability_matrix.md) —— ①⑦族取 A/B/C 三轴值域与档边界清单时。
- [本库书架地图](../overview.md) —— 看已落地格子。
- [基座阅读协议](../common/discipline/reading_protocol.md) —— 读法与申报口径。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记、熔断**执行**(权在 `ops_fleet_engineer`)；全清单见基座 gate_semantics §5
`[本]` = 只读静态观测＋写 evidence/finding 字段＋申报本类 sink 行；禁止发请求/重放、禁止起环境/改台账、禁止自记终态、禁止跨类判定、禁止写利用脚本。
**本档加严**:禁止执行/解包写盘/跑还原工具/自下 `confirmed`/判绕过成立(§2)。

记号 A=annex 判例(§1 telaeris/§2 dlink/§3 external/§4 母本),P=规程篇。命中即回 P 核,核不过即降级;禁止靠印象维持;引用走六类前缀(正源 contracts §1)。

### 1. 八族误判(gz 活形式;禁止误判 → 合格 → 处置)

| 族 | 对照与处置 |
|---|---|
| ① 占位符与槽型 | 禁止见 `?`/`%s` 报可拼接(假阳,A§1);禁止字面量槽有 `?` 即判整条安全,漏标识符槽与 ORM 逃生口(taxonomy:158,签名全表 A§4)。**四槽分列**(值域正源技法篇 §1,禁止漏 **IN 列表槽**):标识符槽**只有白名单查表算净化**(P§2);IN 列表槽独判十进制整数门(规程篇 annex §11)/DTO 类型门(见 ②);仿真预编译 -> 占位符;禁止等同真 prepare(**external**,A§3) |
| ② 类型化入参 | 禁止整型/枚举槽当字符串槽报候选;反例向:同语句有类型化槽即判整条安全,漏裸字符串槽(A§1)。逐槽标类型与来源;长度 CHECK/整数 PK 挡非整数记「schema 禁」;禁止记「不可注入」(P§4);`[]integer` 塞字符串被 `400` 挡、够不到 SQL(P§5) |
| ③ 二阶漏判 | 禁止写侧参数化即判「无二阶」;禁止`taint_path` 顺到第一处 sink 即收,队列/定时器/另一 handler 未入路径。四问(清单在 P§4)逐问落证据,缺一 -> 待定档;禁止直接判否;读侧那一跳必须补进 `taint_path`(A§1:写侧参数化入队、出队后另一函数裸拼) |
| ④ 改写当净化 | 禁止凭函数**名字**(`filter`/`escape` 类名,判例原文 A§2)或黑名单存在即记「已过滤」(假否证);禁止把解码/归一当无害(A§2 解码器反而放宽)。指名净化函数+**定义行 `file:line`**,或写「grep 净化函数 0 命中」。截断/转义/字符集归一属**改写** 禁止记「不可注入」,连编码态写进 `verification_spec`(**external**,A§3) |
| ⑤ 盲面漏判 | 禁止无回显=无注入;禁止可观测差异只列错误回显一种。差异五项值域=P§5②(只列其一即踩)。异步/队列 sink 的错误**结构上回不到**响应(A§1 零错误而注入成立)-> 写「**待运行实例证据**」+移交 `dynamic_prober`;盲 SQLi 标 CLOSED 前须逐路径给升级穷尽证据;禁止断言(A§4) |
| ⑥ 收敛误判 | 禁止单凭「用了某框架」判收敛;禁止外推到别的轨。**两条并列**:框架级强制点有原文行(如 metaclass 层强制认证)**且**逃生口签名全库零命中(taxonomy:158 逐个扫)。缺版本 ->「待运行实例证据」+移交 `dynamic_prober`/版本待查;判例=**external** A§3 版本阈、A§4「不命中不代表有洞」(**折算**,stoploss:11 原文作「有 RCE」;禁止扩大)、正交轨;禁止推广 |
| ⑦ 覆盖率当命中率 | 禁止未覆盖格静默跳过;禁止「看过」充数;禁止条数当有效面。三段齐(分母/分子/未覆盖)+差集逐项「位置＋为何没走＋谁能补」落「已派发」或「显式 skip＋reason」(`[K]` 派);义务 ①–⑤ 正源=规程篇 §6。**本族只判「有没有把覆盖率当命中率」,禁止自带格子清单**(格子正源=技法篇 §1)。0 命中附阳性对照+作用域写死「本资产无」;禁止推广 |
| ⑧ 日志当执行 | 禁止见 SQL 文本被拼出来就报「查询被执行」(`AGENTS.md` 导读段)。sink 须落在 taxonomy:156 执行签名(**全表以 A§4 为准,表外 != 否证**);无签名 -> 入「已否证」+否证依据(写入侧 `file:line`);禁止入候选;进日志/审计表属**写入**,后果归 `vuln_server_injection` 或链材料交 `chain_analyst` |

### 2. 档边界类误判(越权 = 交付无效)

`forbidden` kernel 代码级强制,命中即结论作废;禁止以「为了闭环」正当化;`g5` 核第一条。

- **自己发请求验证**:信号=出现 HTTP 码/响应体/请求日志而 TaskPack 未给 lab。-> `forbidden`: `network_request`/`execute_in_target`/`self_replay_request`;证明只写进 `verification_spec` 交 `dynamic_prober`,重放归 `review_attack_validator`。
- **自己下 `confirmed`**:信号=用「已确认/可利用」而证据无 `machine_observed`+复现包引用。-> `confidence` 三值 `low｜med｜high`(contracts:56),纯静态封顶 `med`(catalog:141,本档折算);catalog §5.2(禁止P5 不可改)-> 禁止推翻 `machine_observed`、禁止与 `review_falsifier` 对判。
- **自己跑还原/反编译工具**:信号=引用本档产出的解包物/反编译产物。-> 归 `extractor`/`code_restorer`;只登记三枚 token(值域与情形映射=P§7,正源 contracts §3 禁止自造),派单归 `[K]`。
- **把绕过写成结论**:信号=出现「绕过成立」「绕过了 WAF/黑名单/认证」。-> 裁决归 `bypass_tester`(catalog §5.3:自证成立亦须 `review_attack_validator` 重放);本档只登记控制位与残余控制,走 `ctl:`/`verification_spec`;禁止出结论。

未按方法/入口/B槽/净化差异/二阶写入路径拆点=g6 unmet。无发现是合法结论,但必须附**覆盖缺口**说明(⑦族)。「已否证」/「待定档」=P§6 结论类;禁止当 status;`status` 五值正源 contracts §3(禁止母本状态词,详表 P§7)。
