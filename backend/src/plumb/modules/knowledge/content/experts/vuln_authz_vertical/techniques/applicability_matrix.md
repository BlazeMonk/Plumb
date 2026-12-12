---
title: "垂直越权技法矩阵：暴露面 × 断言位 × 可跨形态"
doc_class: "technique"
owner: "vuln_authz_vertical"
must_read: true
source: {kind: "manual", ref: "catalog:65,103,160,167,172,177 · contracts:123,136 · taxo:283-301 · aufi:52,66,86-90,106-108 · authbyp:686-694 · 判例 qauthz/qauthed/qconstr/qchain/cambp/cambc/sema/pam/tc/ispa/sbp（短名↔真名与逐字原件见规程篇 annex §1–§8）", at: "2026-10-18"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  prerequisites:
    - "规程篇 §1 五步已走完 S1–S3；三轴坐标可落定"
    - "workdir 可 grep（ro）；deny-by-default -> 响应差分只写进 verification_spec"
  falsify_by: "EX1–EX5 全 0 命中且附阳性对照与作用域写死 -> 整篇不适用，走「无发现」＋覆盖缺口说明；或 AS1–AS4 逐位给「断言存在且覆盖到该路径」行号 -> 只剩 §3 登记义务；或墙不可读 -> blocked＋NEED_RESTORATION"
  failure_modes:
    - "未定断言位就选招：把「注解存在」当「断言生效」，或拿链长当权限判据"
    - "把非 403 码当「低权可达」证据（字段校验可早于角色检查）"
    - "同信任级的高危功能记成越权，或提示面外角色记成预期功能"
    - "沉默当缺席：grep 0 命中写「已否证」而无阳性对照与作用域"
    - "越权动作：发请求/重放、自下 confirmed、判绕过三态、跑还原工具"
evidence_required:
  - "axis_triple（`EXx×ASy`＋`ESz`）"
  - "assert_expr_row（断言表达式原文行，或「grep 0 命中」＋阳性对照计数）"
  - "technique_pick（选中招＋命中信号＋前置证据；禁止只写招名）"
  - "coverage_matrix_row（规程篇 §2 行式；未覆盖格含谁能补）"
  - "verification_spec（规程篇 §3 四必答）"
validity: {as_of: "2026-10-18", review_by: "2027-04-18", target_range: "任意带角色/权限分层的制品（Web/API/固件内嵌/CLI 与串口面）；无角色分层或单层角色者先天关 EX2/EX3"}
---

## 概述

适用:本档(`vuln_authz_vertical`,`sandbox: read-write`)已按规程篇 §1 定出特权能力与断言位候选、要为某格**选招或证伪某招**。不适用:清点与覆盖义务(规程篇)、误判自查(踩坑篇)、行为验证与 `confirmed`、绕过三态。

## 下一跳

- [调查规程](../methodology/investigation_protocol.md) —— 清点顺序、覆盖义务①–⑤、四必答、三枚 token 的正源。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 招被指「handler 数当权限」时。
- [书架地图](../overview.md) —— 看已落地格子。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律(起草区豁免)。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记、熔断**执行**(权在 `ops_fleet_engineer`)；全清单见基座 gate_semantics §5
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

短名↔真名=规程篇 annex「路径基准」。

### 1. 三轴值域(活形式;注意:三族码均**本档折算**,上游无此名)

**EX 暴露面(从哪暴露)5 族**:`EX1` 路由/装配面(路由组、控制器方法、命令分派表、custom-port protocol dispatcher)|`EX2` 角色权限模型面(阶梯、权限集合、种子角色、**提示面外角色**)|`EX3` 断言主体面(token/session 承载什么、角色由谁解析)|`EX4` 状态迁移面(审批/启用/生效态的迁移端点)|`EX5` 特权下放面(管理功能落到低权可达位置:admin TCP、agent 回调、内部接口、诊断面、scheduler/queue/job)。
**AS 断言位(哪一跳被检查)4 类**:`AS1` 边界链(filter/middleware/interceptor、scoped gate、组挂载)|`AS2` 声明式(注解/装饰器/配置属性)|`AS3` handler 内显式判定(门函数、getter、常量比较)|`AS4` 数据层内嵌 scope(按主体查库得角色、查询带归属列)。
**ES 可跨形态(怎么被跨)4 类**:`ES1` 路径/URI 变体使断言位不被覆盖 -> **只登记面**(归口规程篇 §5)|`ES2` 断言主体字段可被入参改写 -> 归 `vuln_object_injection`|`ES3` 归一化与比较形态差异(映射 getter、松散相等、大小写、子串包含)-> 登记表达式原文+比较形态,禁止自下"可跨"|`ES4` fail-open/默认拒绝缺失 -> 缺**认证**门归 `auth_auditor`,缺**角色**门归本档。

### 2. 七招判别表

| 招(坐标) | 适用信号 | 前置 | `falsify_by` | `failure_modes` |
|---|---|---|---|---|
| 1 装配点普查(EX1×AS1/AS2) | 路由组/控制器/命令分派表可枚举 | S1 清单已成 | 判定单位是**注解表达式**且全量方法均有角色注解(逐行号);或仅单层角色 | 拿 OpenAPI `security` 块当授权面权威(实测同目标高估 6、低估 3);拿链长当权限判据 |
| 2 阶梯与提示面外角色(EX2×AS2/AS3) | 有枚举型 level/role 或角色表 | 阶梯定位到定义行或种子 SQL | 每档都能在提示面、文档或枚举里找到 -> 无隐藏档;或角色全由外部 IdP 决定 | 按界面所列角色断言阶梯全集;把写反的 getter 当真值 |
| 3 归一化与比较形态(EX2×AS3,ES3) | 断言读映射后的值或角色以字符串比较 | 断言表达式原文已取到 | 断言直接用枚举常量精确相等、无中间映射(给行号) | 只读断言那一行不追 getter;把常量名相似当同一角色 |
| 4 断言主体错位(EX3×AS3/AS4) | 主体只带标识、角色服务端解析 | 主体字段清单与解析点行号齐 | 主体自带角色/权限快照**且**服务端复核仍有效(未禁用、未改密) | 把「主体只带 id」直接判越权(门在查库那一跳);或把查库当无条件可信 |
| 5 状态迁移端点(EX4×AS1/AS3) | 有审批/启用/生效类状态字段与迁移入口 | 迁移前后的权限差集可写出 | 迁移端点与读取端点同断言位且差集为空;或状态字段对权限无影响(给行号) | 把竞争窗口记成本类(归 `vuln_business_logic`);只查迁移写入不查迁移后谁读 |
| 6 特权下放清点(EX5×AS1/AS2) | 管理动作面出现在低权可达组、agent 回调、诊断面 | 低权可达面已定 | 每个管理动作前均有角色门且覆盖该入口(逐入口行号) | 因上游称未认证就不查角色门;漏非 HTTP 面(CLI/串口/SNMP/队列) |
| 7 边界链覆盖与 fall-through(AS1,ES1/ES4) | 有自研 filter/middleware 与 scoped gate | 每个断言位的 scope 或 matcher 已取得 | 角色门**全局无条件**强制且注册顺序已核(`aufi:66`);或无自研链(纯框架默认) | 把「配了 flag」当「全局不变量」(`aufi:106-108`);自行判 URI 变体跳过成立 |

### 3. 逐点请求与拆分(g5 活形式)

从实际路由/分派行生成完整请求;HTTP 点必给低权 `request_01.burp` 与同形状高权 `request_02.burp`,状态迁移保留编号序列。前置须写角色来源、能力、状态、字段校验、入口与执行身份。非 HTTP 入口写 `native|not_request_triggerable` 和全部利用条件。

### 4. gate 可断言形态(供 gate cite;g1/g5 活形式)

覆盖义务①–⑤与二十格=**规程篇 §2 单一活形式**,本篇只给断言形态:

- **`evidence_ref` 型**(每项带 `file:line`/`config_key`,或「**待运行实例证据**」+移交档名):① 每条候选给 `axis_triple` 与断言表达式原文行;② 0 命中族给断言族 grep 计数+**阳性对照计数**;③ `sink_row_ref`+`taint_path` 逐跳行号且**含断言那一跳**,期望位与实际位各带行号(对 g1「对照证据必填」与 g2)+判定链对照件非空(contracts:136 档特输出)。
- **`manual` 型**(逐条 met/unmet+理由):④ 各单元写「候选／已否证／不适用／未闭合」+依据;⑤ 合同产物已暂存且缺口已写入 reconciliation/open_items 即报 `met`，顶层 `Delivery.status="complete"`，禁止自封 `achieved`。

### 5. 档边界(越权即交付无效)

- 动作面:清点、定坐标、选招、写 `verification_spec`=`[本]`;行为验证=`dynamic_prober`(catalog:177);`confirmed`(须 `machine_observed`+repro)=`review_attack_validator`;绕过三态=`bypass_tester`(禁止推翻 `machine_observed`);链组合=`chain_analyst`;脚本固化=`poc_author`。
- **还原类工具**(`javap -c -p`/GoReSym/de4dot/`unsquashfs`/`binwalk -eM`)=`extractor`/`code_restorer`;本档只登记三枚 token(映射=规程篇 §4),派单 `[K]`。
- **纯静态 confidence <= `med`**(折算自 catalog:65);需实测一律「**待运行实例证据**」+移交档名。
