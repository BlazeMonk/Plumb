---
title: "内存原语误判自查:八族信号与越权清单"
doc_class: "pitfall"
owner: "vuln_mem_primitive"
must_read: true
source: {kind: "retro", ref: "靶档 PITFALLS（母本仓）actfax:37-40 · atvise-scada:90-92 · vault nomachine VULN-001/01:143-146,175-180,204-206 · VULN-002/01:8,96-113,162-208 · dlink-dap-1350/01:78,84,126 · 母本 memguide:146,158,309,311-319 · tax:507 · catalog:111,112,141,171 · contracts:54,55,143 · AGENTS.md:11 · 原文见 annex C§1-§8", at: "2026-10-18"}
annex: ["known_misjudgments__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
    - {kind: "stage", match: "eq:S15"}
  misjudge_signals:
    - "结论从危险函数名起笔，或报了算术溢出却未证「算术 → 长度」数据流"
    - "触发条件写成长度阈值，未做「长输入不崩／短输入崩」反向核查"
    - "保存寄存器被覆盖即当返回地址被覆盖，或写「内容完全可控」而未证字节集（能否写出 NUL）"
    - "只报崩溃与 CWE 号，四维取值缺失；或分配器完整性检查当良性 abort"
    - "同函数多处缺陷合并成一条，或同一 sink 两条独立路径拆成两条漏洞"
    - "UAF/double-free/堆布局/崩溃概率被写成静态定论"
    - "缺陷落在链接的上游开源库却记成产品自研 0-day；或 fork 封装层当上游原版"
    - "0 命中行无作用域与阳性对照；制品加壳或只有发行说明仍写「无内存破坏面」"
    - "文中出现发请求、跑插桩或取 core、算 gadget 偏移、判绕过、下 confirmed、自封 achieved"
  contrast_ref:
    - "experts/vuln_mem_primitive/methodology/investigation_protocol"
    - "experts/vuln_mem_primitive/techniques/applicability_matrix"
    - "vuln_rop_chain"
    - "vuln_code_exec"
    - "dynamic_prober"
    - "review_attack_validator"
    - "bypass_tester"
    - "extractor"
    - "code_restorer"
---

## 概述

适用:本档(`vuln_mem_primitive`,E 类,`本地可写`)报候选行、定能力级或写 `status` **之前**的自查负样本;被指「危险函数即报漏洞」「崩溃即原语」「覆盖即控制流」时按族处置。不适用:他档误判、真跑插桩后的结论判读、原语能否组成稳定利用的裁决。自查信号=frontmatter `misjudge_signals` 九条(1–8 对应 §1 八族,第 9 条对应 §2)。

## 下一跳

- [调查规程](../methodology/investigation_protocol.md) —— 取五面分母、四件合格线与 0 命中三要件时。
- [适用性矩阵](../techniques/applicability_matrix.md) —— 取四能力级导出条件、两轴值域与五必答时。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律与申报口径。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

C§n = annex 册;六类前缀(正源 contracts §1)。注意:八族族名是本档语义名(禁止字母数字码);`PITFALLS.md` 踩坑号属**靶档本地域**,禁止与母本 deployability 层 `{P1,P2,P3,P4,P9}` 混引。

### 1. 八族误判(误判信号 → 合格 → 处置)

| 族 | 怎么知道自己在踩 | 正反对照与处置 |
|---|---|---|
| 危险函数与算术溢出即报漏洞 | 从函数名起笔、无「长度与 dst 大小有无比较」行号;或报算术溢出无「算术 → 长度」坐标 | 禁止「native 二进制看到 strcpy/sprintf 就认为可利用」——靶档踩坑明写「实际可能无可控输入到达、有边界检查、ASLR/DEP 阻挡」(C§1);禁止母本:「整数溢出**本身不是漏洞**，只有当溢出结果被用作**内存操作长度**（malloc / memcpy / read）时才 → 内存破坏」(C§7);反向:禁止因「仅单调用点」判无该面(单点是 ROI 判据)。给长度来源行+比较行+算术点行(规程篇 §3);面照记、级降 `未证` |
| 长度即触发器 | 触发条件写成长度阈值,未做「长输入不崩／短输入崩」反向核查 | 禁止把 2000 字节长字段当触发器;真触发器是**门控命中+扫描越过缓冲末尾无上界**,长字段反而 0/5 崩溃(C§2)。写「门控＋哪个循环无上界」,长度只作 `可写字节数` |
| 覆盖即控制流(含内容不设限) | 只证返回地址被覆盖而未证执行**抵达**它;或只写「内容完全可控」而无字节集证据 | 禁止溢出改的是**保存寄存器**而 live 变量仍有效 -> 循环继续、下一次访问先崩(堆 SIGABRT 抢在 `ret` 前,C§3);禁止忽略格式串尾缀与 `%s` 遇 NUL 截断 -> 写规范地址须含 NUL、含 NUL 就写不到返回地址(互斥,C§5)。写明能否抵达及条件、给格式串/编码行与能否写 0x00;有一不成立即降 `受控写级` |
| 崩溃即原语 | 只报崩溃与 CWE 号、四维缺 | 禁止分配器完整性检查当良性 abort(原文区分「真实检测(可堆风水利用)」与保守 abort,C§4);禁止「DoS（未 weaponize）」写成 RCE-capable。四维逐维给行号或「**待运行实例证据**」+移交 `dynamic_prober` |
| 同函数即同漏洞 | 一个函数多处缺陷被合并成一条,或同一 sink 两条路径被拆成两条漏洞 |独立四问(C§6):sink 同处?触发式同式?影响同类?**修一个是否修另一个**;有一不同 -> 各记一行。禁止因同函数就合并(堆写与栈写是两漏洞) |
| 静态即定论 | UAF/double-free/堆布局/崩溃概率写成静态结论 | 禁止母本明写 UAF/double-free「难纯静态确认」(C§7);禁止把约 90% 崩溃率当静态可算;禁止用推断压过实测(原判例的证伪方推断被数据推翻)。一律「**待运行实例证据**」+移交 `dynamic_prober` |
| 上游库当自研 | 缺陷点或崩溃帧落在链接的上游库却记成产品自研 0-day |三判(C§8):落在上游原版 -> 排除并标「上游 XX 库，排除」;落在**自研封装层或 fork 修改** -> 只分析改的部分;版本情报 -> `sca_analyst`。反例向把封装层当上游原版而漏掉 |
| 0 命中当否证 | 0 命中行无作用域与阳性对照;或制品不可读仍写「无内存破坏面」 |三要件(规程篇 §4):作用域写死、同次普查命中异类 >=1、**制品可读已证**。加壳或只有发行说明 ->【缺失陈述】+`NEED_RESTORATION`/`NEED_EXTRACTION`。纯托管可下「无内存破坏 sink」短结论但须给 JNI/CGO 检索证据(`tax:507`)禁止「本资产无」外推「产品线无」 |
| ⑨ 独立点合并 | 一档案合并多个面、实例、函数/块、输入向量、机制或前提；缺完整请求/本地条件 | 按g6拆点；请求分文件，本地点列输入、布局、状态、地址与权限。 |

### 2. 档边界与;禁止越权清单(单一活形式;g2)

规程篇 §1 与技法篇 §4 指回本节。`forbidden`(AGENTS.md:11)kernel 强制,命中即作废;禁止以「为了闭环」正当化。技术边界三条(g2):**`target.target_ref` 不可变**、**网络 deny-by-default(本档;禁止发任何请求)**、**`confirmed` 须 `machine_observed`+repro**;禁止以「授权」名义表述(模式枚举已于 2026-10-15 废除)。**信号 → 归属**:

- 真跑插桩/ASAN/gdb/core/fuzz/发请求或重放 -> `dynamic_prober`;本档只写 `verification_spec`(技法篇 §5)。
- gadget 地址计算、ROP 链步骤、堆喷布局、缓解可否绕过 -> `vuln_rop_chain`(`catalog:112`);「可否执行任意代码」-> `vuln_code_exec`。
- 绕过是否成立 -> `bypass_tester`;`confirmed` -> `review_attack_validator`;**纯静态 `confidence` <= `med`**(`catalog:141`)。
- 链组合 -> `chain_analyst`;脚本固化 -> `poc_author`;反编译、符号还原、解包 -> `extractor`/`code_restorer`,只登三枚标记(值域=规程篇 §5 禁止自造互替),派单 `[K]`。
- 同位置命中他类 -> 双登记、`[K]` 标冲突、`conductor` 按 catalog §3.2 仲裁(`catalog:171`:本档=「到原语为止」)禁止自裁。

### 3. 终态与自检(gz)

交付前逐条自检 `g1`/`g2`/`gz`：合同产物已暂存且缺口已写入 reconciliation/open_items 即报 `met`，顶层 `Delivery.status` 填 `complete`，禁止自封 `achieved`。「已否证」/「待定档」/四能力级是**结论类**取值，禁止当 `Delivery.status`。无发现是合法结论，但须在覆盖矩阵中说明核查作用域与排除依据。
