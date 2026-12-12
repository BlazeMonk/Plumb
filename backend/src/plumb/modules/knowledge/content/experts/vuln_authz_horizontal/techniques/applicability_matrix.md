---
title: "对象级授权技法适用矩阵（可获取度×实现环境）"
doc_class: "technique"
owner: "vuln_authz_horizontal"
must_read: true
source: {kind: "retro", ref: "contracts §3,§4.1:80-81,91,§4.5:123,136 · catalog §3:102,§3.1:160,§3.2:167,172,177 · AGENTS.md g1–gz · 判例路径与行号见 annex §0–§5", at: "2026-10-18"}
annex: ["applicability_matrix__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  prerequisites:
    - "规程篇 §1–§2 已走完（该行有消费行 `file:line` 与三格值）；校验函数或配置制品可读"
  falsify_by: "接口清单与自 grep 的消费行**零重合**且带阳性对照与写死作用域（规程篇 §4-4）-> 整篇不适用，走「无发现＋覆盖缺口」；或对象引用只落 `SRC4`＋`BND5` 且各给派生行 -> 只剩登记义务；或校验全在加密/加壳体内 -> `blocked`＋`NEED_RESTORATION`＋墙类型三值"
  failure_modes:
    - "把端点级能力门当归属校验（只答「谁能调这个端点」）"
    - "把「标识符语法可控」当「跨属主值可获取」，未答取值路径与组合空间"
    - "抽样判完就报全覆盖，未给「已判/应判」两个数"
    - "拿不到能力型令牌（共享哈希）就判 `已否证`，未记墙"
    - "越权：发请求、重放、自下 `confirmed`、判绕过成立、判跨角色、跑还原工具、下链可行结论"
evidence_required:
  - "sink_row_ref（消费行 `file:line`＋三格值）"
  - "identifier_acquisition（`GET-*` 值＋取值路径行号或组合空间估算）"
  - "env_class（`ENV-*` 值＋校验制品的行/键）"
  - "technique_pick（选中招名＋命中信号＋前置）"
  - "falsify_result（否证招名＋机制＋行号，或「无否证」）"
  - "verification_spec（规程篇 §5 四必答，交 dynamic_prober）"
validity: {as_of: "2026-10-18", review_by: "2027-04-18", target_range: "含请求侧对象引用（路径段/参数/header/二阶值）且资源分属主或分租户的目标；单租户无属主维度资产先天关；纯客户端鉴权出范围"}
---

## 概述

适用:某一行**已定三格**、要判「用哪一招继续定性，或怎么证明某招在本目标不适用」时。不适用:清点顺序与分母(规程篇 §1/§4)、误判信号(踩坑篇)、发请求(`dynamic_prober`)。

## 下一跳

- [调查规程](../methodology/investigation_protocol.md) —— 取三轴值域、覆盖四件、四必答与停止判据时。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 某招给出结论前自查十四族信号时。
- [书架地图](../overview.md) —— 看已落地篇目与读序。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律与申报口径。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

### 1. 两条判别轴(本篇活形式)

`SRC1–SRC6`/`BND1–BND5`/`HOP1–HOP5` 三轴值域=**规程篇 §2**(活形式,本篇;禁止重列)。本篇只增两轴:

- **可获取度 `GET-*`(5 值)**:跨属主标识符**值**从哪来——`GET-self` 攻击者自己会话内可读(自己的 id)|`GET-leak` 另有泄露面可读(含规范化差异路径、导出接口、错误回显)|`GET-enum` 可枚举(顺序整数/低熵键,且返回可区分)|`GET-predict` 可预测(时间戳/非 CSPRNG)|`GET-none` 无静态可见取值路径(强随机、DB 侧生成、能力型哈希)。定不出 -> `待定档`+「待运行实例证据」+移交 `dynamic_prober`,禁止默认 `GET-none`。
- **实现环境 `ENV-*`(5 值)**:归属校验住在哪里,决定**能不能静态判**——`ENV-app-inline` 应用内联源码可读|`ENV-annot-declared` 注解/声明在而分发层不强制(真分母=方法数)|`ENV-external-policy` 校验落在外部制品(反代配置、DB 权限表、ACL 配置文件)|`ENV-encrypted` 校验逻辑在加密/加壳体内(-> `NEED_RESTORATION`)|`ENV-runtime-only` 取决于运行态档位/许可/实例配置(-> 只登记面+移交 `deployment_engineer`)。

### 2. 判别表(七招 · 每招四列)

每点输出 `request_01.burp`=属主本人对照、`request_02.burp`=换同权级对方资源 id/租户键;若同一个 id 顺序变化，逐项写请求序列。聚合与二阶面未建状态时标 `stateful`/`not_request_triggerable`。
| 招 | 适用信号 | 前置 | `falsify_by`(证明本招在此目标不适用) | `failure_modes`(失败长什么样) |
|---|---|---|---|---|
| 一 归属跳定位 | 消费行已定而 `HOP` 未知 | handler 与其调用链源码可读 | 全路径 grep 校验函数名 0 命中 -> 本招不适用,落 `HOP5` 并给「grep 0 命中」证据 | 把日志/审计埋点、参数非空判断当归属校验;只给调用行不给定义行 |
| 二 取值路径反查 | `GET-*` 未定 | 存在另一处输出该标识符的面(列表/导出/详情/错误页) | 标识符只出现在服务端派生链(`SRC4`+`BND5`)且给派生行 -> 无跨属主入口,本招不适用 | 用「id 是整数所以可枚举」代替检索;漏 header/query 双路来源 |
| 三 租户维度对齐 | `BND2` | 同时找到租户声明来源行与租户校验行 | 资产无租户/域维度(`BND1`/`BND3`/`BND4`)-> 不适用 | 只给租户段路径就算对齐;声明来自 header/claim 却未找回校验行 |
| 四 二阶引用回溯 | `SRC5` | 写侧与读侧同库同表可定位 | 该键仅在本次请求内产生与消费、无落库行 -> 不适用 | 只查本次入口就下结论;把「键名相同」当同一列 |
| 五 策略层差集 | 对象级校验在、功能级/角色校验缺(或反之) | 两侧校验都能定位到行 | 两侧同级同域(都属对象级)-> 不适用,无移交 | 自行判 `vuln_authz_vertical`;把两层混报成一条 |
| 六 0 命中否证取形 | 拟写 `已否证` 或 0 命中 | 能给**每对象校验位点的行号集** | 只能说「未见异常」而无位点行号 -> 本招不适用,只能记 `缺失陈述` | 缺阳性对照;缺拒绝态证据;把抽样当全量 |
| 七 批量与聚合面清点 | 存在 batch/alias/导出/聚合查询接口 | 该接口的逐项处理循环可读 | 无批量或聚合面(清单内 0 命中且写明清单出处)-> 不适用 | 只看单条接口就宣称「批量已判」;把 schema/introspection 泄露当本档产出 |

选招即写 `technique_pick`(招名+命中信号+前置);否证某招即写 `falsify_result`(招名+机制+行号),禁止留空当「无否证」。

### 3. gate 可断言形态(供 `exit_gate.items` cite · 注意:标签本档折算)

`check_kind: evidence_ref`(缺件即 fail):
- `HAZ-E1` 每个 `候选` 行必附:消费行 `file:line`+`SRC`/`BND`/`HOP` 三格值+归属校验位点(定义行或「grep 0 命中」)。
- `HAZ-E2` 每个 `候选` 行必附 `identifier_acquisition`:`GET-*` 值+取值路径行号,或**组合空间估算**(键空间 × oracle 可否解耦);无估算而值为 `GET-enum`/`GET-predict` -> fail。
- `HAZ-E3` 每个 `已否证` 行必附 `falsify_by`+行号集(>=2 处位点或 1 处+拒绝态证据)+同次普查的**异类命中计数**。

`check_kind: manual`(人读判定,须逐条写理由):
- `HAZ-MAN-1` 对象同一性:校验键与消费键是否**同一对象标识**(禁止端点级能力位顶替)。
- `HAZ-MAN-2` `ENV-*` 归位是否成立:`ENV-encrypted`/`ENV-runtime-only` 行是否已登记移交与墙类型,禁止就地判否。
- `HAZ-MAN-3` 影响面未越档:交付内;禁止出现「越权 → RCE」链结论、绕过成立、`confirmed`、脚本;三枚 `open_items` 未互替。

### 4. 档边界(禁止越权)

- 枚举消费行、定三格、选招、写 `verification_spec`=`[本]`;**发请求与逐行执行覆盖矩阵**=`dynamic_prober`;**`confirmed`**(须 `machine_observed`+repro;门槛活形式=基座 `lab_repro_banner:34`)与重放=`review_attack_validator`;**绕过裁决**=`bypass_tester` 三态 `bypassed/not_bypassed/control_absent`(§4.1:81);**跨角色与管理功能下放**=`vuln_authz_vertical`;**链组合与「越权 → RCE」**=`chain_analyst`;**脚本固化**=`poc_author`;**接口清单与可达性**=`api_extractor`/`surface_mapper`;**还原/反编译/解包**=`extractor`/`code_restorer`。
- 需二次手段只登记三枚 token(正源 contracts §3,禁止自造、禁止互替;情形映射=规程篇 §7),派单归 `[K]`;冲突标记 `[K]`、仲裁 `conductor`。
