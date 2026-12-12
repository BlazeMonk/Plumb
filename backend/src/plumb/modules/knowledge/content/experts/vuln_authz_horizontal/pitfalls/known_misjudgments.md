---
title: "水平越权研判误判自查：十四族信号与对照"
doc_class: "pitfall"
owner: "vuln_authz_horizontal"
must_read: true
source: {kind: "vault", ref: "OB/black/{pacsone-rainbowfish,royal-server,adrem-netcrunch,smartbear-collaborator,seeq-server,intersystems-iris,speco-ip-audio-firmware} · SW/{manageengine-pam360,cloudpanel,axis-camera-station,interworx,2n-access-commander} · catalog §3:102,§3.2:167 · contracts §4.1:91", at: "2026-10-18"}
annex: ["known_misjudgments__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  misjudge_signals:
    - "证据里只有「某函数检查了权限」，没有「该校验读到本次请求的对象属主」"
    - "结论依赖攻击者是某角色/组成员，而该成员资格是自己造的"
    - "对照身份有一侧匿名，仍记本档 `候选`"
    - "前置已假定持有对方标识符，却无取值路径与组合空间"
    - "证据是 URL 规范化或路由映射错位，仍记归属判定失败"
    - "交付出现「越权 → RCE」一类升级句而无链证据"
    - "出现 `confirmed`／`bypassed`／实测请求，或纯静态给出高于 `med` 的置信"
    - "注解在而分发层不强制时，判了部分方法就报全覆盖，无「已判/应判」两数"
    - "写 0 命中而无每对象校验位点行号集，或无同次普查的异类命中计数"
    - "拿不到能力型令牌就写 `已否证`，未记墙与移交"
    - "沿用上游「未认证端点->越权＝是」的定档"
    - "未使用 materials index 指向的 accepted interface CSV，而是硬编码历史/非权威路径"
    - "仅按路径括号或接口名归类对象面，未解析 body/DTO/批量集合中的对象引用"
    - "同一 heuristic 控制行号区间被套用给大量行，没有对象同一性与拒绝态"
    - "矩阵行数等于分母，但未提交 B-M 身份差集、重复/越界/未解析行"
    - "reverse_trace 缺失或只给正向链"
    - "证据列是 xml 注释或 API 文档原文，而代码里那个校验位未测"
    - "多接口、对象类型、标识来源或批量面被合并成一点，属主对照缺同构请求"
    - "加密墙记成 `NEED_EXTRACTION`，或反编译产物记成 `NEED_RESTORATION`"
    - "大量行复用同一条泛化 unresolved_reason，却没有真实读取方法与具体阻断位置，以 static_unknown/unknown 掩盖未分析"
    - "无路径参数、接口命名、要求登录或管理员角色就被当作 BND4/not_applicable，未检查 body/DTO/服务端派生标识/下游对象消费"
    - "把同一 filter/注解/控制区间复用到大量接口成员，却没有成员匹配条件、键来源、例外和逐行身份映射"
  contrast_ref:
    - "experts/vuln_authz_horizontal/methodology/investigation_protocol"
    - "experts/vuln_authz_horizontal/techniques/applicability_matrix"
    - "vuln_authz_vertical"
    - "vuln_route_bypass"
    - "auth_auditor"
    - "review_attack_validator"
---

## 概述

适用:给出**任一结论前**(尤其写 `已否证`、0 命中、`候选`、影响句与 `open_items` 时)逐条自查。不适用:清点顺序、三轴值域、覆盖四件的活形式(规程篇 §2/§4)、招的适用与证伪(技法篇 §2)。每族给「**怎么知道自己正踩在里面**」的信号+正反对照+处置;判例=annex。

## 下一跳

- [调查规程](../methodology/investigation_protocol.md) —— 取三轴值域、校验跳四件、覆盖四件与停止判据时。
- [适用性矩阵](../techniques/applicability_matrix.md) —— 取 `GET-*`/`ENV-*` 值域与 gate 标签时。
- [书架地图](../overview.md) —— 看已落地篇目与读序。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律与申报口径。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

### 1. 十四族误判(`HZ1`–`HZ14`,注意:码本档折算;gz 活形式)

| 族 | 禁止误判与**可观察信号** | 合格对照 | 处置 |
|---|---|---|---|
| `HZ1` 端点门当归属 | 交付里引用了某个权限函数,但**通篇没有「该校验读的键＝本次消费的对象标识」那一句**;或校验参数表里只有用户名/角色名 | 给到「按对象标识查属主」的行号;或明写「校验键＝用户名，对象属主**未判**」(annex §1) | 降级 `待定档`,补规程篇 §3②③ |
| `HZ2` 设计角色当越权 | 前置句是「攻击者是低权限用户」,而该角色的成员资格**是研究者自己加的**(循环发现) | 引产品自带的角色/组语义原文(常量与其注释),判「设计预期」(annex §2) | 撤回或改档;残余问题按执行身份/其它类重立 |
| `HZ3` 未认证当水平越权 | 两个对照身份有一侧**匿名**;或直接沿用上游「未认证端点->越权＝是」的列 | 门在不在先判:不在认证门后 -> `auth_auditor`/未授权面(cat §3:102「authN ⋔ 归此」,annex §3) | 本档只登记该行**消费面**并标归属 |
| `HZ4` 前置偷渡标识符 | 攻击步骤的第一步就是「拿到对方 sid/id」,而该步**没有取值路径行号,也没有键空间估算** | 三件齐:取值路径(泄露/枚举/自造行号)+键空间×oracle 可否解耦+隐含前置(annex §4) | 结论降级为条件性;写进 `verification_spec`② |
| `HZ5` 到达错 handler 当判定可跨 | 证据是路径规范化、双斜杠、后缀/矩阵参数、映射错位 | cat§3.2:167:到达错 handler -> `vuln_route_bypass`;到达正确 handler 而判定可跨才是 authz(annex §5) | 移交并照报双类,`[K]` 标冲突 |
| `HZ6` 升级影响 | 出现「越权读 -> RCE」「跨租户读任意主机文件」这类**跨类结论**,而无链证据 | 影响与本类分离:上游记法「禁止不计 RCE（读不是 RCE）」「越权 ≠ RCE」(annex §6) | 删升级句;链交 `chain_analyst` |
| `HZ7` 可控度当可利用度 | 出现 `confirmed`/`bypassed`,或纯静态给出高于 `med` 的置信,或有实测请求/响应体 | 合格记法=「注意：静态定档 · 禁止动态未验」;`confirmed` 只由 `machine_observed`+repro 解锁(contracts §4.1:91,annex §7) | 改 `候选`+置信 <= `med`,交 `review_attack_validator` |
| `HZ8` 抽样当全覆盖 | 注解在而分发层不强制时,只判了若干方法就写「已覆盖」,且**没有「已判/应判」两个数**;或对 600 行套用同一 heuristic 控制区间,未证明对象同一性/拒绝态;或未解析 body/DTO/批量面 | 真分母=materials index 的真实接口身份集;两个数、B-M 差集、body 未解析行和反向链都进覆盖矩阵,超出预算走 `partial`+`stop_reason`(annex §8) | 补真实基线、对象绑定、校验跳、拒绝态与无占位 `reverse_trace`;`ENV-annot-declared` 归位 |
| `HZ9` 0 命中当否证 | 写「未发现 IDOR」而**无每对象校验位点行号集**、或**无异类命中计数**、或把「本资产无」写成产品线 | 三件:位点行号集(>=2 处或 1 处+拒绝态)+同次普查异类命中计数(可复算)+作用域写死;外推被「已扫面占比」封顶(annex §9) | 改记 `缺失陈述`,补覆盖缺口 |
| `HZ10` 文档声明当代码事实 | 证据列写的是 xml 注释、API 文档或 README 原文,而代码里那个校验位**未测**(上游原文自带「未测」「列为未竟项」) | 合格记法=「**未证**」+「未测该位是否强校验」+列为未竟项(annex §10) | 禁止记 `已否证`;改 `待定档` |
| `HZ11` 三枚 token 互替 | 加密/加壳墙记成 `NEED_EXTRACTION`;引反编译产物记成 `NEED_RESTORATION`;或自造第四枚 | 按情形映射(正源 contracts §3,annex §11):墙不可读->`NEED_RESTORATION`+墙类型三值|内层未解出->`NEED_EXTRACTION`|以反编译产物为证->`NEED_SECOND_MEANS` | 改对 token;派单归 `[K]` |
| `HZ12` 以 unknown 掩盖未分析 | 大量行使用同一归属未解析理由；没有方法实现读取证据和具体停止位置 | 已读位置、确认链路、停止位置、缺失事实和下一步静态补证；未闭环时写 `audit_state=gap, analysis_state=not_analyzed`，只有证据充分才写 `static_unknown` | 退回 `audit_state=gap, analysis_state=not_analyzed`；保留 baseline identity，扣除已分析/闭合计数；禁止只换文案后申报完成 |
| `HZ13` 以不适用掩盖归属控制 | 依据「没有 id 参数」「仅管理员可访问」「没有 owner 字段」直接填 `BND4`/`not_applicable` | 检查 body、DTO、服务端派生标识、租户/组/项目范围、批量对象与下游消费；确无本类边界才排除；控制有效则按 `refuted` 举证 | 补对象面提取与下游证据；不能排除则继续分析或登记未分析缺口 |
| `HZ14` 共享证据越界外推 | 数百行引用同一 filter/注解/控制区间，却没有成员注册关系、匹配条件、键来源、例外与逐行身份映射 | 组证据证明等价成员：共同调用链、控制范围、对象/键来源、拒绝行为与例外；成员条件不同必须拆组 | 仅保留已证明等价的成员；其余拆组继续分析或登记 `audit_state=gap, analysis_state=not_analyzed`；证据可复用，分析责任不可省略 |

未拆点或缺同构属主对照=g5 unmet。

### 2. 档边界类误判(越权=交付无效)

**归属映射的活形式=技法篇 §4**;本节只给「怎么知道自己正踩在里面」的信号与处置,禁止另立第二套映射。

- **自己跑还原/反编译/解包**:信号=引用本档产出的解包物或反编译产物。-> 归 `extractor`/`code_restorer`;本档只登记 `NEED_RESTORATION`+墙类型三值 `packing｜encryption｜obfuscation`(能力型令牌算法不可还原=`encryption`,annex §8-A)。
- **发请求或自行重放**:信号=交付内出现请求/响应体、状态码实测。-> 归 `dynamic_prober`;本档只交 `verification_spec`(规程篇 §5 四必答)。
- **自下 `confirmed` 或判绕过成立**:-> `review_attack_validator`(`machine_observed`+repro)/`bypass_tester` 三态 `bypassed/not_bypassed/control_absent`;本档;禁止推翻 `machine_observed`。
- **判跨角色/管理功能下放**:信号=属主维度写成角色名(`admin`/开发者角色/站点级→节点级)。-> `vuln_authz_vertical`;对象级与功能级**同位置缺其一**时按差集分列申报(技法篇招五)。
- **判认证缺陷**:信号=证据是登录、会话铸造、签名/凭据校验、密码重置链。-> `auth_auditor`。
- **下链可行结论或固化脚本**:-> `chain_analyst`/`poc_author`。
- **自记终态、改台账、派单**:全部 `[K]`;三枚 `open_items` token 禁止自造、禁止互替(正源 contracts §3)。`retro_adversary` 是「**T 类**判负 100% 复核、**其余抽查**」(cat§3.1)-> 本档「已否证」可被推翻,禁止当终局。
