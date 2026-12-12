---
title: "对象注入静态研判误判自查：十一族信号与对照"
doc_class: "pitfall"
owner: "vuln_object_injection"
must_read: true
source: {kind: "external", ref: "cwe.mitre.org 915（术语把 mass assignment/autobinding/object injection 并列并注明亦指 CWE-502）· cwe.mitre.org 1321 · spring.io CVE-2022-22965 · portswigger prototype-pollution（三者检索 2026-10-17、置信度 中）· constraints-quickref:74 · 母本 taxonomy:433-436 · escalation:42,186-193 · vault 与 targets 判例行号见 annex §0 · catalog:141,196 · AGENTS.md g1–gz", at: "2026-10-17"}
annex: ["known_misjudgments__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  misjudge_signals:
    - "`@ModelAttribute` 挂方法上（模型供给）被当注入点计数"
    - "grep 命中数（含 DTO 注解或标识符子串）当调用点数或当分母"
    - "见全局黑名单即判已净化，未核局部 `@InitBinder` 覆盖"
    - "注入点成立即写可达，未答配置/版本/许可/角色态前置"
    - "按素材叫法定档（「对象注入」一词三用），未判类型由谁定"
    - "只有污染源或 `JSON.parse` 命中即报原型污染，无 gadget 被读行"
    - "键名固定于 DTO 也报 mass assignment，未分控度 K1/K2/K3"
    - "以「字段不可控」否证而未指到权限门所在层"
    - "手写赋值当绑定 sink；反编译符号空洞当否证"
    - "同一入口的多个属性、副作用或 gadget 被合并成一个候选点"
    - "覆盖声明只有分子，或未分列合法空与未覆盖即称已扫完"
    - "一次全库/根路径扫描 observation 被复制到所有排除行；或扫描截断、SIGPIPE、遗漏另一个已登记源码根"
    - "文中出现 confirmed、绕过成立、实测请求、还原产物、链可行结论"
  contrast_ref:
    - "experts/vuln_object_injection/methodology/investigation_protocol"
    - "experts/vuln_object_injection/techniques/applicability_matrix"
    - "vuln_deserialization"
    - "dynamic_prober"
    - "review_attack_validator"
    - "bypass_tester"
    - "chain_analyst"
    - "extractor"
    - "code_restorer"
---

## 概述

适用:本档(`vuln_object_injection`,`sandbox: read-write`)在 stage `S10`/`S11` 报候选、写覆盖声明或判 status **之前**的自查负样本;被指「输出型当绑定型」「注入点当可达」「按叫法定档」时按族处置。不适用:他档误判、真发请求与重放的结论、绕过是否成立的裁决。

**自查信号统一见 frontmatter `misjudge_signals` 十三条**(1–11 对应 §1 的 ①–⑪,第 12–13 条对应 §2);判例摘录在 annex。

## 下一跳

- [清点与覆盖规程](../methodology/investigation_protocol.md) —— ②④⑤⑥⑦⑧⑨⑩族判据正源。
- [适用性矩阵](../techniques/applicability_matrix.md) —— ①③族判据正源。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。
记号:**A**=annex 判例(§1–§8,目录在 annex 头),**P**=规程篇,**M**=技法篇。命中即回 P/M 核,核不过即降级;引用走六类前缀 `ev:/dl:/wo:/ar:/env:/ctl:`(正源 contracts §1)。

### 1. 十一族误判(gz 活形式)

| 族 | 信号 → 合格与处置 |
|---|---|
| ① 输出型当绑定型 | 信号=称「绑定面」的计数里含挂**方法**上的 `@ModelAttribute`(模型供给)。只计挂 **handler 形参**者(P§2、M§2 招1);A§1:上游自记「未做该区分普查」-> 该格记**未覆盖** 禁止已否证 |
| ② 命中数当调用点数/分母 | 信号=分母=grep 计数且某 token 独占多数。**口径自报**:重切并写切出行数(P§3 义务①);A§1:DTO 注解独占 occ、某签名 176 occ 全为标识符子串而真调用 0 -> 分母改写 |
| ③ 有黑名单当已净化 | 信号=净化声明只给族名、无逐控制器核。净化态四级 S1–S4(M§1);S2 须逐控制器给局部 `@InitBinder` 行号(**external** 中,A§8);依赖版本或容器修复者落 **S4**,无版本行 ->「**待运行实例证据**」+交 `dynamic_prober` |
| ④ 注入点当可达 | 信号=候选有绑定行与属性名而无前置态字段。前置逐项答(配置/版本/许可/角色)并进 `verification_spec`(P§5③);A§4:需已注册 webapp 才到 sink、实测 `501` -> `partial`+前置;禁止记否证 |
| ⑤ 按叫法定档 | 信号=定档理由引素材的类名标签而未答「类型由谁定」。按 P§1 定档判据判;「对象注入」一词三用(A§6/§7/§8)-> 两可一律**双类申报**,禁止私自商量、禁止谁都不报 |
| ⑥ 污染源当污染成立 | 信号=有 `JSON.parse`/merge 命中而无 gadget 属性名与被读行。PP 三段齐才算候选(M§2 招3);否证两条=对象自定该属性、原型 `null`/冻结/`Map` 化(A§8);`JSON.parse` 只产**自有**键 |
| ⑦ 键名固定也报 mass assignment | 信号=控度未分(只写「字段可控」)。K1/K2/K3(M§1):提权面只在 K1 或 K2+DTO 含特权字段;判例 A§2(K2)四层否证=input 窄化(角色 enum)、**门在 mutation 层非 input 层**、严格解析+校验、DB 模型标签;禁止等于 HTTP input;K1 判例 A§5 |
| ⑧ 否证不指层 | 信号=否证理由无实现行。指到**层与行号**(P§3 义务③、M§2 `falsify_by` 列);已否证须带机制+行号,否则只记**待定档** |
| ⑨ 手写赋值或符号空洞 | 信号=逐字段手写 `set` 被当绑定 sink;或产物有空方法体/乱类名却记「无此面」。手写赋值;禁止属绑定 sink;整类否证须三件齐(A§3);符号空洞 -> `partial`+`NEED_SECOND_MEANS`;禁止当否证(P§6) |
| ⑩ 覆盖率当命中率 | 信号=只有分子;或称「已扫完」而未分列合法空与未覆盖。义务①–⑤(P§3)逐条落;**合法空**(A§1:上游写「禁止Java 无该语义」)与未覆盖分列;0 命中附阳性对照(同次普查命中异类 >=1)+作用域写死「在手这份资产内无」;禁止外推 |
| ⑪ 批量排除当逐行证据 | 信号=一个全库 grep/计数/截断预览被复制到全部或绝大多数 `refuted/not_applicable` 行,或扫描记录含 `head -n`、SIGPIPE、遗漏已登记源码根。处置=P§3A:保留真实 identity;无绑定面给行级 handler/DTO 证据,共享分组给 group_id+共享实现行+成员定位+适用机制;不完整扫描只能 `unresolved/gap`,禁止升格为已否证 |

### 2. 档边界与范围类误判(越权 = 交付无效)

`forbidden` kernel 代码级强制,命中即结论作废,禁止以「为了闭环」正当化。
- **自己发请求**:信号=出现 HTTP 码/响应体/请求日志而 TaskPack 未给 lab。-> 证明只写进 `verification_spec` 交 `dynamic_prober`;重放归 `review_attack_validator`。
- **自己下 `confirmed`**:信号=用「已确认/可利用」而证据无 `machine_observed`+复现包引用。-> `confidence` 三值 `low｜med｜high`(contracts §3),纯静态封顶 `med`(catalog:141);禁止推翻 `machine_observed`、禁止与 `review_falsifier` 对判(cat§5.2 禁止改)。
- **自己跑还原/反编译工具**:信号=引用本档产出的解包物或反编译产物。-> 归 `extractor`/`code_restorer`;只登记三枚 token(`NEED_RESTORATION` 带墙类型三值、`NEED_EXTRACTION`、`NEED_SECOND_MEANS`;禁止自造互替,值域见 P§6),派单归 `[K]`。
- **把绕过写成结论**:信号=出现「绕过成立」。-> 裁决归 `bypass_tester` 三态 `bypassed/not_bypassed/control_absent`;本档只登记绕过**面**(走 `ctl:`)。
- **把链写成结论**:信号=findings 里出现「可达 RCE」而依据是母本 V/C 行。-> 母本升级路径与链式表**只登记**进 `open_items`/`recommendations`,组合与打通归 `chain_analyst`(P§4);母本 **E8** 升级工作流须实测、**禁止本档执行**。
- **越出研究范围(客户端面)**:信号=findings 记了 client-side prototype pollution、DOM gadget(`location`/`postMessage`/`innerHTML`/`window.name`)或浏览器侧后果。-> 上游只研**服务端进程内**、**属性注入面仅限 Node 服务端**(解析器/`Object.prototype`/服务端 codegen),每条缺陷须标服务端/客户端(constraints-quickref:74,`复盘`);只登记注入源与污染写入行(P§1)。

未按属性/side effect 拆点=g5 unmet。无发现是合法结论但必须附**覆盖缺口**说明(E 类必须附**本类 sink 覆盖矩阵**,⑩族)。`已否证`/`待定档`=P§3 **结论**三值之二,禁止当 `Delivery.status`;`status` 五值与 `stop_reason` 六值的活形式在 P§6(禁止母本状态词 `BLOCKED:*`/`DONE_NO_RCE` 当 status)。
