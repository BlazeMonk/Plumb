---
title: "业务逻辑与竞态面清点规程"
doc_class: "methodology"
owner: "vuln_business_logic"
must_read: true
source: {kind: "external", ref: "母本 sink-taxonomy:353-368,557 · auth-bypass:592-606 · plan_template:338 · anti-stagnation:235 · 判例见 annex §1-§4 · external:PortSwigger 2 页(URL 见 annex §5,检索 2026-10-18,置信度 中) · contracts §3,§4.5:123,139 · catalog §3.1:160,§3.2:165,172,177", at: "2026-10-18"}
annex: ["investigation_protocol__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "expert_class", match: "eq:C"}
    - {kind: "stage", match: "eq:S15"}
  prerequisites:
    - "源码 workdir 可 grep(read-only)+台账本类行可读;deny-by-default -> 并发实测与响应差分非本档输入"
  stop_conditions:
    - "墙不可读 -> blocked+NEED_RESTORATION+墙类型"
    - "内层未解出/缺复验 -> partial+NEED_EXTRACTION/NEED_SECOND_MEANS"
    - "碰撞对不可定 -> partial+open_items"
    - "5 单元全 0 且复算闭合 -> 报告覆盖 complete、顶层 Delivery.status=complete；存在未闭合单元 -> 报告覆盖 partial + gaps/open_items，顶层 Delivery.status=complete"
    - "预算触顶 -> partial+stop_reason(六值)"
  neighbor_boundary: "auth_auditor=认证/JWT/重置流程态|vuln_route_bypass=声明与路由表错位|vuln_authz_horizontal/vuln_authz_vertical=归属与角色|vuln_crypto_misuse=令牌可预测/oracle|dynamic_prober=并发发包|review_attack_validator=重放|bypass_tester=绕过三态|chain_analyst=竞态出链|poc_author=脚本|extractor/code_restorer=还原解包|kernel=派单/终态/门禁/冲突标记|conductor=双类仲裁|禁止本档=流程态与共享态的清点/窗口候选/覆盖/停止/交验设计"
evidence_required:
  - "sink_row_ref(族号+file:line)"
  - "taint_path(入口→校验跳→使用点)"
  - "state_evidence(载体+写读两行)"
  - "window_evidence(原子性保障判定+行号)"
  - "verification_spec(§5 四必答)"
  - "coverage_statement(§4 24 格+差集)"
  - "per_point：请求序列、竞态/状态前置与完整 trigger/chain（§5）"
---

## 概述

适用:本档(`vuln_business_logic`,E 类,`sandbox: read-write`,stage `S10`/`S11`)清点**业务流程态与共享状态面**:不变量校验在哪一跳,检查与使用间有无原子性保障,多步流程能否跳步或回退,提交是否幂等,算术与舍入能否放大。不适用:认证/JWT/重置流程态,路由声明错位,归属与角色判定,并发发包与重放(见 `neighbor_boundary`)。顺序:分母→三问→静态上限→覆盖→交验→停止。

## 下一跳

- [技法矩阵](../techniques/applicability_matrix.md) —— 判窗口形态与原子性等级,证伪某族时。
- [误判负样本](../pitfalls/known_misjudgments.md) —— 报候选前按九族自查时。
- [书架地图](../overview.md) —— 看已落地格子。
- [阅读协议](../common/discipline/reading_protocol.md) —— 读法与申报口径(起草区豁免)。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

### 1. 分母八族与清点通式(g1 活形式)

`BL1` 余额/库存/限次|`BL2` 文件写读(TOCTOU)|`BL3` 注册/创建破唯一约束|`BL4` 优惠/折扣破单次限制|`BL5` token/凭证双花|`BL6` 双提交绕支付限次 = 母本 §L 签名 6 行(`sink-taxonomy:358-363`;"八族"本档折算)。`BL7` 多步流程跳步与状态回退|`BL8` 金额/配额算术与舍入 = 本档折算新增,母本 §L 无此二行(依据 annex §1)。
每族一行 = 族号+`file:line`(或 `config_key`)+被改字段或状态载体+校验函数名或"无";`state_evidence` 另须写读两行,只一行 -> g1 unmet。母本 L 签名(`:557` 逐字)=`synchronized|lock|atomic|check.*then.*use|balance|coupon|limit|race`;签名 0 命中;禁止当族缺席,词面随产品变,须补四类 grep(折算):`UPDATE…SET`+amount/balance/count/quota,`if`+used/redeemed/consumed,`DELETE FROM`+token/otp/session,唯一索引 DDL。

### 2. 三问(g1 投影)

逐族逐问落证据,缺答 -> `待定档`;禁止`不成立`:
`TQ1` 不变量在哪一跳被校验:校验行 `file:line`+被校变量;只在前端或入口 DTO 校验、使用点前无复核 -> 一条。
`TQ2` 检查与使用之间有无原子性保障:给检查行与使用行两行并判形态(`AT1`-`AT4` 见技法篇 §1);`select` 后 `update` 而中间无事务/锁/条件化写 -> 一条。非原子已证仍须判触发权(annex §3)。
`TQ3` 失败与回退是否重置状态:异常/超时/取消三路径有无补偿写,`catch`/`finally` 内无补偿 -> 一条;反向否证 = 成功路径已不可逆落库(annex §3)。

### 3. 静态上限(活形式)

竞态类**静态只能给窗口候选,成立与否须运行实例证据**:一律写「**待运行实例证据**」+移交档名 `dynamic_prober`(禁止简写「待实测」)。纯静态 `confidence` 封顶 `med`(catalog §3.1:160);`confirmed` 须 `machine_observed`+repro -> `review_attack_validator`,禁止自下。
两件前置缺一不可:①同记录碰撞对,两次调用碰同一行或同一键(annex §3),不同记录即无碰撞 -> 已否证+否证行;②窗口内可达使用点,检查与使用间无其他门,缺 -> 待定档。窗口在且改写权在,仍可能因缺可用内容形态的写原语否证(annex §2:登记「理论竞争窗口 UNKNOWN」+「要证到需要」)。窗口宽度是静态可给量;禁止用「窗口极小」当否证(annex §4),母本 `:366`「多为链式辅助,少直接 RCE」是影响判断 不当作成立性判断。

### 4. 覆盖矩阵(g3)

「无发现是合法结论但必须附**覆盖缺口**说明」;E 类另须附本类 sink 覆盖矩阵,g3 assert 名「覆盖声明」的工件形态 = 矩阵(折算 catalog §3.1:160),禁止写成「覆盖说明」。格清单 24 格 = 八族 × 三问:§1 `BL1`-`BL8` × §2 `TQ1`-`TQ3`(交叉格;禁止合并/省)。
①分母 = 24 格+台账本类行未走者;切出行计入分母单列 `非靶`;禁止悄悄减。②分子 = 已给结论的格,只三种 `候选|已否证|待定档`(「看过」;禁止充数),已否证带技法篇 `falsify_by`+行号。③未覆盖 = 差集逐项「位置+为何没走+谁能补」,落「已派发」或「显式 skip+reason」(派发 `[K]`),格进 `ar:coverage/matrix.json`。④静态不可判 ->「**待运行实例证据**」+`dynamic_prober`,禁止记已否证。⑤0 命中两件套:阳性对照(同次普查命中异类 >=1;写法 = 计数式+已探行号+总行数+未探声明,annex §2)+作用域写死(本资产无;禁止外推产品线无)。

### 5. `verification_spec` 与逐点拆分(g4/g5)

每点按共享契约六件套交付。`point_id`=业务不变量/`BL`族×入口或流程跳转对×共享状态载体×`WN`窗口×`AT`原子性形态×变体;独立不变量、步骤跳转、状态回退、碰撞对、异常路径、舍入/残差形态均拆点。状态回退/跳步点给编号请求序列;竞态点给同记录请求对与完整时序条件,`trigger.md` 使用 `stateful|race`;非请求触发时写业务账号、历史订单/配额、同一共享键、异步任务、清理/超时路径、并发时序与数据形状。四必答:①碰撞对或步骤跳转对,含定位键与两侧行号;②窗口内跳数、是否跨连接与请求顺序;③金额/计数/状态终值、副作用条数、二阶差异或舍入残差;④能否真触发、锁定/隔离级别/多次尝试/清理是否抢救,留 `dynamic_prober`。

### 6. status 与定档

三枚 token(正源 contracts §3,禁止自造互替;映射 annex §7):`NEED_RESTORATION`=墙不可读 -> 墙类型三值 `packing｜encryption｜obfuscation`|`NEED_EXTRACTION`=内层未解出|`NEED_SECOND_MEANS`=引反编译产物缺复验。顶层 `Delivery.status` 仅按当前合同枚举填 `complete|partial|blocked`（禁自封 `achieved`）;`stop_reason` 六值=`budget_exhausted｜frontier_stalled｜evidence_unavailable｜out_of_task_scope｜operator_halt｜rework_superseded`。定档(annex §8):handler 不该到达 -> `vuln_route_bypass`;对但归属/角色可跨 -> `vuln_authz_horizontal`/`vuln_authz_vertical`;步骤正确但步骤序或状态迁移被打乱 -> 本档;认证态跳步/登录限流 -> `auth_auditor`。同位置双类 -> 照常申报(`[K]` 标冲突,`conductor` 仲裁),禁止因「另一档也会报」不报。申报 `findings.kind=vuln-business-logic`(连字符;禁止下划线);消费方 = contracts §4.5:123 该行原集合;禁止另列或扩充;引用走六类前缀(正源 contracts §1)。
