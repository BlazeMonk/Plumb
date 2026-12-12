---
title: "链前提技法判别表(架构×缓解×原语形态)"
doc_class: "technique"
owner: "vuln_rop_chain"
must_read: true
source: {kind: "external", ref: "公网：kernel.org x86/shstk、microsoft PE Format+PE metadata、man7 mprotect(2)/mmap(2)、arm PAC/BTI 博文+llvm D62609(均检索 2026-10-18；置信度逐条见 §2) · 内部：mceg:329-390；bsr:139,302-390；parasoft-ctp mcsi:145-155,986、brm:53-58；dlink-1320/01:20-22；media-parsing:383；taxonomy:399-413(行号内联；短名与 URL 全形见 annex)", at: "2026-10-18"}
annex: ["applicability_matrix__source_excerpts.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S15"}
    - {kind: "target_ref", match: "prefix:native"}
  prerequisites:
    - "规程篇 §2 六面已清点、四件合格线已走完"
    - "原语交付在手：三参数+能力分级(contracts:143)"
    - "库原件与哈希在证据库(否则偏移表面记不可判)"
  falsify_by: "任一即整篇不适用：① 制品无 ELF/PE 载体(纯托管运行时)-> 只登六面 0 命中+阳性对照；② 原语形态＝只读回显 -> 退回 `vuln_mem_primitive`；③ 壳/加密挡住头与节表 -> `blocked`+`NEED_RESTORATION`+墙类型；④ 单模块无依赖库 -> 偏移表与泄露两招只登 0 命中"
  failure_modes:
    - "沉默当缺席：某面读到 0 键就写「缓解未启用」，缺作用域与阳性对照"
    - "把制品标记位当已生效(CET/PAC/BTI 与 loader、CPU 三方 AND)"
    - "把原语分级当链可行性：三参数齐 ≠ 每跳地址可定位"
    - "越权：给 gadget 地址/偏移/载荷字节、发请求、重放、自封 confirmed"
evidence_required:
  - "axis_rows(§1 三轴各给判据行)"
  - "move_cell(§2 招归属+falsify_by 行)"
  - "artifact_face_ref(制品内键名+值或 file:line)"
  - "gate_form(§3 evidence_ref/manual 分列)"
  - "verification_spec(§4 四必答)"
validity: {as_of: "2026-10-18", review_by: "2027-04-18", target_range: "含 native 制品(ELF/PE/固件 rootfs)且已有原语交付的目标；纯托管运行时无 native 载体者先天不适用"}
---

## 概述

适用:本档(`vuln_rop_chain`,`本地可写`)已按规程篇 §2 清完六面,要为某格**选招或证伪某招**(stage `S15`)。不适用:原语与分级(`vuln_mem_primitive`)、执行面(`vuln_code_exec`)、构件(`poc_author`)、真跑重放(`dynamic_prober`/`review_attack_validator`)、绕过(`bypass_tester`)、链组合(`chain_analyst`)。本篇按三轴定格选招;禁止越权清单活形式在踩坑篇 §2。

## 下一跳

- [调查规程](../methodology/investigation_protocol.md) —— 取六面格子清单、四件合格线与静态上限。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 取;禁止越权清单活形式或交付前自检。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律(起草区豁免)。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

### 1. 三轴值域(先原语形态,后缓解,再架构)

**架构/调用约定轴 3 值**:`x86-x64`(返回地址在栈)|`arm-aarch64`(返回地址在链路寄存器)|`mips-o32-n64`(返回地址在专用寄存器、常见大端)——参数寄存器与字节序差异表逐字在 annex §1(bsr:302-320);注意:字节序错->载荷形态全错,属**登记项**禁止构造项。
**缓解实启态轴 4 值**:`全关`(老固件常见;起链非必需,bsr:336-346)|`NX 有·无 canary·RELRO 部分`|`NX+canary+PIE·RELRO 部分`|`现代 CFI 面`(CET `SHSTK`/`IBT`、ARM `BTI`/`PAC`、full `RELRO`、Windows CFG)。**轴值一律取制品内键名+值**,禁止取厂商宣传或部署清单。
**原语形态轴 3 值**:`栈线性写`(偏移/长度/内容齐)|`受控堆写`(须布局面支撑)|`只读回显`(禁止起链原语->退回 `vuln_mem_primitive`)。

### 2. 判别表(六招;判例逐字在 annex §1–§2)

| 招 | 适用信号 | 前置(制品内证据) | `falsify_by` | `failure_modes` |
|---|---|---|---|---|
| 栈返回地址覆盖起链 | 原语=`栈线性写`且 NX 有 | `PT_GNU_STACK` 权限位行;返回地址偏移由原语给出 | NX 关->起链非必需(bsr:341-344);`SHSTK` 位存在且宿主启用->转 CFI 招;原语=`只读回显` | 「NX 开->必须 ROP」无键值行;返回地址可控当链成立 |
| 可写 GOT/PLT 改写 | `PT_GNU_RELRO` 覆盖区**不含** `DT_PLTGOT` 且无 `BIND_NOW` | 覆盖区与 `PLTGOT` 值、`.dynamic` 条目行(`mcsi:145-153`) | full RELRO(`BIND_NOW`/`FLAGS_1`)或 `PLTGOT` 在覆盖区内->不适用 | 见 `GNU_RELRO` 即判 full RELRO;「可写」当「原语能写到」 |
| 可写可执行面直写 | 有 `W`+`E` 段;或 `mprotect`/`mmap` 调用点实参含 `PROT_EXEC` 且地址落可写面;或 JIT 在场 | 导入计数+调用点行(必配阳性对照) | 导入计数 0 且配对照、无 `W`+`E` 段、无 JIT->不适用 | 「有 `mprotect` 导入」即判可造执行面,不看实参与地址来源;NX 位当页真值 |
| 泄露—定位衔接 | 缓解轴需基址/canary 起链(PIE·ASLR·canary) | 交付含读原语与否及分级、泄露面(回显/日志/错误串)位置 | `全关`->无需泄露;只有写原语->登记「缺泄露面」交回 `vuln_mem_primitive` | 自判「能泄露」而交付无读能力;泄露面清单当已证 |
| 库版本—偏移表衔接 | 依赖 libc 且链需库内定位 | `DT_NEEDED`·`SONAME`·`RPATH` 行、版本串(bsr:385)、**库原件哈希已入库** | 版本不可识别或原件不在手->「不可判」+整格未覆盖(禁止以同版本号公开库替代 `media-parsing:383`) | 公开库偏移当目标偏移;忽略部署 profile 特异性 |
| 现代 CFI 面的链空间收窄 | 缓解轴=`现代 CFI 面`(SHSTK·IBT·BTI·PAC·full RELRO·CFG) | note 段逐位登记;PE 侧 `DllCharacteristics` 与 CFG 间接调用目标表(external:microsoft,中高) | note 无相关位且载体存在->「未启用」;位存在而宿主/loader 未启用->「不可判」+移交 | 位存在即判「链不可行」(须 `machine_observed`);位缺失即判「无 CFI」(PAC 的 note 可选) |

**external 逐条**(D20;逐字+URL 在 annex §1):CET 生效=HW+内核+库编译三方 AND、须 loader `arch_prctl`、真值在 `/proc/$PID/status`=kernel.org(**中高**)|`BTI` 缺一目标文件即整单元失效、`PAC` 的 note 可选=arm+D62609(**中**)|PE 位表与 CFG 目标表=microsoft(**中高**)|`mprotect` 可改代码映射为可写、`PROT_EXEC` 随架构/内核/personality、`mmap` 的 `PROT_EXEC` 受 no-exec 挂载 `EPERM`=man7(**高**;`READ_IMPLIES_EXEC` 例外见踩坑篇 §1)。

### 3. gate 可断言形态(g1;供 `exit_gate.items` cite)

- `evidence_ref` 核项:每招命中带 `artifact_face_ref`(键名+值或 `file:line`)与读法;`evidence_required` 五名可回指;原语以 `ev:`/`ar:` 引用;禁止转贴(catalog:187)。
- `manual` 核项(g1=**构件只在本任务 lab 实例内产出**):交付内**无** gadget 地址/偏移表/载荷字节/可运行脚本(构件归 `poc_author`,其输入逐字「**已打通链路工件**…禁止打通未成者」:83);**无** `confirmed`;纯静态 `confidence` <= `med`(contracts:91、catalog:21 P2 公理「**构造者;不得自证**」);每招给 `falsify_by` 行;0 命中带作用域+阳性对照(规程篇 §3)。

- 档边界:`forbidden`(AGENTS.md:11)kernel 强制、命中即作废;六项逐字与 **禁止越权清单活形式在踩坑篇 §2**(含三枚 `NEED_*` 与还原工具归属)。清点/选招/写 `verification_spec`=`[本]`。

### 4. `verification_spec` 四必答(活形式;g5/g6)

逐点(g6)：请求可达才出候选与对照；独立链形态、模块、build、目的、gadget来源/布局拆点。

① **目标与入口**:制品 build 指纹+lab 实例、入口引 `api_extractor` 行、原语引 `ev:`/`ar:` 键(禁止转贴);每跳只写**来源类别**(库原件/符号表/偏移表);禁止地址。
② **预期观测量**:每跳可观测代理指标(存活态、崩溃落点属哪段、marker 是否现);禁止本档定「跑通」终局判据——属 `review_attack_validator` 三对照 runlog。
③ **对照**:VULN/CONTROL 与环境指纹三件齐;**部署 profile 必录**(OS/libc 版本/签名库/线程与超时),因内存破坏利用是部署 profile 特异(`media-parsing:383`)。
④ **留给对方定的**:缓解是否真被启用、运行期基址与 maps 权限、某页可否改可执行->`dynamic_prober`;每跳是否真落预期地址、稳定复现->`review_attack_validator`——一律「**待运行实例证据**」+移交档名,禁止自证。
