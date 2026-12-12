---
title: "业务逻辑与竞态技法矩阵"
doc_class: "technique"
owner: "vuln_business_logic"
must_read: true
source: {kind: "external", ref: "external:portswigger.net/web-security/race-conditions 与 /research/smashing-the-state-machine(检索 2026-10-18,置信度 中) · 母本 sink-taxonomy:353-368,557 · auth-bypass:592-606 · 判例 annex §1-§4 · contracts §3,§4.5:123,139 · catalog §3.1:160,§3.2:165,172,177 · AGENTS.md g1-g4,gz", at: "2026-10-18"}
annex: ["applicability_matrix__source_excerpts.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  prerequisites:
    - "规程篇 §1 八族已清点、§2 三问已落证据;源码可 grep(read-only)"
  falsify_by: "八族全 0 命中且附阳性对照与作用域写死 -> 整篇不适用,走「无发现」+覆盖缺口说明;或各族使用点均落 `AT1`/`AT3` 且各给原文行 -> 只剩 §3 登记义务;或墙不可读 -> blocked+NEED_RESTORATION"
  failure_modes:
    - "并行发包数当窗口:并发 worker 只提高单位时间请求数,与碰同一记录无关"
    - "「非原子」当「可利用」:缺触发权或缺同记录碰撞对即无候选"
    - "「窗口极小/需运气」当否证而不给「窗口内无消费方」证据行"
    - "异步 cleanup 未执行(异常传播致跳过)记成竞态,或反过来"
    - "以「用了 ORM」或「单线程运行时」整族否证而无逃生口签名证据"
    - "越权:定并发工具或并发度、自行发请求重放、自下 confirmed、判绕过成立"
evidence_required:
  - "window_form(`WN1`-`WN4`+判定行号)"
  - "atomicity_tier(`AT1`-`AT4`+保障行或 grep 0 命中)"
  - "collision_pair(同记录键+两侧行号)"
  - "technique_pick(招名+命中信号+前置证据)"
  - "verification_spec(规程篇 §5 四必答)"
  - "coverage_matrix_row(§3 行式+未覆盖格谁能补)"
validity: {as_of: "2026-10-18", review_by: "2027-04-18", target_range: "含服务端流程态或共享状态的目标(Web/API/固件内嵌管理面),逐产品不预设;无共享态或全落 AT1/AT3 者本族先天关闭"}
---

## 概述

适用:本档(`vuln_business_logic`,`sandbox: read-write`)在规程篇 §2 三问已落证据后,为某格**选招或证伪某招**——按窗口形态 `WN1`-`WN4` × 原子性保障 `AT1`-`AT4` 定格。不适用:清点与覆盖义务(规程篇 §1/§4),验证与重放(`dynamic_prober`/`review_attack_validator`),越权/绕过判定(`vuln_authz_horizontal`/`vuln_authz_vertical`/`bypass_tester`),全表 §4。

## 下一跳

- [清点规程](../methodology/investigation_protocol.md) —— 八族未清点或三问未走完时(本篇前置);四必答也在那边。
- [误判负样本](../pitfalls/known_misjudgments.md) —— 选招前后按九族自查时。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律与申报口径(起草区豁免)。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

### 1. 两轴值域(`BL1`-`BL8` 与 `TQ1`-`TQ3` 的活形式在规程篇 §1/§2 禁止另立)

**窗口形态四值**(external,annex §2):`WN1` 限超额/TOCTOU——同端点重复调用超一次限额;静态形 = 检查(读)与生效(写)同一 handler 内分两句。`WN2` 多端点同记录——两 endpoint 写同一行或同一载体,**含跳步**(直接命中后置步入口 ≈ 流程跳过/状态回退,annex §2)。`WN3` 单端点并发异值——并发带异值把同一 session/内存对象的两字段串写成不一致终态。`WN4` 延迟生效——限额或一次性标记在**后一跳**(队列/定时器/异步 cleanup)才落。注意:`WN4` 机制原件**未取证**(annex §2 第 6 条)-> 命中即记 `待定档`+「**待运行实例证据**」移交 `dynamic_prober` 并记 `open_items` 缺件,禁止编造。
**原子性四值**(判形态;禁止印象):`AT1` DB 事务包裹读改写——给事务边界两行且内含检查与使用。`AT2` 进程内或行级互斥(`synchronized`/`lock`/`SELECT … FOR UPDATE`)——须证锁覆盖**共享状态**而非本进程局部量;多实例下单进程锁;禁止全局互斥(不可证 -> `待定档`)。`AT3` 条件化原子写——`UPDATE … WHERE 余量>=?` 判受影响行数、唯一索引兜底(其余形态 annex §1);须给条件原文行**与**行数判定行。`AT4` 无保障——先 `SELECT` 判后 `UPDATE`,中间无事务/锁/条件化写 -> 候选。**只有 `AT4` 出候选**;`AT1`-`AT3` 是否证形态,否证须带行号,缺行号仍记 `待定档`。

### 2. 判别表(六招四列)

| 招 | 适用信号 | 前置 | `falsify_by` | `failure_modes` |
|---|---|---|---|---|
| 限超额双花 | `WN1`+`AT4`;检查与生效分两句(`BL1`/`BL4`/`BL5`/`BL6`) | 同记录键可给(键名+两行);使用点窗口内可达 | 生效写是 `AT3` 且有行数判定行;或键不可控(来源行);或消费已不可逆落库 | 只报「无锁」不给碰撞键;「限流件存在」当已覆盖 |
| 多端点同记录 | `WN2`+`AT4`;两 endpoint 写同一行或载体(`BL7`) | 两侧各一行+同一载体名;跳步面另给被跳步骤与后置入口 | 两侧写不同记录(两表或两键);或后置入口自带前置态校验行;或 DDL 单向约束 | 「两接口都改订单」当碰撞而不核是否同一行;跳步写成路由错位 |
| 单端点异值串写 | `WN3`+`AT4`;并发异值写同一对象两字段(`BL5`/`BL3`) | 载体是 session/内存/单例(声明行);两字段写入序可读 | 载体 per-request(构造行);或两字段同一次写入完成;或 `AT2` 锁覆盖该对象 | per-request 当共享态;只给「用了 session」不给两字段行 |
| 延迟落库窗口 | `WN4`;限额或标记在后一跳才落(`BL5`/`BL6`/`BL2`) | 后一跳可定位(队列消费者/定时器/cleanup 行号) | 后一跳与检查同事务提交(`AT1`);或后一跳失败即回滚检查侧(补偿行) | 机制缺件仍下判;异步 cleanup 未执行当延迟竞态 |
| 异常路径不回滚 | `TQ3` 面;`catch`/超时路径无补偿写(`BL2`/`BL7`) | 异常或超时路径可读;迁移行+补偿行(或「grep 补偿 0 命中」) | 成功路径已不可逆落库且失败路径不进迁移(两行);或事务回滚覆盖该段 | `catch` 致 cleanup 跳过记成竞态(互斥,见踩坑篇);只给空 `catch` 不给被跳过的写 |
| 算术与舍入 | `BL8`;浮点或截断、多次累加、分/角/元混算 | 运算式原文行+输入来源行+落库类型 | 全程定点整数且无除法截断(类型声明行);或有 `AT3` 边界校验行;或金额只读展示 | 变量名带 `amount` 就报;`BL1` 超扣与 `BL8` 舍入残差混成一条 |

门槛:适用信号全中且前置齐 -> 候选;前置缺件 -> `待定档`+「**待运行实例证据**」移交 `dynamic_prober`;`falsify_by` 带行号命中 -> `已否证`。

### 3. 逐点请求与拆分(g5 活形式)

请求从实际路由/调度生成;状态点保留编号序列，竞态点写同记录键请求对。独立 `BL`/入口/碰撞对/`WN`/异常或算术残差拆点。

### 4. 行式与 `check_kind` 分型(gate cite 点;g2/g5 活形式)

矩阵义务与分母在规程篇 §4;行式=`族号|WN|AT|结论|证据`,0 命中行仍齐。`evidence_ref` 核:窗口形态与行号、原子性证据、碰撞键与两侧行、sink/taint、完整请求序列;`manual` 核:六招逐招处置、0 命中对照与作用域、无请求/`confirmed`/绕过成立/还原产物、竞态待运行。

### 5. 档边界(禁止越权)

- **并发发包与行为验证** = `dynamic_prober`:本档只写 `verification_spec`(规程篇 §5),禁止定工具或并发度(母本 `:367-368`),禁止自行发请求重放。
- **`confirmed`** = `review_attack_validator`(需 `machine_observed`+repro;静态封顶值见规程篇 §3);**绕过成立与否** = `bypass_tester` 三态,本档只登记控制位与残余控制。
- **跨类定档**(越权/路由错位/认证态跳步)正源规程篇 §6 禁止另抄;`forbidden` 命中处置见踩坑篇 §2。
- **竞态→提权/RCE 链** = `chain_analyst`(母本 `:366`/`:447-448`),本档;禁止出链只登记影响面;**还原/反编译/解包** = `extractor`/`code_restorer`,只登记三枚 `NEED_*`(规程篇 §6),派单 `[K]`。
- 同位置双类与消费方边清单见规程篇 §6。
