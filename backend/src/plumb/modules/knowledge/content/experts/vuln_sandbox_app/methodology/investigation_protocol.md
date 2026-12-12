---
title: "应用层沙箱边界清点与差集矩阵规程"
doc_class: "methodology"
owner: "vuln_sandbox_app"
must_read: true
source: {kind: "external", ref: "本项目 contracts/catalog 与官方/历史 annex", at: "2026-10-22"}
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
    - "workdir 可 grep（ro）＋台账本类行可读＋库与版本证据可得"
  stop_conditions:
    - "墙不可读 -> blocked＋NEED_RESTORATION＋墙类型三值"
    - "内层未解出／已引反编译产物 -> partial＋NEED_EXTRACTION／NEED_SECOND_MEANS"
    - "边界不可读 -> blocked（contracts:142）"
    - "生效阶段或版本阈需运行态 -> 待运行实例证据＋移交 dynamic_prober"
    - "5 单元全 0 且复算闭合 -> 报告覆盖 complete、顶层 Delivery.status=complete；存在未闭合单元 -> 报告覆盖 partial + gaps/open_items，顶层 Delivery.status=complete"
  neighbor_boundary: "vuln_sandbox_runtime=运行环境层边界（OS/运行时强制）| vuln_code_exec=sink 能否执行代码命令 | vuln_server_injection=注入字符集 | bypass_tester=逐控制实测 | dynamic_prober/review_attack_validator=发请求·重放 | kernel/conductor=派单·门禁·终态·双类仲裁 | 禁止本档=进程内声明边界的差集清点"
evidence_required:
  - "sink_row_ref（调用点 file:line／config_key）"
  - "boundary_ref（策略类实例化行／配置键行／官方声明出处，至少一）"
  - "gap_ref（声明外仍可达的名字＋file:line）＋escape_family（技法篇 §1）"
  - "coverage_matrix_row（分母／分子／未覆盖＋阳性对照＋作用域写死）"
  - "per_point：调用点、边界族、逃逸族、差集成员与触发条件（§3）"
---

## 概述

适用:本档(`vuln_sandbox_app`,E 类,`本地可写`)清点**进程内已声明的沙箱边界**与**实际可达集**的差集(模板引擎/脚本引擎/表达式求值器/DSL/插件沙箱),产出差集表、覆盖矩阵与 `verification_spec`。不适用:运行环境层边界、sink 能否执行代码本身、发请求与重放、绕过裁决、链组合、脚本固化、解包还原。§2/§3 是活形式;逃逸族在技法篇、禁止越权清单在踩坑篇 §2、判例在 annex。

## 下一跳

- [适用性矩阵](../techniques/applicability_matrix.md) —— 选招、证伪某招,或查逃逸族与四问活形式时。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 被指「组件自称非安全边界」「denylist 写了当生效」「by-design 当逃逸」时。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律(起草区 `link_pending_init` 豁免)。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

引用走六类前缀 `ev:/dl:/wo:/ar:/env:/ctl:`(正源 contracts:5)。

### 1. 分界写死(禁止自裁)

本档=**进程内已声明边界的跨出**:清点「只做受限求值」这类**声明可达集**与**实际可达集**的差集(catalog:110;A§0)。

- `vuln_sandbox_runtime`=运行环境层边界差集(catalog:109、§3.2:170)。口令=**谁执行策略**:解释器与应用代码内的守卫->本档;OS/运行时/loader 强制->它。跨层同一控制只登一侧,另一侧写 pointer。
- `vuln_code_exec`=sink 能否执行任意代码或命令(catalog:94、§3.2:172)。口令=**有无边界声明**:0 声明而可达集本就含执行面->它的候选;有声明->本档差集。一处既是注入点又是沙箱实现->**双类照常申报**,kernel 标冲突、`conductor` 仲裁(cat§3.2)。
- `vuln_server_injection`=注入字符集(catalog:104);`bypass_tester`=逐控制实测,本档只产 **escape-model**(差集+理论路径)禁止产 `bypass-trace`(cat§3.2:175)。越权清单与 confidence 上限=踩坑篇 §2。

### 2. 差集矩阵(g5 工件;格子清单=单一活形式)

行=**边界面六族**,列=**差集三态**,每格另记**生效阶段三值**(样板 A§7;签名 A§5)。六族(本档折算:taxonomy:197-215 有四子类未编号,按「谁声明边界」重切,A§5):

1. **求值器族**——求值器调用点+自研求值器(库签名 0 命中;禁止记 0,A§6)。
2. **模板族**——渲染入口+模板来源可控性+危险 built-in(`?new`/`?eval`)。
3. **库内建策略面族**——库自带沙箱开关与策略类实例化点。
4. **自研策略面族**——第一方 allowlist/denylist 与**执行位置**。
5. **宿主对象与脚本 API 表面族**——交沙箱的对象与方法集、`__builtins__`、插件可见类。
6. **限额与逃逸后可达面族**——超时/运算数/长度/递归深度/产出体量+差集后可达面。

三态=`无边界声明（by-design 可达）｜声明存在且差集为空｜声明存在且差集非空`;中间态是**独立值**(禁止折算成「无面」),敢说空须列出扫过的逃逸族(技法篇 §1)。生效阶段三值=`编译/解析期｜运行期守卫｜宿主装配期`:编译期策略;禁止天然管不住编译期自身(A§2)。无发现是合法结论但必须附**覆盖缺口**说明;本类形态即这张矩阵(E 类=必须附**本类 sink 覆盖矩阵**,禁止只写「覆盖说明」)。

### 3. 清点通式(g4;四件缺一不可)

① **求值或渲染调用点** `file:line`(禁止用声明行、helper 名);② **边界声明位置**=策略类实例化行/配置键取值行/官方声明出处(至少一;全缺->记 `无边界声明` 态;禁止记「未硬化」;A§3);③ **可达集实现**=allowlist 或 denylist 的代码行/配置值行+语义(都缺=默认全允许;最小集 A§4);④ **生效阶段**之一+库与版本证据。差集那一跳（g1 必填）另记:声明外仍可达的**名字**+`file:line` 或官方出处+**逃逸族**(g2)。污点回溯=逐跳 `file:line` 且**必含策略那一跳**(别分支;不算)。
**逐点拆分(g7)**:`point_id`=边界族×调用点×边界声明指×逃逸族×差集成员×变体;来源、装配方式、生效阶段或差集名不同即拆点。HTTP 点保留脚本/模板字节,候选、激活基线、无对照分文件;本地输入写 `native|binary|not_request_triggerable`,并列来源、装载、策略、版本、权限与运行态。加码:库默认已限制->②③照给,另查**放宽点**(逐库判据=技法篇 §2④,键名 A§5);同库多调用点->逐点记,写明**单实例**还是**进程全局**;官方自称非安全边界者->**不构成边界**(判据=技法篇 §2①,A§1)。

### 4. 0 命中两件套

① **阳性对照**=同一次普查命中异类 >=1(字节级扫描须同工具链对照,否则误报 A§4);② **作用域写死**=库+版本+扫过目录+grep 表达式,「本资产无」;禁止外推成「产品线无」。两者齐,0 才是**缺失陈述**,禁止当否证引。

### 5. status 选择器(详表 A§8)

墙不可读->墙类型三值 `packing｜encryption｜obfuscation`+`NEED_RESTORATION`(→`extractor`/`code_restorer`,派单 `[K]`)/内层未解出->`NEED_EXTRACTION`/已引反编译产物->`NEED_SECOND_MEANS`。生效阶段与版本阈需运行态->「**待运行实例证据**」+移交 `dynamic_prober`(部署态归 `deployment_engineer`),禁止冒充实测。0 命中且 5 单元复算闭合->报告覆盖 complete、顶层 `Delivery.status=complete`。三枚 token(contracts:54)、顶层 `Delivery.status`（`complete|partial|blocked`，禁自封 `achieved`）、`stop_reason` 六值 `budget_exhausted｜frontier_stalled｜evidence_unavailable｜out_of_task_scope｜operator_halt｜rework_superseded`(:55)正源 contracts §3。纯静态 confidence <= `med`(catalog:65)。

### 6. kind 与 ctl: 供给

kind **并行申报** 禁止扩充原集合:通用 `vuln-sandbox-app`{sink_row_ref, taint_path, location, verification_spec}(contracts:123)+档特 `sandbox-escape-model`{boundary, gap, theory_path}(:142)。特有输入增量=**边界声明+ctl: 控制清单供给**(AGENTS.md:47),落 `ar:controls/inventory.json`、kernel 去重后作 `bypass_tester` 输入(catalog:225);其类别「SecurityManager 与 JPMS」(:254)属运行环境层->本档只供进程内策略控件。消费方=contracts:142 原集合;禁止另列;交接走 `ctl:/ar:/ev:` 引用;禁止转贴(cat§3.3:187)。
