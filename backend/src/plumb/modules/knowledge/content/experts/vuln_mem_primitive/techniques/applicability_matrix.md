---
title: "内存原语判别表（面×可控度×环境）与四级能力"
doc_class: "technique"
owner: "vuln_mem_primitive"
must_read: true
source: {kind: "vault", ref: "vault nomachine VULN-002/01:25-113,130-197 · VULN-001/01:90-130,143-146,175-217 · dlink-dap-1350/01:78,84 · 母本 memguide:297-309,329-366 · tax:399-406 · catalog:111,141,171 · contracts:123,143 · 原文见 annex B§1-§5", at: "2026-10-18"}
annex: ["applicability_matrix__source_excerpts.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
    - {kind: "stage", match: "eq:S15"}
  prerequisites:
    - "规程篇 §2 五面已清点、§3 四件已走完"
    - "归属段与长度来源行在手；崩溃态非本档输入"
  falsify_by: "任一即整篇不适用：① 纯托管且无 JNI/CGO 扩展 -> 只登五面 0 命中＋阳性对照；② 加壳或加密不可读 -> `blocked`＋`NEED_RESTORATION`，禁止凭 import 残片判级；③ 命中全属上游开源库 -> 归 `sca_analyst`；④ 需求是算 gadget 或判缓解可否绕 -> `vuln_rop_chain`；⑤ 需求是判可否执行任意代码 -> `vuln_code_exec`"
  failure_modes:
    - "沉默当缺席：某面 grep 0 就写「无原语」，缺作用域与阳性对照"
    - "见危险函数即报可利用，未核长度与 dst 大小的比较"
    - "只报崩溃、不记偏移与内容两维，`vuln_rop_chain` 无从接手"
    - "把「覆盖保存寄存器」当「控制流被劫持」（live 变量仍有效）"
    - "越权：发请求、跑插桩、算 gadget、判绕过、自封 confirmed"
evidence_required:
  - "capability_cell 四维取值＋四能力级之一（§3）"
  - "region_axis 与 env_axis 各带依据行（§1）"
  - "falsify_or_gap（证伪行或未覆盖格）"
  - "verification_spec（§5 五必答）"
validity: {as_of: "2026-10-18", review_by: "2027-04-18", target_range: "含 native（C/C++／JNI／CGO）制品或自研解析器的目标；纯托管且无 native 扩展者先天不适用，只出覆盖缺口"}
---

## 概述

适用:本档(`vuln_mem_primitive`,`本地可写`)已按规程篇 §2 清点五面后,为某格**选招、定能力级或证伪某招**。不适用:清点与四件合格线(规程篇)、链构造与缓解绕过(`vuln_rop_chain`)、可否执行任意代码(`vuln_code_exec`)、真跑触发(`dynamic_prober`)、`confirmed`(`review_attack_validator`)、脚本固化(`poc_author`)、链组合(`chain_analyst`)。

## 下一跳

- [调查规程](../methodology/investigation_protocol.md) —— 取五面格子清单、四件合格线与三枚标记值域时。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 被指「崩溃即原语」或「覆盖即控制流」时。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律与申报口径。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

B§n = annex 册;六类前缀(正源 contracts §1)。注意:**四能力级是本档折算**(上游只有「高／中／低／待动态确认」初判措辞与台账的「崩溃级」)禁止冠「母本」。

### 1. 两轴值域(先定轴再选招)

**可控度轴 4 值**:`长度直接可控`(长度来自输入且与 dst 大小无比较)|`内容受限可控`(字节集被格式串/编码/字符空间约束)|`仅门控可达`(输入只决定是否走该分支)|`不可控`(长度与内容均常量或已校验)。**环境轴 4 值**:`fork-per-request`(每请求新进程)|`常驻多线程`|`常驻单线程`|`嵌入式弱缓解`。两轴;禁止留空:轴不成立 -> 本格分母 0 写死理由;禁止凭公网通识填。**五面**=规程篇 §2 禁止另列。

### 2. 判别表(五面;判例 B§1–§3)

| 招(面) | 适用信号 | 前置 | `falsify_by` | `failure_modes` |
|---|---|---|---|---|
| 栈与定长缓冲 | 拷贝/格式化点 dst 在栈帧;长度与该 dst 大小**无比较** | 环境轴已定;返回地址偏移可数出 | dst 尺寸 >= 输入上限(上游请求体闸门可作上限证据);或已有 `snprintf`/长度检查行 | 见 `strcpy` 即定可用;把**保存寄存器**被覆盖当返回地址被覆盖 |
| 堆生命周期 | dst=malloc/new 返回;同函数内有**分配点与释放点**两处且中间有写入 | 邻接 chunk 布局可静态推(连续分配 -> 相邻) | 写入前有初始化行;或释放后指针置 NULL 且后续无解引用 | UAF/double-free 直接下定论(母本明写「难纯静态确认」);只看分配点不看释放点 |
| 算术到长度 | 算术结果流入 malloc/memcpy/read 的长度位 | 参与算术的两端至少一端可追到输入 | 算术结果被显式 clamp 或经溢出检查内建 | 把「有整数溢出」当漏洞本身(未用作长度即无害) |
| 格式化串 | 首参是**变量**而非字面量 | 首参污点可追到 Source 四类之一 | 首参是编译期字面量;或该 sink 只接受固定 fmt | 见 `printf` 即报;把日志库固定 fmt 的包装当变量 fmt |
| 映射与共享内存 | 映射区尺寸或权限位与写入长度不匹配;共享段跨进程写 | 注意:本地判例 0 -> 只出缺口行 | 制品内无 mmap/shm 调用点(给检索证据)-> **本格分母 0 写死** | 凭公网通识写「一般都有共享内存风险」;把堆技术里的 mmap 失败当边界缺陷 |

### 3. 四能力级与四维取值(gate 可断言;B§2)

**四维**(`capability_cell` 必填)=`可写字节数`|`可控偏移`|`可控内容`|`可重复触发`。取值只给「已静态证到的行号」或「**待运行实例证据**」+移交 `dynamic_prober`;禁止猜测填值。四级导出:

- `未证` = `region_and_bounds` 或 `taint_path` 缺 -> 只作候选;禁止进分级。
- `崩溃级` = 落点确定、可稳定致崩溃,但偏移或内容不足以改写有意义目标(台账形态「DoS（未 weaponize）」即此级);**低预算;禁止直接降级**(B§4)。
- `受控写级` = `可控偏移` 与 `可控内容` 对**某目标字节范围**成立、落点是数据或元数据(邻接 chunk 头、结构字段、GOT);控制流是否被劫持未证。
- `控制流级` = 目标范围含返回地址或函数指针,且 `可控内容` 允许写出**规范地址**;写不出 NUL -> 覆盖后是非规范地址、执行即 #GP -> 只能停在 `崩溃级`(该约束静态可判,B§2)。

**两条必须一并给**:① 崩溃点与越界写点是否同处(不同处 -> 中间有别的失败路径,须写明「抵达 ret 前是否被抢先崩溃」);② **原语级;禁止可利用级**:控制流级只证「哪几个字节归攻击者」,能否稳定执行由 `vuln_rop_chain`/`vuln_code_exec` 判。

`gate 断言分型`:`evidence_ref` 核四维各带行号或缺口串、`region_and_bounds` 与 `taint_path` 非空;`manual` 核四级逐格 met/unmet、0 命中带作用域与阳性对照、五必答齐、无发请求或 confirmed 字样。

### 4. 档边界(本档特有)

越权与归属的**单一活形式在踩坑篇 §2**,本节只补本档特有的三条:① 读缓解位(canary/PIE/NX/RELRO/ASLR)**只作四维输入**,判「能否绕过」;禁止本档(归 `vuln_rop_chain`);② 跑 ASAN/gdb/fuzz/core 取证;禁止本档 -> `dynamic_prober`;③ **纯静态 `confidence` <= `med`**(`catalog:141`),`confirmed` 须 `machine_observed`+repro -> `review_attack_validator`。`forbidden` 全清单见 AGENTS.md:11,kernel 强制,命中即作废。

### 5. `verification_spec` 五必答(活形式;g5/g6)

逐点(g6)：请求或本地输入按实际路由/符号构造；有状态或并发用编号序列；本地列格式、偏移、长度、校验、路径、状态与权限；独立面/实例/函数/向量/机制/前提拆点。

① **落点**:目标区与归属段、边界值来源行、已证到的偏移数,只给静态可数的量。② **四维现状**:逐维给行号或「**待运行实例证据**」+移交 `dynamic_prober`。③ **预期差异**:良性同形输入应正常返回、越界输入应在**哪一指令**失败(`ret`/`free`/解引用);非差分写 `CTRL: N/A（single-observation）`。④ **必做对照**:同次普查阳性对照面(该制品异类 sink >=1)+长度阈值上下成对样本(触发/不触发),写明进程模型决定是否可反复打。⑤ **留给对方定的**:是否真崩、崩在哪、堆布局可否重复、缓解是否生效、能否稳定执行 ->「**待运行实例证据**」+移交 `dynamic_prober`(执行)与 `vuln_rop_chain`(链);禁止自证、禁止自跑插桩。
