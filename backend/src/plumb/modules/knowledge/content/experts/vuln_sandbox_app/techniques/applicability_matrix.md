---
title: "沙箱可达集技法矩阵（边界取证四问＋逃逸族）"
doc_class: "technique"
owner: "vuln_sandbox_app"
must_read: true
source: {kind: "external", ref: "Groovy／RestrictedPython／jinja Sandbox／Node vm／Spring SpEL／Velocity／FreeMarker 官方文档＋GitLab vm2 blog（检索 2026-10-18）· targets 判例 A§0 · catalog:94,109-110,170-177,225 · contracts:80,123,142", at: "2026-10-18"}
annex: ["applicability_matrix__source_excerpts.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  prerequisites:
    - "规程篇 §3 四件已齐（调用点、边界声明位置、可达集实现与语义、生效阶段）"
    - "生效阶段招另需策略装配点与调用点两处已定位到行号"
  falsify_by: "六族全 0 命中且附阳性对照 -> 走「无发现＋覆盖缺口」；或求值器面先天不存在（库清单与版本行，A§6）；或边界属库自陈「非安全边界」-> 转 vuln_code_exec 双类申报；或墙不可读 -> blocked＋NEED_RESTORATION"
  failure_modes:
    - "「有求值器」当「有沙箱」：无策略装配点也报差集候选"
    - "库自陈「非安全边界」当边界：by-design bypass 报成漏洞"
    - "「名单写了」当「生效」：漏未访问形态、FQCN、动态派发、最小集"
    - "沉默三态误读：抛错、未装配、结构不可达都;禁止当「面已关闭」"
evidence_required:
  - "sink_row_ref（六族归属＋调用点 file:line）"
  - "boundary_ref＋gap_ref（差集那一跳的名字与 file:line）"
  - "escape_family（§1 十四族之一）"
  - "policy_semantics（allowlist/denylist 与默认值行；fail-open 证据）"
  - "verification_spec（§5 四必答）"
validity: {as_of: "2026-10-18", review_by: "2027-04-18", target_range: "含模板引擎、脚本引擎、表达式求值器、DSL 或插件沙箱的目标；默认值与守卫名绑定库与语言版本"}
---

## 概述

适用:本档(`vuln_sandbox_app`,`本地可写`)已取到调用点与边界声明,要为某格**选招或证伪某招**(`S10`/`S11`)。两问一篇:这份边界**声明了什么可达集**(§2 四问)、实际可达集**从哪族跨出去**(§1+§3)。不适用:运行环境层边界、行为验证、重放、绕过裁决、链、脚本固化。

## 下一跳

- [调查规程](../methodology/investigation_protocol.md) —— 六族、差集三态、生效阶段三值、ctl: 供给与 status 的正源;本篇前置。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 被指「库自陈非边界没查」「最小集没查」「by-design 当逃逸」时;禁止越权清单活形式在其 §2。
- [书架地图](../overview.md) · [阅读协议](../common/discipline/reading_protocol.md) —— 已落地格子;annex 纪律(起草区 `link_pending_init` 豁免)。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

### 1. 逃逸族（g2 活形式；A§1）

十四族用语义名;禁止自造码。**跨栈;禁止互套**:守卫名与最小集是库专属,须取同栈证据。

**1 嵌套求值器**(沙箱内再造未装配策略的求值器)·**2 守卫名遮蔽**(重写策略注入的名字)·**3 内部属性遍历**(`__code__`/`__globals__`/`__mro__`/`__subclasses__`/`gi_frame`/`ag_frame`)·**4 原型链遍历**(`__proto__`/`constructor`;精确键查表可挡)·**5 动态派发绕过静态检查**(方法指针、`getClass`/`forName`/`getattr` 动态名)·**6 全限定名绕过 import 限制**(FQCN 直写;间接检查只覆盖被访问代码)·**7 未访问代码形态**(注解成员、构造器体、初始化块、字段初始化表达式)·**8 编译期先于策略**(AST transform、依赖抓取、静态初始化器、一次性装配)·**9 语法版本漂移**(惰性 import、推导式解包、异常组、t-string)·**10 表示形式与编码错位**(点形 vs 斜杠形、Unicode 转义先于词法解码、大小写、拼接分段、字节级 vs 常量池)·**11 字符串格式化遍历**(`str.format`/`format_map`/`Formatter`)·**12 宿主对象与可达超类**(context/env/service、自带网络的宿主桥;allowlist 收录超类->重开求值器)·**13 限额与运算符面**(拦截集默认空、限额可被属性或入参抬高、只管长度不管产出)·**14 fail-open 默认**(名单开关都默认关->全放行、都不设=全允许、拒绝集默认空)。

### 2. 边界取证四问(g1;缺一->差集非空+写缺哪项;`external` A§1)

① **声明在哪**=规程篇 §3②;**官方自陈非安全边界->不构成边界**(A§1),bypass 属 by-design->转 `vuln_code_exec` 双类申报。② **可达集语义**=allowlist 还是 denylist、都不设时默认是什么(A§1:Groovy 全允许;Rhino class shutter 两开关默认 FALSE->放行);denylist 是否达**最小集**(Groovy 官方点名 `Object`/`Script`/`GroovyShell`/`Eval`+方法指针)。③ **覆盖哪些代码形态**=策略只访问哪些节点、哪一期(规程篇 §2 三值);未访问形态与编译期即执行体=族 7/8。④ **宿主是否放宽**=覆盖安全检查钩子/换全功能求值上下文/打开默认关的危险 built-in/未传策略 globals/限额被属性抬高(键名 A§5);**声明默认值;禁止当运行期值**。

### 3. 判别表(`falsify_by`=证不适用)

| 招 | 适用信号 | 前置 | `falsify_by` | `failure_modes` |
|---|---|---|---|---|
| 内建策略面核验 | 库自带沙箱开关或策略类在制品内 | 规程篇 §3 四件齐+版本行 | 该库无策略面(版本行)|策略未实例化(装配点 0 命中)|官方自陈非边界 | 见库名即判有沙箱(A§1);上游 CVE 当本产品可利用(须另有入口) |
| 自研 allow/deny 核验 | 第一方名单、正则或 AST 过滤 | 名单实现行+执行位置行 | 名单是**闭合**判定且覆盖全部被访问形态|执行位置在求值前且无第二入口 | 漏未访问形态与 FQCN(族 6/7);最小集不足(族 5);只看类存在不看调用点 |
| 宿主对象与超类面 | 沙箱拿到 context/env/service,或 allowlist 含宿主类 | 对象装配行+可达方法集 | 交入对象只有数据、无副作用方法|allowlist 不含可重开求值器的超类 | 宿主桥的网络/HTTP 能力当无害(族 12);只数属性不看方法 |
| 生效阶段与版本阈 | 策略在编译期或装配期生效;语言或库较新 | 两期行号+版本行 | 策略在运行期每次求值前生效且版本已越过修复号 | 声明默认值当运行期值;新语法未被守卫覆盖(族 9);一次性装配当每次生效 |
| 表示形式与规范化差 | 名单是字面串或字节级;输入可编码或拼接 | 检查点与派发点两处行号 | 检查与派发共用同一规范化后的对象|名单同时覆盖点形、斜杠形与编码形 | 只测一种写法即判否(族 10);阳性对照未同工具链->良性类反被拦 |
| 限额面 | 有超时/运算数/长度/体量上限 | 限额配置键或代码行+默认值 | 限额由宿主强制且不可被入参或属性抬高|无产出放大面 | 限额默认关当已开;只管长度不管产出;拦截集默认空(族 13) |

### 4. 边界(g3)

越权清单与 confidence 上限活形式=踩坑篇 §2。本篇只记:禁止产 `bypass-trace`(归 `bypass_tester`),本档只交 **escape-model** 与 `verification_spec`,同一控制只演一遍(cat§3.2:175)。

### 5. 逐点请求与拆分(g7 活形式)

按求值/渲染入口构造;脚本/模板保留原始字节与约定。候选、激活基线、无对照分文件,先保存后执行用序列。本地点列输入、装载、策略、版本、宿主与权限。独立边界族、调用点、逃逸族、策略或差集成员拆点。

### 6. `verification_spec`(g6/g7 → `dynamic_prober`)

=**请求规格**(cat§3.2:177);合格=让对方产出 contracts:80 的 `probe{request_ref,response_ref,observed_delta}`。四必答:① 打哪=入口+前置+**脚本或模板来源**(入参 vs 已存储 vs 制品内文件);② 看什么=**沙箱激活探针先行**(先证策略生效再证差集,两段式 A§1),错误三形态(守卫抛错/名单未装配/结构不可达),看 marker 与产出;禁止只看状态码;③ 对照=同形基线+收端阳性对照(先自证)+**真实调用约定**(解释器 argv 与宿主装配参数,A§1),域名写 `<oob-host>`;④ 留给对方=lab/止损/复位。静态不可判一律「**待运行实例证据**」+移交 `dynamic_prober`。ctl: 行式=规程篇 §6;禁止自判绕过成立、禁止自下 `confirmed`。
