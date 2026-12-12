---
title: "链前提误判自查:七族信号与越权清单"
doc_class: "pitfall"
owner: "vuln_rop_chain"
must_read: true
source: {kind: "external", ref: "公网：kernel.org shstk／llvm D62609／arm PAC-BTI／man7 mprotect+mmap／microsoft PE Format（检索 2026-10-18；逐字+URL+置信度＝annex §3–§5、§16） · 内部：mceg:341-352,373-390,420-434；bsr:137-141,336-346,385,537-559；mcsi:143-155,836,986-987；brm:53-58；netwin-map:98-104；openwrt-luci:14-24；aishub-PIT:32-34；nomachine-002/01:29-37,162-197,210-215；dlink-1320/01:18-22；media:381-383；tax:399-413；catalog:21,111,112,141,171,187；contracts:54-56,82,83,91,143；AGENTS.md:11（短名↔真名＝annex「路径基准」）", at: "2026-10-18"}
annex: ["known_misjudgments__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S15"}
    - {kind: "target_ref", match: "prefix:native"}
  misjudge_signals:
    - "缓解位取自宣传/部署清单/checksec 汇总串，无制品内键名+值"
    - "note 段或位表出现标记即当已生效；或缓解判据挂在另一缓解的载体上"
    - "「缓解弱」顺势推可利用，缺「谁能决定长度/内容」的代码级依据"
    - "三参数齐即当每跳可定位；返回地址被覆盖即当有可用 gadget"
    - "公开库偏移当目标偏移；原件与哈希不在库仍写「偏移表可用」"
    - "用配置读或部署文档回答基址/maps 权限/栈布局稳定性"
    - "某面 0 键即写「未启用」，缺作用域与阳性对照；制品不可读仍下结论"
    - "出现 gadget 地址/偏移表/载荷字节、发请求、重放、跑还原工具、下 confirmed"
    - "一个档案合并多个链形态、目标模块、build环境、链目的、gadget来源或布局前提"
  contrast_ref:
    - "experts/vuln_rop_chain/methodology/investigation_protocol"
    - "experts/vuln_rop_chain/techniques/applicability_matrix"
    - "vuln_mem_primitive"
    - "vuln_code_exec"
    - "dynamic_prober"
    - "review_attack_validator"
    - "bypass_tester"
    - "chain_analyst"
    - "poc_author"
    - "extractor"
    - "code_restorer"
---

## 概述

适用:本档(`vuln_rop_chain`,E 类·建构者,`read-write`,stage `S15`)清点六面、选招或交终态**之前**的自查负样本。不适用:原语四维与分级(`vuln_mem_primitive`)、执行面(`vuln_code_exec`)、真跑重放(`dynamic_prober`)、终局判定(`review_attack_validator`)。信号=frontmatter 八条(1–7=§1 七族,第 8 条=§2)。

## 下一跳

- [调查规程](../methodology/investigation_protocol.md) —— 取六面格子清单、一条四件、0 命中两件套与静态/运行分界时。
- [适用性矩阵](../techniques/applicability_matrix.md) —— 取三轴值域、六招 `falsify_by` 与 gate 可断言形态时。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律与申报口径(起草区豁免)。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。
族名=语义名(禁止字母数字码空间;跨档引用带档名);annex §n = 本篇册第 n 节;禁止与他两篇的册混引;六类前缀(正源 contracts §1)。母本 §6.3 止损判定属上游本地域,禁止冠「母本」。

### 1. 七族误判(活形式:标记位!=生效)

- **缓解实启态取自宣传**:禁止只有「checksec 全关」「产品有 ASLR」类汇总串而无制品内键名+值(负样本 §1/正样本 §2)。每面走规程篇 §2 四件。
- **标记位当已生效**(活形式):禁止note/位表出现 `SHSTK`·`IBT`·`BTI`·`PAC`·CFG 位即写「链不可行」、位缺失即写「无 CFI」。标记**内核不直接处理**、须 loader 启用、`exec` 后关闭,真值在 `/proc/$PID/status`(§3);`BTI` 全有全无、`PAC` 的 note 位可选(§4)。位值只作四值的载体证据,是否真生效一律「**待运行实例证据**」+移交 `dynamic_prober`(分界=规程篇 §4)。
- **载体张冠李戴**:禁止以 `.note.gnu.property` 判 NX(正载体=`PT_GNU_STACK` 权限位,§6)、以 `Type: DYN` 判 ASLR、见 `GNU_RELRO` 即判 full RELRO(§7)、把 `PROT_READ` 当必不含执行(随架构/内核/personality,§5)。每面先答「载体是哪个键」;通则①=规程篇 §2。
- **缓解位弱当可利用**:禁止「NX 有／canary 无／RELRO 部分」顺势推「可利用性高」。靶档原文逐字见 §8;另一档基址固定仍**稳定执行不可达**(§9)。缓解面只出四值,可利用性退回 `vuln_mem_primitive` 四维与技法篇 §2 `falsify_by`。
- **原语分级当链可行性**:禁止三参数齐即当每跳可定位、「返回地址被覆盖」即当有可用 gadget。靶档实测:内容须无 NUL -> 保存寄存器全非规范 ->「无可用 gadget」(§9);母本把 `ret2csu`/`one-gadget` 列为「**无足够 gadget 时**」的替代(§10)。每跳只登**来源类别**;地址清单=构件-> §2。
- **公开库当目标库**:禁止同版本公开库偏移当目标偏移、原件与哈希不在库仍写「偏移表可用」。靶档 `RPATH` 实有两值而上游只记第一值(§11);母本「利用是**部署 profile 特异**」(§12)。合格线=规程篇 §2 第五面。
- **沉默当缺席**:禁止某面 0 键即写「未启用」;加壳或缺库原件仍下结论。计数无阳性对照=普查失败、PE 位表未读=**整面未覆盖**(靶档「禁止没有主张的事」登记,§13);`stripped`;禁止等于无符号锚点(§14)。0 命中两件套+缺口三件(规程篇 §3);墙-> §2。

### 2. 禁止越权清单(单一活形式;g2)

规程篇 §1 与技法篇 §3 指回本节。`forbidden`(AGENTS.md:11)**八项逐字**、kernel 强制、命中即作废;禁止以「为了闭环」正当化:`network_request`|`execute_in_target`|`self_replay_request`|`cross_class_verdict`|`write_kb`|`modify_evidence_store_directly`|`self_declare_achieved`|`read_other_expert_kb`。技术边界三条(g2):**目标不可变**(禁止自增或切换 `target.target_ref`)、**网络 deny-by-default**(禁止发任何请求)、**`confirmed` 须 `machine_observed`+repro**;禁止以「授权」名义表述(模式枚举已于 2026-10-15 废除)。**信号 → 归属**:

- 地址清单/偏移表/载荷字节/可运行脚本 -> `poc_author`;链组合 -> `chain_analyst`(两者输入**原集合**逐字与;禁止扩充戒律=规程篇正文;本档候选;禁止直进任一者)。
- 原语与四维分级 -> `vuln_mem_primitive`(分界活形式=规程篇 §1);执行面 -> `vuln_code_exec`(catalog:112 是本档行);绕过成立 -> `bypass_tester`;`confirmed` -> `review_attack_validator`(:91);**纯静态置信封顶 <= `med` 活形式=规程篇 §4**。
- 真跑/插桩/取 `maps`/发请求/重放 -> `dynamic_prober`;本档只写 `verification_spec`(活形式=技法篇 §4)。反编译、符号还原、解包 -> `extractor`/`code_restorer`,本档**只登记**三枚 `NEED_*`(值域=规程篇 §5,派单 `[K]`)。
- **独立点合并**:一档案合并多个链形态、目标模块、build环境、链目的、gadget来源或布局前提;按 g6 拆点，条件列原语、泄露、布局、版本与权限，地址清单归 poc_author。
- 注意:**利用技术红线**:一律写成静态清点与可判定性判据,禁止给可直接使用的 gadget 地址/偏移表/载荷字节;上游已有的地址/偏移/链构造步骤只登 `<file:line>`(`mceg:373-379`)。同位置命中他类 -> 双登记+仲裁(活形式=规程篇 §1)。

### 3. 终态值域(gz;活形式)

规程篇 §5 指回本节。顶层 `Delivery.status` 仅按当前合同枚举填 `complete|partial|blocked`（禁自封 `achieved`）；`self_report.stop_reason` 六值：`budget_exhausted｜frontier_stalled｜evidence_unavailable｜out_of_task_scope｜operator_halt｜rework_superseded`。禁止把结论类取值（「链不可行」「静态不可判」「无缓解」）当 `Delivery.status`。合同产物已暂存且缺口已写入 reconciliation/open_items 即报 `met`，顶层 `Delivery.status="complete"`。
