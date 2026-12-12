---
title: "垂直越权静态研判误判自查"
doc_class: "pitfall"
owner: "vuln_authz_vertical"
must_read: true
source: {kind: "manual", ref: "本项目 contracts/catalog/KB 与历史 annex", at: "2026-10-22"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  misjudge_signals:
    - "证据由 `(n handlers)`/链长/档位数推出有无权限检查，无断言点行号"
    - "候选理由是低权打它回 400/404/415/500，非 403 码当可达证据"
    - "候选的低权主体其实同级管理员，或提示面外档位被写成设计如此"
    - "证据是注解或 flag 的存在行，无「该路径上这一跳真跑到」的依据"
    - "多个接口、特权动作、角色来源、断言位或 ES 变体合并在同一个点档案；低权请求缺少同形状高权对照"
    - "候选前置写着需已知某密钥或配置值，却仍记为断言缺失"
    - "结论「无角色门」只有 grep 计数、无阳性对照与作用域，或目标 stripped"
    - "同批已判「越权=是、RCE=否」而矩阵格记 0 命中；或自行接影响链"
    - "覆盖声明只有分子无分母；「已复查结论不变」而无新信息；「已否证」当终局"
    - "文中出现 confirmed、绕过成立、实测请求或重放、还原与反编译产物"
    - "浅回溯、非接口面遗漏、或存在 gap 仍声明 complete"
  contrast_ref:
    - "experts/vuln_authz_vertical/methodology/investigation_protocol"
    - "experts/vuln_authz_vertical/techniques/applicability_matrix"
    - "vuln_authz_horizontal"
    - "vuln_route_bypass"
    - "auth_auditor"
    - "vuln_admin_surface"
    - "review_attack_validator"
    - "bypass_tester"
    - "retro_adversary"
---

## 概述

适用:本档(`vuln_authz_vertical`,`sandbox: read-write`)报候选、写覆盖声明或判 status **之前**的自查负样本;被指「handler 数当权限判据」「非 403 当低权可达」「同信任级当越权」时按对应族处置。不适用:他档误判、真发请求与重放的结论、绕过是否成立的裁决。

**自查信号=frontmatter `misjudge_signals` 十一条**(`TR0` 为点拆分族,1–8 对应 `TR1`–`TR8`,第 9、10 条对应 §2)。判例逐字原件在规程篇 annex(默认不读)。

## 下一跳

- [调查规程](../methodology/investigation_protocol.md) —— `TR1`–`TR8` 的判据正源(五步、二十格与义务①–⑤、四必答、三枚 token)。
- [适用性矩阵](../techniques/applicability_matrix.md) —— 取 `EX`/`AS`/`ES` 值域与七招的 `falsify_by` 时。
- [书架地图](../overview.md) —— 看已落地格子。
- [阅读协议](../common/discipline/reading_protocol.md) —— 读法与申报口径(起草区豁免)。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记、熔断**执行**(权在 `ops_fleet_engineer`)；全清单见基座 gate_semantics §5
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

记号:**TR**=本档误判族号(注意:本档折算);`annex §n`=规程篇 annex 原件;`P§n`=规程篇节。命中即回 `P` 或技法篇核,核不过即降级。引用走六类前缀 `ev:/dl:/wo:/ar:/env:/ctl:`(正源 contracts §1)。

### 1. 八族误判(gz 活形式)

| 族 | 怎么知道正踩在里面 → 合格形态 |
|---|---|
| `TR1` 链长当权限 | 证据句形如「`(8 handlers)` -> 无权限检查」,或矩阵格只有档位数无断言点行号。权限判据只能是**断言点行号+表达式原文**,否则「**待运行实例证据**」→ `dynamic_prober`。档位;禁止等价"已认证":同档实测 >=4 套授权实现,一条 WS 匿名 `101` 而另一条 `401`(`qauthed:17,41`、`qconstr:92-94`;annex §4) |
| `TR2` 错误码当可达 | 候选理由写「低权打它回 `400`/`404`/`415` -> 可达」或预期差异只列状态码。非 `403` 码一律;禁止作"低权可达"证据(**字段校验可早于角色检查**);判可达须用**通过全部前置校验**的请求体+同族对照(`qconstr:89-91`;实测反例 annex §4) |
| `TR3` 信任级错位 | 候选的"低权角色"与目标能力同属一级,或阶梯有提示面外档位却被写成设计如此。越权=**跨越信任级**;否证两半都要写:"同信任级->不跨越"的依据 **+** "低权侧未证明可达"的缺口(`ispa:82-85`)。反向:**提示面外角色;禁止套 by-design**(`cambc:108,128`、`sbp:83`;annex §3、§8);两读法并存 -> 只写 `open_items` 待定档,禁止自行择一裁已否证 |
| `TR0` 独立点合并 | 一个档案同时解释多个入口/特权动作/角色来源/断言位/ES 变体,或只给低权请求无高权对照。拆点=g5;共享六件套每点各交一宗,状态迁移保留完整请求序列。 |
| `TR4` 存在当生效 | 证据是注解、flag 或 spec `security` 块的**存在行**,无"这一跳真跑到"的依据。三问:注册顺序(执行顺序可为注册逆序,`aufi:66`)、scope 归属(scoped gate 只管自己 scope ->「anonymous disabled」非全局不变量,`aufi:106-108`)、载体权威性(spec `security` 块 **禁止作授权面权威**,`qauthz:16`);答不出写「**待运行实例证据**」→ `dynamic_prober` |
| `TR5` 前置秘密与首登改密 | 需未知密钥却记断言缺失；或把“校验旧口令+首登强制改密”匿名流程当未授权接管 | 需未知密钥 -> 否证/移交凭据或密码学专家；合规首登改密非未授权，下游高权按 `admin/user` 记 `auth_rce` |
| `TR6` 缺失陈述当否证 | 结论"无角色门/无阶梯"只有 grep 计数 0、**无阳性对照与作用域**,或目标 stripped/加壳。0 命中两件套=`P§2` 义务⑤(`presc:189,383,391`);stripped 上符号 grep 天生受限 -> **缺失陈述**而非否证(`presc:390,198`);处置=三枚 token(`P§4`)或「**待运行实例证据**」→ `dynamic_prober` |
| `TR7` 越权与后果混记 | 同批已判「越权=是、后果=否」而矩阵格记 0 命中;或产出自行接「→ 命令执行链成立」。表式**分列**(端点/类型/越权/RCE,判例 `pam:151,187-195`;annex §7)。**"越权成立、后果不重"是合法结论**,禁止因后果不重就记 0 命中;接链归 `vuln_admin_surface`/`chain_analyst`(catalog:108)。注意:「非 RCE 供披露」;禁止是合法闭环态:升级穷尽前;禁止结掉候选(`covguide:90`) |
| `TR8` 覆盖率当命中率 | 覆盖声明只有分子无分母与差集;或「已复查、结论不变」而无新信息(新参数/新断言位/新链);或「看过」算已否证。三段齐(分母三源/分子/差集)=`P§2` 义务①–④ 单一活形式(差集写法与「已派发/skip」处置亦在彼处)。注意:**「已否证」;禁止是终局**:`retro_adversary` 义务=「**T 类**判负 100% 复核、**其余抽查**」,裁决权高于本档(catalog §5.2,禁止P5 不可改)-> 可被推翻重开 |
| `TR9` 浅回溯 | 停 facade/类计数；漏非接口；有 gap 仍 complete。→ sink_source_method 记终态；有 gap 得 partial。 |

### 2. 档边界类误判(越权=交付无效)

`forbidden` 由 kernel 代码级强制(`AGENTS:11`),命中即结论作废,禁止以"为了闭环"正当化。

- **自己发请求或重放**:信号=产出出现 HTTP 码、响应体或请求日志而 TaskPack 未给 lab。-> `forbidden` 三项 `network_request`/`execute_in_target`/`self_replay_request`;证明只写进 `verification_spec` 交 `dynamic_prober`,重放交 `review_attack_validator`。
- **自己下 `confirmed`**:信号=用"已确认/可利用"而证据无 `machine_observed`+repro 引用。-> 纯静态 confidence 封顶 `med`(catalog:65);禁止推翻 `machine_observed`、禁止与 `review_falsifier` 对判(优先级链;禁止P5 不可改)。
- **自己判绕过成立**:信号=出现"绕过成立"字样。-> 三态 `bypassed/not_bypassed/control_absent` 归 `bypass_tester`;本档只登记 `ES1`/`ES3` 面走 `ctl:`。
- **自己跑还原或反编译工具**:信号=引用本档产出的解包或反编译产物。-> 归 `extractor`/`code_restorer`;只登记三枚 token(`P§4`,禁止自造互替),派单 `[K]`。
- **自行下跨类裁决压单**:信号=产出写"这条归 X 档所以不报"。-> 同位置双类**照常申报**(`[K]` 标冲突、`conductor` 按 catalog §3.2 仲裁,catalog:172);三条硬裁决(`P§5`)只用于定档,禁止压单。

「无发现」是合法结论但必须附**覆盖缺口**说明,其活形式=`P§2`。「候选／已否证／待定档」=矩阵结论三值,禁止当 `Delivery.status`(值域正源 contracts §3,`P§4`)。
