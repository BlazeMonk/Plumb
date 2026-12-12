---
title: "反序列化 sink 三层清点与依赖树取证规程"
doc_class: "methodology"
owner: "vuln_deserialization"
must_read: true
source: {kind: "manual", ref: "母本 taxonomy:93-113,547 · pattern-library:92-101,415 · reverse-guide:210,252-262 · coverage-guide:211-214,235 · vault 02-Java 9 篇 · black 3 判例 · targets 5 档（行号全在 annex）· contracts §1,§3,§4.5 · catalog:95,141,160,165,172", at: "2026-10-17"}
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
    - "workdir 可 grep/glob（ro）＋台账本类行可读＋`sca_analyst` 的 `out-{session_id}/supply_chain.csv` 已在交付内"
    - "本档无解包工具 -> 压缩容器内部字节只登记 NEED_EXTRACTION，禁止grep 0 命中当缺席"
  stop_conditions:
    - "墙不可读 -> blocked＋NEED_RESTORATION＋墙类型三值"
    - "压缩容器未解出 -> partial＋NEED_EXTRACTION"
    - "反编译产物缺二次复验 -> partial＋NEED_SECOND_MEANS"
    - "触发面或闸门不可定 -> partial＋open_items；默认态判不出 ->「待运行实例证据」"
    - "0 命中且 7 单元复算闭合 -> 报告覆盖 complete、顶层 Delivery.status=complete；存在未闭合单元 -> 报告覆盖 partial + gaps/open_items，顶层 Delivery.status=complete；核心源码不可读 -> blocked"
  neighbor_boundary: "vuln_object_injection=绑定映射进对象图（属性名→setter，禁止字节流入口）| vuln_code_exec=字符串进解释器（OGNL/SpEL/EL）| vuln_server_injection=LDAP/XPath/CRLF/log/JNDI | vuln_sandbox_runtime=类加载与运行时策略 | 他档动作＝dynamic_prober 验证、review_attack_validator 重放与 confirmed、bypass_tester 绕过三态、chain_analyst 链、poc_author 脚本、extractor/code_restorer 解包还原、sca_analyst 组件版本、kernel 派单终态、conductor 双类仲裁"
evidence_required:
  - "sink_row_ref（file:line＋格号）"
  - "taint_path（触发面→闸门→构造点逐跳 file:line）"
  - "gadget_dep_ref（三源：件名＋版本＋路径）"
  - "coverage_statement（24 格三段＋阳性对照与作用域）"
---

## 概述

适用:本档(`vuln_deserialization`,E 类,`sandbox: read-write`,stage `S10`/`S11`)做**线格式→对象图类 sink 的三层清点、闸门与 gadget 依赖树取证、覆盖矩阵**。不适用:绑定映射、字符串进解释器、发请求与重放、链组合、脚本固化;判例在 annex(不读)。

## 下一跳

- [适用性矩阵](../techniques/applicability_matrix.md) —— 选招或证伪某招时。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 报候选前自查九族。
- [书架地图](../overview.md) —— 看格子。
- [阅读协议](../common/discipline/reading_protocol.md) —— 读法与口径。

## 正文

### 1. 执行方与输入

输入 = 本类 sink 自枚举(ro)+台账本类行+架构模型+可选 env;档特增量 = **线格式入口 sink 行+依赖树**(contracts §4.5)。
`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。
申报 = `findings.kind=vuln-deserialization`(连字符){`sink_row_ref`,`taint_path`,`location`,`verification_spec`}(禁止另立字段表);引用走六类前缀 `ev:/dl:/wo:/ar:/env:/ctl:`(contracts §1)。每个候选另落共享契约六件套;`point_id`=入口+载体格+触发面+gadget 链+变体。不同 gadget 链、不同闸门开关或不同写读路径必须拆点;持久化面用 `stateful`,并给写入与回读两条 `request_*.burp`。同位置双类 -> `[K]` 标冲突、`conductor` 裁(入口类型定档)。

### 2. 三层清点(g1、g2;g2 投影)

签名族与 grep 式见 annex §2;每层 0 命中都进 §3。
**L1 入口层**:监听/bind 点 → 帧与解码器族(`ByteToMessageDecoder` 子类/`*Decoder#decode`/`Framer`+头解析)→ handler 的 `byte[]`/`Stream`/`Object` 形参。禁止只 grep `readObject` 终态 API:解码器族是**基类集合**,漏扫即整族漏(annex §1-N)。
**L2 载体族层**:按 §3 的 24 格逐格扫(母本 §B 三列+折算列)。
**L3 触发面层**:每个命中 sink 判**触发面**(4 值域=技法篇 §1,本篇;禁止重列)。
**每行证据(六项)**:`sink 行 file:line`+`格号`+`触发面值`+`闸门`(有名有行,或「闸门族 grep 0 命中」)+`依赖树`(件名+版本+路径,或三源 0 命中+阳性对照)+`认证前/后`(顺序行号)。缺任一 -> 只能记**待定档**(禁止「看过」充数)。

### 3. 覆盖矩阵(g3)

无发现是合法结论但必须附**覆盖缺口**说明;E 类必须附**本类 sink 覆盖矩阵**=g3「覆盖声明」的工件形态(折算;正源 contracts §4.5、catalog:160)。
**格线 24 格(活形式)**:行=6 运行时(JVM/Java·.NET·PHP·Python·Ruby·Node),列=4 载体族(①原生二进制 ②JSON-like 需可控类型 ③XML/YAML ④线格式协议解码器)。折算:母本 §B **6×3=18 格**,上游自标「—」**4 格**(PHP ②③、Node ①③)-> 母本签名 14;本档 **+1 列×6 行=6 格**(母本无此列,签名与逐格出处 annex §2)-> **24=14+4+6**。
义务 **①–⑤ 活形式在本节**(技法篇 §4 指回):
① **分母** = 24 格命中行+台账本类行未走者;框架自带解码器计入分母、单列「非厂代码」禁止减。
② **每行落触发面 4 值与闸门态 4 级**(值域技法篇 §1);默认态判不出 ->「**待运行实例证据**」+移交 `dynamic_prober`。
③ **分子** = 走完 §2 六项的行;结论三种:**候选/已否证/待定档**;已否证须带机制(`falsify_by`+行号)。
④ **未覆盖** = 差集逐项「位置＋为何没走＋谁能补」(`[K]` 派),落「已派发」或「显式 skip＋reason」进 `ar:coverage/matrix.json`;压缩容器未解出而 grep 0 命中 -> 记**未覆盖** 禁止「已否证」。
⑤ **0 命中两件套**=**阳性对照**(同次普查异类命中 >=1+探针计数)+**作用域写死**「在手这份资产内无」禁止外推产品线。
**缺失陈述;禁止当否证**:外壳未展开/未安装/未检查 ->「证不了」而非「没有」;有效 0=`消费者确证跑过`+`异常文本能到观测面`(annex §4-M/§4-V)。

### 4. gadget 依赖树取证(g1:无依赖树命中=fail;g1 活形式)

**依赖树 = 三源并集**(折算,判例 annex §3-C/§3-K):① 应用 lib/vendor(jar/dll/`WEB-INF/lib`/`site-packages`)② **运行时 BCL/GAC/标准库**(`GAC_MSIL`、安装目录程序集、JDK/PHP 内置类)③ 同机共存组件目录;只扫 ① 漏 ②③-only 链。每源给件名、**版本行**、路径;链前置类逐类核 magic 方法与三项前置(无构造器依赖、无资源字段、属性可伪造),**死档也要盘**(annex §3-K)。
纪律:① 压缩容器内部字节;禁止字面 grep(Deflate 必假 0,pattern-library:415)-> 清单式取证;清单不可得 -> `NEED_EXTRACTION`+该格记未覆盖。② **复现环境自加的依赖;不算命中**:母本三判例复现前都自加 gadget 库(annex §3-D)-> 只看**出厂**树。③ 池边界由**加载面**定(annex §3-K)。④ CVE 号与「历史有链」;禁止当证据;版本已修 -> 换链或降级结论(annex §3-S)。⑤ 无 gadget -> 仍登记**属性篡改面**(母本 §B 链式潜力②)与容器自带触发原语(annex §2-P),后果归 `chain_analyst`。

### 5. status selector(详表 annex §5)
墙不可读 -> 墙类型三值 `packing｜encryption｜obfuscation`+`NEED_RESTORATION`(→ `code_restorer`/`extractor`,派单 `[K]`);压缩容器未解出 -> `NEED_EXTRACTION`(→ `extractor`);反编译产物缺二次复验 -> `NEED_SECOND_MEANS`(手段名);默认态与链前置判不出 -> 「**待运行实例证据**」移交 `dynamic_prober`;0 命中且 7 单元复算闭合 -> 报告覆盖 complete、顶层 `Delivery.status=complete`。
三枚 token `NEED_RESTORATION｜NEED_EXTRACTION｜NEED_SECOND_MEANS` 正源 contracts §3(禁止自造、禁止互替);顶层 `Delivery.status` 仅按当前合同枚举填 `complete|partial|blocked`（禁自封 `achieved`）;`stop_reason` 六值 `budget_exhausted｜frontier_stalled｜evidence_unavailable｜out_of_task_scope｜operator_halt｜rework_superseded`。禁止早收敛(coverage-guide:211-214,235,折算见踩坑篇 ⑧);纯静态 `confidence` 封顶 `med`(catalog:141,本档折算)。
