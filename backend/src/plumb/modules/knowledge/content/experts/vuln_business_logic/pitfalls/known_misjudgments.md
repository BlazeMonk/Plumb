---
title: "业务逻辑与竞态九族误判自查"
doc_class: "pitfall"
owner: "vuln_business_logic"
must_read: true
source: {kind: "external", ref: "本项目 vault/母本/catalog 与历史 annex", at: "2026-10-22"}
annex: ["known_misjudgments__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  misjudge_signals:
    - "`MS1` 交付出现并发数/worker 数/每秒请求数而无同一记录定位键"
    - "多个不变量、流程跳转、共享状态、窗口/原子性形态或算术/异常路径合并成一个点档案；请求序列缺前置或后置动作"
    - "`MS2` 判据只有「非原子/无锁/未加事务」而无触发权判定"
    - "`MS3` 否证理由出现「窗口极小/极窄/需运气/难命中」"
    - "`MS4` 同一条既写竞态又写 cleanup 未执行,或异常传播致跳过记成 TOCTOU"
    - "`MS5` 否证句以框架或运行时名开头而无签名扫描计数"
    - "`MS6` 覆盖声明只有分子无分母,或用「看过 N 处」充 24 格,或 0 命中缺阳性对照"
    - "`MS7` 清点只用母本 8 个签名,全 0 即宣布八族缺席"
    - "`MS8` 用「少直接 RCE」「不是 RCE」「影响低」删候选或记 0 命中"
    - "`MS9` 交付出现 HTTP 码/响应体、confirmed、绕过成立、并发工具名+并发度、还原产物引用"
  contrast_ref:
    - "experts/vuln_business_logic/methodology/investigation_protocol"
    - "experts/vuln_business_logic/techniques/applicability_matrix"
    - "dynamic_prober"
    - "review_attack_validator"
    - "auth_auditor"
    - "chain_analyst"
---

## 概述

适用:本档(`vuln_business_logic`,`sandbox: read-write`,stage `S10`/`S11`)在报候选、写覆盖声明或判 `status` **之前**的九族自查负样本;被指「并行数当窗口」「非原子当可利用」「窗口小当否证」时按对应族处置。不适用:他档误判、真发请求与重放得出的结论、链是否打通、绕过是否成立的裁决。

`MS0` 为逐点拆分族;`MS1`-`MS9` 与 frontmatter 信号对应,判例原文在 annex(默认不读)。

## 下一跳

- [清点规程](../methodology/investigation_protocol.md) —— `MS6`/`MS7` 的分母与阳性对照正源、`MS3` 的移交写法。
- [技法矩阵](../techniques/applicability_matrix.md) —— `MS1`/`MS2`/`MS5` 的 `falsify_by` 值域与档边界全表。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律与申报口径(起草区豁免)。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

命中即回正源核(规程篇/技法篇对应节),核不过就降级,禁止靠印象维持候选;引用走六类前缀(正源 contracts §1)。

### 1. 九族(误判信号 → 合格 → 处置;gz 活形式)

| 族 | 怎么知道自己正踩在里面 | 对照与处置 |
|---|---|---|
| `MS1` 并行数当窗口 | 交付出现「N 并发 worker」「每秒 M 次」「压了 K 轮」,却无**同一记录定位键** | 禁止并发 worker 只提高单位时间请求数(判例 annex §1:32 worker 遍历验证码 = 爆破提速,原轨从未记竞态)。合格 = `collision_pair`(键名+两侧 `file:line`)。删该条或补碰撞对;并行度归 `dynamic_prober` |
| `MS2` 非原子当可利用 | 判据只有「非原子/无锁/未加事务」,后无触发权与可达性判定 | 禁止母本 §L:355 是「check-then-use 窗口**可被利用**」不是「存在两次读写」。反例 annex §2:生成侧非原子但需认证且键不可预测 -> 已否证;同件消费侧同 token+userId 可达 -> `待定档`+移交。两件前置正源规程篇 §3 |
| `MS3` 窗口大小当否证 | 否证理由出现「窗口极小/极窄时序/需运气/难命中/要先枚举到」 | 禁止难度;禁止当成立性。反例 annex §3「可考虑 TOCTOU 竞争…但窗口极小」被当放弃理由;外部同族限定语原意是登记限制条件而非否证(**external**,annex §5)。合格否证只两种:「窗口内无消费方」证据行,或 `AT1`/`AT3` 保障行。改 `待定档`+「**待运行实例证据**」移交 `dynamic_prober` |
| `MS4` 竞态与异常跳过互混 | 同一条既写「竞态/TOCTOU」又写「cleanup 未执行」 | 判据互斥:有时序依赖且两侧并发才成立 = 竞态族;异常**必然**发生无需时序 = 技法篇「异常路径不回滚」招(`TQ3` 面)。判例 annex §4:异步任务抛异常 → `deleteFile` 永不执行 → 持久驻留,原轨三处显式标「**非竞态**」。择一登记;禁止两写;同位置跨面 -> 双类申报交 `[K]` |
| `MS5` 架构印象整族否证 | 否证句以「用了 ORM」「单线程运行时」「框架已收敛」开头,后无版本或签名计数 | 禁止单线程只收窄窗口不消灭窗口,ORM 把危险藏进抽象层(**external**,annex §5 逐字)。两条并列:框架级强制点有原文行,**且**逃生口签名全库零命中并给计数(`:557` 逐个扫+规程篇 §1 补四类)。缺版本 ->「**待运行实例证据**」版本待查 |
| `MS0` 独立点合并 | 一个档案解释多个不变量、跳转、共享状态、窗口/原子性形态、异常路径或算术残差;或请求序列缺前置/后置动作 | 按 `point_id` 拆点=g5;竞态保留完整请求对与同记录键,状态流程保留完整请求序列。 |
| `MS6` 覆盖率当命中率 | 覆盖声明只有分子;或「检查 N 处/看过」充 24 格;或 0 命中缺阳性对照 | 正源规程篇 §4 ①-⑤;补分母、差集与阳性对照,「看过」不是结论。 |
| `MS7` 签名 0 命中当族缺席 | 只跑母本 `:557` 的 8 个签名(`synchronized\|lock\|atomic\|check.*then.*use\|balance\|coupon\|limit\|race`),全 0 就宣布八族缺席 | 禁止该行是通用面,业务词面随产品变(`credit`/`points`/`stock`/`quota`/`otp`/`redeem`)。规程篇 §1 补四类 grep 各类给**命中计数**,0 命中类附阳性对照(同一次 grep 换形态仍有命中)。覆盖行写明「签名 0 命中+四类补扫计数」;禁止只写「未发现竞态」 |
| `MS8` 影响当成立性 | 用「少直接 RCE」「不是 RCE」「影响 Low」「非未授权」删候选或记 0 | 禁止母本 `:366`「多为链式辅助,少直接 RCE」是**影响**判断;判例 annex §7 原文明写「这是**业务逻辑滥用**,不是 RCE」却仍登记为业务逻辑面并给 Low。照登候选+影响面,链与判级交 `chain_analyst`/`review_severity_ranker`;`:447-448` C24/C25 禁止出链。「影响小」写进影响面而非结论 |
| `MS9` 越权 | 交付出现 HTTP 码/响应体而 TaskPack 未给 lab;出现 `confirmed` 或「已确认可利用」;出现「绕过成立」;出现并发工具名+并发度;引用本档产出的解包或反编译产物 | 处置逐条见 §2;纯静态 `confidence` 封顶 `med`(catalog §3.1:160),证明只写进 `verification_spec` |

### 2. `MS9` 的处置(边界正源技法篇 §4,此处只给命中后怎么办)

`forbidden` 由 kernel 代码级强制,**命中即结论作废**,禁止以「为了闭环」正当化。发并发请求或重放 -> 改交 `verification_spec`(规程篇 §5);自下 `confirmed` -> 交 `review_attack_validator`,且裁决权优先级(catalog §5.2 禁止P5 不可改)-> 禁止推翻 `machine_observed`、禁止与 `review_falsifier` 对判;判绕过成立 -> 交 `bypass_tester` 三态;判越权或链可行 -> 交 `vuln_authz_horizontal`/`vuln_authz_vertical` 与 `chain_analyst`(`cross_class_verdict` 在 `forbidden` 内);跑还原工具 -> 只登记三枚 `NEED_*`(`NEED_RESTORATION`+墙类型三值 `packing｜encryption｜obfuscation`、`NEED_EXTRACTION`、`NEED_SECOND_MEANS`;正源 contracts §3 禁止自造;禁止互替),派单 `[K]`;把他档面算进分母 -> 母本 `plan_template:338`「逻辑类」一行五项跨五档,认证态跳步与登录/重置流程态归 `auth_auditor`(catalog §3.2:175),`sink-taxonomy:556` 的 I 认证授权签名行;禁止当本档分母。

「无发现是合法结论但必须附**覆盖缺口**说明」(`MS6`/`MS7`);`status` 五值与 `stop_reason` 六值正源 contracts §3(映射规程篇 §6),禁止把 `已否证`/`待定档` 当 `status`。
