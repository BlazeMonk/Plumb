---
title: "SQLi 技法适用矩阵（sink 形态 × 上下文 × 回显）"
doc_class: "technique"
owner: "vuln_sqli"
must_read: true
source: {kind: "external", ref: "portswigger 5 页：sql-injection 主页＋blind/lab/cheat-sheet（检索 2026-10-17、置信度 中；全 URL 见 annex §1）· 母本 taxonomy:156-167 · collation-encoding-bypass:17,29-64,72,117 · hesk sqli-audit:56,104-190 · acumatica targetA:147-180 · catalog:65,96,104,160 · contracts §4.1:81,82,83,§4.5:123", at: "2026-10-17"}
annex: ["applicability_matrix__payload_forms.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  prerequisites:
    - "workdir 可 grep（read-only）＋台账本类行可读；规程篇已走完清点回溯"
  falsify_by: "A 族 5 类全 0 命中且附阳性对照 -> 整篇不适用，走「无发现」＋覆盖缺口说明；或 B 轴 4 槽被占位符/白名单全覆盖（逐槽给行号）-> 只剩 §3 登记义务；或墙不可读 -> blocked＋NEED_RESTORATION"
  failure_modes:
    - "C 级未判就选招：把「没报错/响应一样」当「没注入」，或用「无差分」掩盖「未到 handler」"
    - "槽型看错：标识符槽送字面量载荷 -> Parser Error 被前置掩盖；「未见占位符」当可注入"
    - "越权：发请求/重放、自封 confirmed、对绕过出三态、跑还原工具"
evidence_required:
  - "sink_row_ref（A 族＋B 槽双标，file:line 或 config_key）"
  - "echo_tier（C 判级；静态不可判写「待运行实例证据」＋移交档名）"
  - "technique_pick（选中招＋命中信号＋前置证据）"
  - "coverage_matrix_row（§3 行式；未覆盖格含谁能补）"
  - "verification_spec（四必答，交 dynamic_prober）"
validity: {as_of: "2026-10-17", review_by: "2027-04-17", target_range: "任意含 DB 访问面的目标（Web/API/固件内嵌），逐方言不预设；进程内引擎带外格先天关"}
---

## 概述

适用:本档(`vuln_sqli`,`sandbox: read-write`)已有构造点与净化对照、要为某格**选招或证伪某招**(stage `S10`/`S11`)。不适用:清点回溯与方言判定(规程篇)、行为验证(`dynamic_prober`)、`confirmed` 重放(`review_attack_validator`)、绕过三态(`bypass_tester`)、链组合(`chain_analyst`)、脚本固化(`poc_author`)。本篇按 A×B×C 定格选招。

## 下一跳

- [调查规程](../methodology/investigation_protocol.md) —— 还没清点 sink、没走完回溯与二次注入四问时(本篇前置)。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 被指「ORM 参数化当拼接」「0 命中当否证」时。
- [书架地图](../overview.md) —— 看已落地格子。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律与申报口径(起草区 `link_pending_init` 豁免)。

## 正文

### 1. 三轴值域(g2 活形式;先 C 后 B;annex §3)

**A sink 形态 5 族**:**拼接/格式化、ORM raw/动态查询、存储过程/动态 EXEC、NoSQL 查询对象、模板/配置内片段**。DB 危险功能;禁止属 5 族(只登记;禁止作判据,组合归 `chain_analyst`,contracts §4.1:82)。
**B 语句上下文 4 槽**:字面量槽、标识符槽(表名/列名/ORDER BY)、IN 列表槽、WHERE 片段槽=占位符**没覆盖**那段;片段槽容纳完整布尔式、标识符槽只能裸标识符探名、IN 列表槽常见十进制整数门(annex §1.9)。
**C 回显可用性 4 级**:in-band(结果集或错误串可见)/差分(响应随真假变)/无差分(错误被吞)/异步(响应与查询解耦)。判不出 ->「待运行实例证据」→ `dynamic_prober`,禁止默认「差分」。
**in-band 落点=回显型**(external,载荷 annex §1.1):前置=结果或错误串到观测面;证伪=错误族被统一异常吞;失败=无错误当无注入。

### 2. 判别表(C 轴阶梯与载荷属 **external**:PortSwigger,检索 2026-10-17、置信度 中,URL annex §1;LDAP/XPath 归 `vuln_server_injection`)

**逐点选招**:每个 `out-{session_id}/points/<point_id>/` 只绑定该点的 A/B/C 结果与一个主技法;同点可列替代技法。`request.burp` 必须按 B 槽构造,不可给通用探测模板;B 槽变化即拆新点。
| 招 | 适用信号 | 前置 | `falsify_by` 证不适用 | `failure_modes` 失败长相 |
|---|---|---|---|---|
| 布尔盲注 | C=差分|B=片段或字面量槽 | 有随真假变的输出位(码/CL/文案/形状),不被缓存污染 | 良性同形双发差分!=0(噪声>=信号)|输出位由前置校验定(未到 SQL) | 「响应相同」当否证而无双发对照 |
| 时延盲注 | C=无差分且**查询同步** | 响应等查询完成|方言有延时原语|超时>阈值 | 查询异步 -> 先天不适用|方言无该原语(未判方言;禁止下结论)|超时截断(须配置证) | 只发一条载荷 -> 分不清「生效」与「本来慢」|抖动当命中 |
| 带外(OAST) | C=异步(前三格全 0) | 有 DNS/HTTP 出口且方言有外带原语|lab 有 collector | 引擎进程内无网络栈 -> CLOSED|无外带原语|无 collector ->「待运行实例证据」→ `dynamic_prober` | 未先证 collector 可达就当不可注入|一次命中当 `confirmed` |
| 二次注入 | A 任意但**写读分离**|B=读侧标识符/片段槽 | 写读两路径已定位|规程篇 §4 四问齐 | 写侧全参数化**且**读侧全 `= ?`|毒化列受 schema 约束(整数 PK/CHECK)-> 毒值不可落盘 | 「写侧参数化」当全链路安全(门在读侧)|「写入成功」当「进入可查询态」 |
| 存储过程与堆叠 | A=动态 EXEC|B=字面量槽可闭合 | 动态串含可控片段|驱动允许**多语句** | 平台不支持堆叠(须方言证据)|槽只收十进制整数 | `EXEC sp_x @p=?` 当动态 EXEC|危险功能「存在」当链可行(归 `chain_analyst`) |
| ORM 与预编译绕过面 | A=ORM raw/动态查询|B=**标识符与片段槽** | `text()`/`.raw()` 类拼接排序|或标识符用户可控 | 经 typed 表达式树+引号加倍转义|标识符由元数据查表 | 「没看到 `?`/`@p0`」当可注入|标识符槽转义当有效净化 |
| 字符集/排序规则(截断|折叠) | A 任意含**全参数化路径**,作用在**比较层** 禁止语法层 | 宽字节 = 多字节字符集+转义不知情|折叠 = accent-insensitive collation+身份/唯一键|截断 = 列长或转型 | 已声明 utf8/单字节+charset-aware 转义(缺一即死)|collation 属 `_bin`/`_cs`/`CI_AS`|已有应用层复核 | 只看 collation 名不实测(只登记 -> 移交 `dynamic_prober`)|LIKE 通配符与逃逸当同一格 |
| JSON 与批量参数路径 | A=NoSQL 对象/模板|入口 JSON/XML/数组|B=键名与列表槽 | 键名或数组元素可控(`op`/`field`/`value`)|或 XML/JSON 转义进 SQL 前被解码 | DTO 强类型(`[]integer`)-> 字符串元素反序列化就 400|数组逐个 `intval`/regex 白名单 | 只测强类型 DTO 通路就宣布 JSON 面关闭|多维数组当一个值 |

### 3. 覆盖矩阵(g4 投影)

**等价关系(全档写死)**:g4 assert 名是「覆盖声明」(`contracts §4.5:123`、`catalog:160`),其**工件形态**=本类 sink 覆盖矩阵 -> E 类义务「必须附**本类 sink 覆盖矩阵**」**折算自**上游「覆盖声明」(旧引不实 annex §4);禁止写成「覆盖说明」。
矩阵=行(A×B 命中行)×列(C 判级+结论三值),行式照 annex §2;禁止自跑动态否证;**缺一=g4 unmet**;义务 **①–⑤ 单一活形式在规程篇 §6**(含分母)。
`check_kind` 分型(供 gate cite):`evidence_ref`=`evidence_required` 五项各带行号/`config_key` 或「待运行实例证据」+移交档名;`manual`=g1–g5 逐条 met/unmet+理由、0 命中带阳性对照与作用域。

### 4. 档边界(禁止越权)

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记、熔断**执行**(权在 `ops_fleet_engineer`)；全清单见基座 gate_semantics §5
`[本]` = 只读静态观测＋写 evidence/finding 字段＋申报本类 sink 行；禁止发请求/重放、禁止起环境/改台账、禁止自记终态、禁止跨类判定、禁止写利用脚本。

- 枚举/定位/选招/`verification_spec`=`[本]`;**发请求验证**=`dynamic_prober`;**`confirmed`**(须 `machine_observed`+repro)与绕过复核重放=`review_attack_validator`;**绕过裁决**=`bypass_tester` 三态 `bypassed/not_bypassed/control_absent`(contracts §4.1:81,禁止自证 catalog §5.3);本档只登记绕过**面**,禁止推翻 `machine_observed`。
- **还原类工具**(`javap -c -p`/GoReSym/de4dot/`unsquashfs`/`binwalk -eM`)=`extractor`/`code_restorer`;本档只登记 `open_items` 三枚 token(详表规程篇 §7),派单归 `[K]`。
- **纯静态 confidence <= `med`**(catalog §3:65);需实测一律「待运行实例证据」+移交档名。
