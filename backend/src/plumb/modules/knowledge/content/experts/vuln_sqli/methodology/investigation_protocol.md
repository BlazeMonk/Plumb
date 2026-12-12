---
title: "SQL/NoSQL sink 清点、构造点、方言与交验规程"
doc_class: "methodology"
owner: "vuln_sqli"
must_read: true
source: {kind: "manual", ref: "contracts §1,§3,§4.1:80,82,§4.5:123,130,137,139 · catalog §3:96,§3.1:80,§3.2:165,172,177,§3.3:1,§5.2 · AGENTS.md g1–g5 · sink-taxonomy:148,156-162,166 · 判例见 annex §1–§12", at: "2026-10-17"}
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
    - "源码 workdir 可 grep（ro）、台账本类行可读；deny-by-default -> 错误回显与真执行结果非本档输入"
  stop_conditions:
    - "墙不可读 -> blocked＋NEED_RESTORATION＋墙类型三值"
    - "内层未解出 -> partial＋NEED_EXTRACTION"
    - "反编译产物缺复验 -> partial＋NEED_SECOND_MEANS"
    - "污点源不可定或构造点无原文行 -> partial＋open_items"
    - "方言五形态全缺 -> partial＋「待运行实例证据」移交 dynamic_prober"
    - "需真执行才能定 -> 禁止自证，写进 verification_spec 移交"
    - "0 命中且 6 单元复算闭合 -> 报告覆盖 complete、顶层 Delivery.status=complete；存在未闭合单元 -> 报告覆盖 partial + gaps/open_items，顶层 Delivery.status=complete；核心源码不可读 -> blocked"
  neighbor_boundary: "vuln_code_exec=字符串进解释器|vuln_deserialization=线格式字节|vuln_object_injection=绑定映射进对象图|vuln_server_injection=非 SQL 解释器|vuln_business_logic=状态机/共享状态|dynamic_prober=行为验证|review_attack_validator=重放|chain_analyst=跨类链|poc_author=脚本|kernel=派单/台账/终态/门禁/冲突标记|conductor=双类仲裁|禁止本档=清点、回溯、覆盖、停止、构造点、方言、交验设计"
evidence_required:
  - "sink_row_ref（file:line 或 config_key）"
  - "taint_path（源→净化→构造点逐跳行号）"
  - "construction_point（拼接原文行＋净化对照）"
  - "dialect_evidence（§3 五形态）"
  - "verification_spec（§5 四必答）"
  - "coverage_statement（§6）"
---

## 概述

适用:本档(`vuln_sqli`,E 类,`sandbox: read-write`)在源码目录做**数据库注入类 sink 清点、覆盖声明、污点回溯**,并判构造点合格线(g2)、方言(g3)、交验设计(g5)。不适用:交验重放、链组合、脚本固化、他类 sink 清点(见 `neighbor_boundary`)。

八节=清点→构造点→方言→回溯→交验→覆盖→停止→定档(§1–§8)。

## 下一跳

- [适用性矩阵](../techniques/applicability_matrix.md) —— 选招或证伪某招时。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 交付前自查八族信号时。
- [书架地图](../overview.md) —— 看已落地格子。
- [阅读协议](../common/discipline/reading_protocol.md) —— 读法与申报口径。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记、熔断**执行**(权在 `ops_fleet_engineer`)；全清单见基座 gate_semantics §5
`[本]` = 只读静态观测＋写 evidence/finding 字段＋申报本类 sink 行；禁止发请求/重放、禁止起环境/改台账、禁止自记终态、禁止跨类判定、禁止写利用脚本。

### 1. 清点(g1)

A 轴 5 族值域与「DB 危险功能只登记」条=技法篇 §1,折算式=母本签名表 **7−2−1+1**(annex §8-A)。每族一行证据,通式=**构造点原文行 `file:line`+被拼变量或键来源+该行净化函数名或「无」**;加码:ORM 与动态 EXEC 须**调用行+构造处**两行,模板/配置类须给 `config_key`(annex §8)。纪律:**口径自报**,「含占位符的模板数」;禁止换「全部 SQL 语句行数」(34 vs 110,annex §2)。申报=`findings.kind=vuln-sqli`(连字符)+contracts §4.5:123 原集合(禁止另立),kernel 去重(catalog §3.3:1),引用走六类前缀(正源 contracts §1)。

### 2. 构造点(g2 投影)

合格四件:① 拼接/构造**原文行**含被拼变量名+`file:line`;② **无参数化占位符**(摆同族参数化行对照);③ **净化对照**=指名净化函数+定义行,或「grep 净化函数 0 命中」;④ **四槽分列判**(值域技法篇 §1),标识符槽**只有白名单查表算净化**(转义/值参数化无效,annex §6、§11)。不合格=踩坑篇 `misjudge_signals`。

### 3. 方言(g3)

必须判:DB 危险功能与批量查询语法**逐方言不同**(嵌入式 Firebird 判出后四链一次全否,annex §10)。形态五种,**任一即可**、须给 `file:line`/`config_key`:**驱动依赖**|**连接串**(禁止抄其中口令)|**ORM 配置**|**错误回显**|**批量查询语法**;细则 annex §12A。判不出 -> 禁止猜:写「**待运行实例证据**」+移交 `dynamic_prober`,交前四种静态证据缺失清单。

### 4. 回溯与二次注入

源面六类逐类问(禁止只查 HTTP):HTTP 参数/header/cookie/body、路径变量、上传文件名、**数据库二阶值**、消息队列、配置。`taint_path` 粒度=逐跳 `file:line` **且必含净化那一跳**(源 → 净化函数或「grep 0 命中」→ 构造点),净化须落在 **SQL 层那一行**。**四问**(写读分离逐问答,缺一 -> 待定档;禁止判否):① 写侧原文是否参数化;② 毒化列(表/列/类型/DB 级约束);③ 读侧 `= ?` 还是拼进 SQL;④ **编码/截断差异**——写侧「成功」是否等于进入可查询态(annex §1、§4)。

### 5. `verification_spec`(g5)

按 `common/contract/vuln_per_point_audit.md` 六件套交付。`point_id`=接口行或入口函数+方法路径+source/sink+变体序;一个 B 槽变体即拆点。二阶注入用 `stateful`+写入/回读两条请求;队列、定时器或进程内入口写 `not_request_triggerable|native` 并补足利用条件。Request 形态(catalog §3.2:177);合格=能让 `dynamic_prober` 产出 contracts §4.1:80 的 `probe{…}`,写不清「请求长什么样」「看什么差异」即不合格。四必答(本档折算:上游只给「行为验证设计」):① **输入形态**=入口(`api_extractor` 行或本 sink 入口)+字段/构造点+载荷分型三型(字面量/标识符/IN 列表槽型,样例 annex §12B、理由 annex §11);注意:禁止覆盖 **WHERE 片段槽**(技法篇 annex §1.2)。② **预期差异**:错误族文本/行数·CL 差分/结果集形状/时间差/带外产物。③ **对照**=良性同形输入+**消费者确证跑过**。④ **留给对方定的**(须真执行者写「待运行实例证据」→ `dynamic_prober`):是否真拼进 SQL 文本/驱动是否允许多语句。

### 6. 覆盖矩阵(g4 活形式)

「无发现」是合法结论但必须附**覆盖缺口**说明。①–⑤ 活形式:① **分母**=A 族 × B 槽命中行(技法篇 §1)+台账本类行未走者;切出行计入分母、单列「非靶」;禁止悄悄减。② **每行落 C 判级**,静态不可判 ->「待运行实例证据」→ `dynamic_prober`。③ **分子**=走完回溯并给结论的行,结论只三种:**候选/已否证/待定档**(禁止「看过」充数),已否证带 `falsify_by`+行号。④ **未覆盖**=差集逐项「位置＋为何没走＋谁能补」,落「已派发」或「显式 skip+reason」,未走格进 `ar:coverage/matrix.json`。⑤ **0 命中两件套**:阳性对照(同次普查命中异类 >=1)+作用域写死「本资产无」;禁止外推产品线;**缺「消费者确证跑过」+「错误文本到观测面」的 0=缺失陈述;禁止当否证引**(annex §5)。

### 7. status selector

三枚 token(正源 contracts §3,禁止自造互替;映射=frontmatter,派单 `[K]`,详表 annex §9):`NEED_RESTORATION`=墙不可读 -> 墙类型三值 `packing｜encryption｜obfuscation`+受影响构造面(→`code_restorer`/`extractor`)/`NEED_EXTRACTION`=内层未解出(→`extractor`)/`NEED_SECOND_MEANS`=引反编译产物+「二次复验未做」+手段名。顶层 `Delivery.status` 仅按当前合同枚举填 `complete|partial|blocked`（禁自封 `achieved`）;`stop_reason` 六值=`budget_exhausted｜frontier_stalled｜evidence_unavailable｜out_of_task_scope｜operator_halt｜rework_superseded`。

### 8. 定档与双类

跨类按入口类型定档(frontmatter `neighbor_boundary`;catalog §3.2:165,172、contracts §4.5:137,139)。注意:母本 `ldap_search`/`xpath` 与 SQLi 同表(taxonomy:148,160-161)-> 禁止清点;NoSQL `$where` 执行 JS -> catalog §3:96 明列 NoSQL **留本档**,JS 后果只作链材料。**同位置双类** -> 照常申报(`[K]` 标冲突、`conductor` 按 catalog §3.2 仲裁),禁止因「另一档大概也会报」就不报。`retro_adversary`=「**T 类**判负 100% 复核、**其余抽查**」(catalog §3.1:80)优先级高于本档(「已否证」可被推翻)。
