---
title: "代码/命令执行 sink 清点、能力四问合格线与停止判据"
doc_class: "methodology"
owner: "vuln_code_exec"
must_read: false
source: {kind: "manual", ref: "contracts §1,§2.2,§3,§4.5 · catalog:65,94,141,160,165,170,172,190 · 本档 AGENTS.md g1–g3/gz · sink-taxonomy:63-89,197-216,546 · rce-pattern-library:403-425 · coverage-anti-stagnation:78,80,213,235 · fast-stoploss:11,147 · artifact-qa:60,65 · 04-reverse-and-verify:66-91 · annex §1–§8", at: "2026-10-17"}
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
    - "源码 workdir 可 grep（ro）＋台账本类行可读；deny-by-default -> 载荷真实解析与回显非本档输入"
    - "A/B/C 三轴码值取自技法篇 §1（本篇;禁止另立值域）"
  stop_conditions:
    - "墙不可读 -> blocked＋NEED_RESTORATION＋墙类型三值；内层未解出 -> partial＋NEED_EXTRACTION；引还原产物缺二次复验 -> partial＋NEED_SECOND_MEANS（§7）"
    - "能力四问缺一 -> 待定档；污点源不可定／引擎未识别 -> partial＋open_items"
    - "静态 ≥2 种冲突解读 -> 禁止定论，「待运行实例证据」移交 dynamic_prober"
    - "0 命中 -> complete＋§3 全套（禁自封 achieved）；预算四维触顶 -> partial＋stop_reason，禁止崩溃退出"
  neighbor_boundary: "vuln_sqli | vuln_deserialization | vuln_object_injection | vuln_server_injection | vuln_mem_primitive | vuln_sandbox_runtime | vuln_sandbox_app | dynamic_prober | review_attack_validator | bypass_tester | chain_analyst | poc_author | extractor | code_restorer | review_severity_ranker | kernel | conductor | 禁止本档=清点、矩阵、能力四问、停止"
---

## 概述

适用:本档(E 类探索者,`sandbox: read-write`)做**代码与命令执行类 sink 的清点、覆盖矩阵与「0 命中」证明力**,并对**单格**判能力四问够不够格、`taint_path` 合不合格、本轮落哪个 `status`(stage `S10`/`S11`)。不适用:交验重放、绕过裁决、链组合、脚本固化、还原解包、他类 sink(§1)。选招与三轴值域在技法篇。

## 下一跳

- [技法矩阵](../techniques/applicability_matrix.md) —— 取 A/B/C 三轴值域、每格证据行式、选招或 `ER1`–`ER4`/`MN1`–`MN4` 形态时。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 交付前自查,或被指「0 命中当否证」「argv 当 shell」时。
- [书架地图](../overview.md) —— 看已落地格子。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律(起草区 `link_pending_init` 豁免)。

## 正文

### 1. 派单归属(单一活形式)

输入=本类 sink 自枚举(ro)+台账 `ar:audit/sink-ledger.json` 本类行+架构模型+完整已还原源码/配置/包清单。accepted `interface_inventory` 是完整入口资产与 provenance 输入，不是本档覆盖分母；其中 `product_component`、`protocol`、`listen_or_entry_path`、`bind_scope`、`ingress_or_gateway`、`auth_boundary`、`source_path` 可用于入口定位，不得因独立 `attack_surface` 缺失阻塞。

全量执行顺序按四段正交多 Subagent 闭环，不得先找出一枚候选就停：
1) **Wave 0 固定材料与一键摸排**：运行 `docs/scripts/code_exec_recon.py` 冻结源码、配置、脚本、归档元数据与 accepted 接口清单，自动分离**第一方业务调用点**与**第三方库源码**；写明每个语义单元搜索的 `sweep_scope`。
2) **Wave 1 双路建账与全量一方调用点枚举**：`W1-1` 按 5 大原语簇列出全部第一方具体 sink（`file:line|config:key`）并向上展开内部执行包装器/Facade/Command 的所有调用方；`W1-2` 固化在位引擎三证据与描述符/调度/恢复脚本清单。禁止用三方库源码顶替一方调用方，禁止只留一枚代表点吞掉同类其他发现。
3) **Wave 2 五路正交反向追踪与独立定态**：5 路子 Agent 按正交语义簇（OS/Shell、表达式/模板/编码、脚本/原生/类加载、描述符/调度/插件/DSL、状态化延迟命令源）穷尽本簇全部一方调用点，逐点反向回溯到入口/source 并记录 `sinks_reviewed`、`traced_sinks`、`excluded_sinks`、`trace_orphans`（闭环须为 `0`）；auth/filter/CSRF/bind/by-design 管理入口只登记 `auth_precondition`/`blocking_controls`，不得作为否证理由。
4) **Wave 3 对抗 QA 复核与洁净打包**：汇总 `$PLUMB_SESSION_WORK/audit_draft.json` 后必派 `W3-QA` 核查反早停、反三方库误否、反 18 行同组证据刷表与 `class_state` 6 枚举合法性（有漏至多补派 1 轮）；再经 `package_static_audit.py` + `code_exec_recon.py --preflight-out` 0 错交付（`findings.kind="vuln-code-exec"`，顶层 `status="complete"`，禁自封 `achieved`）。

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:在授权实验节点通过 `plumb_lab_run` 执行只读摸排、配置/归档读取与内置打包/预检脚本（中间产物限写 `$PLUMB_SESSION_WORK`、交付物限写 `$PLUMB_SESSION_OUT`）+ 写 evidence/delivery 字段;禁止发目标攻击请求、禁止自行重放、禁止修改目标状态、禁止跑全量反编译工具、禁止写 KB、禁止自封终态 `achieved`、禁止下跨类裁决。

静态枚举与候选定位=本档,禁止归他档:`dynamic_prober`=发请求与验证|`review_attack_validator`=重放与 `confirmed`(须 `machine_observed`+repro)|`bypass_tester`=判绕过成立|`chain_analyst`=链组合与打通告影响|`poc_author`=载荷与脚本固化|`extractor`/`code_restorer`=还原与解包|他类 sink=对应 E 档(入口类型定档;同位置双类照常申报,仲裁交 `conductor`)。静态 `confidence` 封顶 `med`(权在 `review_severity_ranker`,catalog:141);禁止自升。

### 2. 语义 sink 分母(g2)

分母是语言/框架无关的 18 个固定 semantic unit，不把 Java/.NET/PHP 等语言交叉积当分母，也不因某个技术栈无显式签名而缩小分母：

- `ce01-os-command-string`
- `ce02-structured-command-argv`
- `ce03-external-program-delegate`
- `ce04-native-code-eval`
- `ce05-expression-language`
- `ce06-template-engine`
- `ce07-remote-code-loading`
- `ce08-script-engine`
- `ce09-action-descriptor`
- `ce10-job-or-scheduler`
- `ce11-plugin-loader`
- `ce12-custom-dsl`
- `ce13-stateful-log-parser`
- `ce14-web-server-map-helper`
- `ce15-configuration-dsl`
- `ce16-recovery-script`
- `ce17-recursive-shell`
- `ce18-encoding-normalization`

语言/框架签名、压缩件正则、配置注册和外部包清单只是该语义单元的枚举手段。新增语义类必须先升级 `static_audit_coverage` 与 checker，禁止运行中静默补分母。

### 3. 覆盖义务①–⑤(g3)

**①分母**=`semantic_sink_coverage.md` 的 18 个语义单元。**②每单元全量枚举具体 sink**，不得把代表命中当全类完成。**③候选与负结论**：候选必须走完能力四问；`refuted/not_applicable` 必须有 scoped sweep 与实现级排斥机制。**④未覆盖**：`unresolved` 只用于源码缺失、最后一跳缺失或运行证据不可判，并写具体 owner/解除条件。**⑤0 命中**：写清搜索范围与非零控制或 `not_found:<scope>`，禁止外推产品线。交付前每个闭环语义单元满足 `sinks_reviewed = traced_sinks + excluded_sinks + trace_orphans` 且 `trace_orphans=0`。

### 3a. g3 交付模板(analysis_report.md 固定机器段)

`analysis_report.md` 必须包含 `## Semantic sink coverage`，并逐单元输出机器可读字段：

```markdown
### semantic_unit: ce01-os-command-string
sweep_scope: <concrete restored source/config/package scope>
sinks_reviewed: 3
traced_sinks: 3
excluded_sinks: 0
trace_orphans: 0
conclusion: candidate
```

`conclusion` 与 `coverage_matrix.csv` 同 semantic ID 行的 `result` 一致；该行 `point_ids` 必须列出该语义类全部候选。历史 `Class-sink coverage matrix` 只能作为先例或辅助证据，不能替代当前 semantic unit 的全量反向清点。

### 4. 0 命中证明力(缺一件=缺失陈述)

(a) **语料指纹三件**=语料路径+文件数+**已自验的非零 CONTROL**|(b) 解包件负结论须**双证**|(c) 全集式断言附**反汇编覆盖率**|(d) 压缩件(jar/war/镜像层)字面 grep **必假 0**,先枚举全集|(e) 品类级止损**不命中 != 有洞**、命中亦;禁止结案(fast-stoploss:11,147;annex §3)。

### 5. 能力四问合格线(g1)

**①入口与参数**:合格=逐跳 `file:line` 回答哪个入口/接口、哪个可控参数或输入形态，以及数据如何到达执行原语；必含规范化/解码/中间层关键跳。B 级用于描述进而影响执行语义，不作为权限筛选。
**②执行原语/引擎**:合格=`file:line` 给出命令、脚本、模板、表达式、JNDI 或自定义求值原语，并说明引擎/解释器归属所需的可用证据；无法确定时保留 candidate/open，不得因引擎名不确定而删除。
**③触发条件**:合格=把无条件、登录、管理员、内网/本地、业务状态、上传文件、队列/调度、插件装载等条件逐项登记为 metadata。auth/filter/CSRF/bind 只予记录，不参与筛选。若缺少运行态证据，写 `unknown` 或 `runtime_unknown`，但 source→sink 结构已成立时必须保留候选。

### 6. 污点回溯

**源面逐类问**(禁止只查 HTTP 参数):HTTP 参数/header/cookie/body|路径变量|上传文件名与**元数据字段**|配置项、DB 存量值、调度/作业/工单/插件 descriptor|消息队列、调度器、恢复/升级/插件加载器|**自研协议命令分发**|**连接器/数据源字段**。
**粒度**:源→规范化/拦截器→构造点逐跳 `file:line`;构造点须在 §2 签名表内,落进日志/审计表/消息体的;禁止当本类 sink。**延迟求值**:写入配置/队列/DB 后由**另一路径**求值者,读侧那一跳须补进 `taint_path`,禁止顺到写入即收;找不到 -> 待定档+`open_items`。

### 7. status selector(三枚 token/五值/六值)

`open_items` 只这三枚(contracts §3,**禁止自造或互替**,派单归 `[K]`):`NEED_RESTORATION`=墙不可读 -> `blocked`+**墙类型三值 `packing｜encryption｜obfuscation`**|`NEED_EXTRACTION`=内层未解出 -> `partial`|`NEED_SECOND_MEANS`=已引还原产物缺二次复验 -> `partial`(禁止借此下「引擎侧无能力」)。落表 annex §8.2。

共享 Delivery 顶层 `status` 专家侧使用 **`complete | partial | blocked`**（**严禁专家自封 `achieved`**）、`stop_reason` **六值**=**`budget_exhausted｜frontier_stalled｜evidence_unavailable｜out_of_task_scope｜operator_halt｜rework_superseded`**(contracts §3)。`frontier_stalled` 折算=连续 **3 个调度轮**(上游阈「3 个**研究动作**」,annex §3.5)。

**静态冲突仲裁**:同处 >=2 种冲突解读 -> 禁止自行择一定论,只对**单一线性链路且逐步有直接证据**者可定论(分级与跨层处置 annex §8.1);仲裁者是运行实例 ->「**待运行实例证据**」+`dynamic_prober`。
