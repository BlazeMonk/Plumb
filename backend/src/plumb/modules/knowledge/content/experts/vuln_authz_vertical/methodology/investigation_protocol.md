---
title: "垂直越权面清点：特权暴露面 × 断言校验位"
doc_class: "methodology"
owner: "vuln_authz_vertical"
must_read: true
source: {kind: "manual", ref: "本项目 contracts/catalog 与历史 annex", at: "2026-10-22"}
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
    - "workdir 可 grep（ro）＋架构模型与接口清单可读＋台账本类行可读"
    - "deny-by-default -> 响应码与状态差分只写进 verification_spec，非本档输入"
  stop_conditions:
    - "墙不可读／特权面在内层未解出／阶梯只在反编译产物无二次复验 -> blocked|partial ＋ 三枚 token（§4）"
    - "角色→权限映射不可读，或同能力 ≥2 套授权实现而归属不明 -> partial＋open_items"
    - "需真发请求才判得了可跨 -> 禁止自证，移交 dynamic_prober"
    - "0 命中且 6 单元复算闭合 -> 报告覆盖 complete、顶层 Delivery.status=complete；存在未闭合单元 -> 报告覆盖 partial + gaps/open_items，顶层 Delivery.status=complete；核心源码不可读 -> blocked"
  neighbor_boundary: "vuln_authz_horizontal=同权级|vuln_route_bypass=没到 handler|auth_auditor=认证会话|vuln_admin_surface=影响链|vuln_object_injection=改角色字段|vuln_business_logic=状态窗口|cred_config_hunter=秘密本体|crypto_misuse=签名与密钥|dynamic_prober=行为验证|review_attack_validator=confirmed|bypass_tester=绕过三态|chain_analyst|poc_author|extractor|code_restorer|kernel|conductor"
evidence_required:
  - "privilege_surface_row（能力＋声明载体＋行号或 config_key）"
  - "role_model_row（阶梯逐档＋集合条数＋提示面外角色二选一）"
  - "assert_site_pairing（期望位与实际位各带行号；缺则「待运行实例证据」＋移交档）"
  - "sink_row_ref 与 taint_path（低权到特权能力逐跳行号，含断言那一跳）"
  - "sink_source_method_outcome"
  - "verification_spec 与 coverage_matrix（§3/§2）"
  - "per_point：point_id、成对请求或非请求触发前置、完整 trigger/chain（§3）"
---

## 概述

适用:本档(`vuln_authz_vertical`,E 类,`sandbox: read-write`,stage `S10`/`S11`)清点**角色/权限提升**面:特权能力从哪暴露、断言在哪一跳被检查、是否可被路径或参数跨掉;产出判定链对照(g1)、位置与污点路径(g2)、覆盖矩阵(g3)、verification_spec(g4)。

## 下一跳

- [Sink→source 方法](sink_source_method.md) —— 反向追溯、非接口面、接口全量口径与顶部结论块。
- [适用性矩阵](../techniques/applicability_matrix.md) —— 取 `EX`/`AS`/`ES` 值域、选招或证伪某招时。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 交付前逐族自查时。
- [书架地图](../overview.md) —— 看已落地格子。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律(`link_pending_init`)。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记、熔断**执行**(权在 `ops_fleet_engineer`)；全清单见基座 gate_semantics §5
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

三轴值域活形式=技法篇 §1,本篇只用坐标;短名↔真名=annex「路径基准」。上游码 `F1`–`F5`/`T1`–`T7`/`E1`–`E8`;禁止复用(各属别域)。

### 1. 清点五步(叙述与载体清单 annex §1)

| 步 | 一条合格的形态 |
|---|---|
| S1 **特权能力面**=低权按设计拿不到的能力 | 能力名+**声明载体**(四载体清单 annex §1)+`file:line` 或 `config_key` |
| S2 **角色权限模型**=阶梯、集合、种子、提示面外角色 | 阶梯逐档(值→角色名→行号)+集合条数+「有无提示面外角色」的二选一 |
| S3 **断言位归属**=断言落在 `AS1`–`AS4` 哪一跳 | 断言点行号+表达式原文+**该跳在此路径是否真跑到**的依据 |
| S4 **判定链对照**=期望位与实际位之差 | 两列各带行号;>=2 套授权实现逐套给归属,给不出即记未定档(annex §5;禁止挑一套代表全部) |
| S5 **定档申报**=三条硬裁决见 §5 | `findings.kind=vuln-authz-vertical`(**连字符**,禁止下划线)+消费方引 contracts:136 原集合(禁止扩充)+矩阵行 |

注意:**载体;禁止假设是注解**:授权判定单位是**装配点**(路由树节点或等价物);注解栈等价物=角色注解**缺失**与"信任上游已设好 context"的放行注解(`taxo:293`)。四载体与"OpenAPI `security` 块;禁止作授权面权威(实测高估 6、低估 3)"原件 annex §1。

注意:**「断言存在」禁止等于「断言生效」**:逐断言点回答"这一跳在此路径跑不跑"——注册顺序可与执行顺序相反、path-scoped gate 只管自己 scope(`aufi:66,106-108`;原件 annex §2);答不出写「**待运行实例证据**」+移交 `dynamic_prober`。

### 2. 覆盖矩阵(g3)

「无发现」是合法结论但必须附**覆盖缺口**说明;E 类必须附**本类 sink 覆盖矩阵**=行 `EX1`–`EX5`(暴露面)× 列 `AS1`–`AS4`(断言位),**20 格逐格给结论**:

| EX＼AS | AS1 边界链 | AS2 注解/装饰器 | AS3 handler 内判定 | AS4 数据层 scope |
|---|---|---|---|---|
| EX1 路由暴露 | 组注册与挂载点 | 方法级角色注解缺失 | 组内显式角色判定 | 查询内嵌 scope |
| EX2 角色模型 | 阶梯注入链的点 | 角色名硬编码比对 | 归一化 getter 或映射 | 角色种子与权限表 |
| EX3 断言主体 | 主体取自哪一跳 | 声明式主体注解 | 主体字段读取行 | 主体→角色查库点 |
| EX4 状态迁移 | 迁移端点所属组 | 迁移方法注解 | 迁移前置条件判定 | 迁移写入的权限字段 |
| EX5 特权下放 | 低权可达的组边界 | 管理面注解齐否 | 管理动作前判定 | 策略与配置表归属列 |

义务①–⑤(**活形式在本节**,技法篇 §3 只指向此处):① **分母**=20 格 ∪ 台账本类行未走者 ∪ S1 能力条数;判「非靶」的行仍计入并单列,禁止悄悄减。② **每格落结论**;静态不可判即「**待运行实例证据**」+移交档名。③ **分子**=走完 S1–S4 并给结论的格,结论只三种:**候选/已否证/待定档**(禁止「看过」充数);已否证带 `falsify_by` 与行号。④ **未覆盖**=差集逐项「位置＋为何没走＋谁能补」,落「已派发」或「显式 skip＋reason」(派发 `[K]`)并进 `ar:coverage/matrix.json`(粒度 annex §6)。⑤ **0 命中两件套**=阳性对照(同一次普查命中异类 >=1)+作用域写死(「本资产无」;禁止外推产品线);禁止把**缺失陈述**当否证(原件 annex §7)。

### 3. `verification_spec`(g4)

合格线=`dynamic_prober` 拿到就能执行、不必回来问(catalog:177)。**点拆分**=能力×入口×角色来源×`ASx`×`ESy`×变体;独立动作、角色、断言位或迁移路径各成一点。HTTP 点给 `request_01.burp`=低权或未授权请求,`request_02.burp`=同方法/路径/请求形状的高权对照;状态/角色迁移用编号序列。非 HTTP 入口按共享契约写 `native|not_request_triggerable` 和完整前置,禁止编造 HTTP 请求。四必答:① 低权与高权主体来源;② 能力名+`EXx×ASy`+断言表达式行;③ 跨/不跨的响应差或状态变更;④ 是否真跨与前置校验掩蔽留 `dynamic_prober`。

### 4. 终止

`NEED_RESTORATION`=墙不可读 -> 墙类型三值 `packing｜encryption｜obfuscation`+受影响特权面/`NEED_EXTRACTION`=特权面在内层未解出/`NEED_SECOND_MEANS`=引还原或反编译产物且无二次复验+手段名。三枚禁止自造、禁止互替(正源 contracts §3),受理档与派单见 `neighbor_boundary`/`[K]`。顶层 `Delivery.status` 仅按当前合同枚举填 `complete|partial|blocked`（禁自封 `achieved`）;`stop_reason` 六值=`budget_exhausted｜frontier_stalled｜evidence_unavailable｜out_of_task_scope｜operator_halt｜rework_superseded`。

### 5. 定档（g2 活形式）

跨角色断言可跨=**本档**;到正确 handler 但同权级或对象归属=`vuln_authz_horizontal`;请求根本没到该 handler(保护声明与路由表错位)=`vuln_route_bypass`(catalog:167)。秘密本体=`cred_config_hunter`、签名算法与密钥强度=`crypto_misuse`:本档只登记其造成的**断言位性质**并移交(annex §8),禁止自判。**同位置双类照常申报**:`[K]` 台账标冲突、`conductor` 按 catalog §3.2 仲裁(catalog:172),禁止因"另一档大概也会报"就不报。
