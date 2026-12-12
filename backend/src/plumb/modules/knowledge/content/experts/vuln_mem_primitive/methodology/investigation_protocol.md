---
title: "内存读写原语 sink 清点规程与五面矩阵"
doc_class: "methodology"
owner: "vuln_mem_primitive"
must_read: true
source: {kind: "vault", ref: "vault nomachine VULN-001/01:3,90-146 · VULN-002/01:5-55,82-113 · dlink-dap-1350 VULN-001/01:36,78,84 · 母本 memguide:54-101,113-190,297-319 · tax §N:399-406,507,559 · catalog:111,141,171,190 · contracts:5,54,55,123,143 · 短名与原文见 annex", at: "2026-10-18"}
annex: ["investigation_protocol__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
    - {kind: "stage", match: "eq:S15"}
  not_applies:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "product_family", match: "eq:no_native_component"}
  prerequisites:
    - "native 制品或 JNI/CGO 扩展源码 ro 可读"
    - "台账本类行与架构模型可读，可定 sink 面归属"
    - "deny-by-default -> 崩溃态与堆布局非本档输入"
  stop_conditions:
    - "制品加壳/加密 -> blocked＋NEED_RESTORATION＋墙类型三值"
    - "内层未解出 -> partial＋NEED_EXTRACTION"
    - "UAF/double-free/堆布局须 ASAN 或 core 定论 -> partial＋NEED_SECOND_MEANS＋移交 dynamic_prober"
    - "命中落在原语之后 -> 双类申报＋移交 vuln_rop_chain"
    - "6 单元全 0 且复算闭合 -> 报告覆盖 complete、顶层 Delivery.status=complete；存在未闭合单元 -> 报告覆盖 partial + gaps/open_items，顶层 Delivery.status=complete"
  neighbor_boundary: "vuln_rop_chain＝链与缓解绕过｜vuln_code_exec＝可否执行任意代码｜dynamic_prober＝运行期取证｜review_attack_validator＝confirmed｜extractor·code_restorer＝解包还原｜poc_author＝脚本固化｜chain_analyst＝链组合｜bypass_tester＝绕过成立｜sca_analyst·intel_scout＝上游库｜kernel·conductor＝派单仲裁｜禁止本档＝到原语与分级"
evidence_required:
  - "sink_row 含 file:line（g3）"
  - "taint_path（g3）"
  - "region_and_bounds 四件（§3）"
  - "capability_cell（§2）"
  - "coverage_statement 三段（§4）"
  - "verification_spec（技法篇 §5）"
---

## 概述

适用:本档(`vuln_mem_primitive`,E 类,`本地可写`)清点 native(C/C++/JNI/CGO)制品里的内存读写缺陷,结论止于「原语是否存在＋能力分级」。不适用:链构造与缓解绕过(`vuln_rop_chain`)、可否执行任意代码(`vuln_code_exec`)、真跑触发或重放(`dynamic_prober`)、`confirmed`(`review_attack_validator`)、还原解包(`extractor`/`code_restorer`)、脚本固化(`poc_author`)、链组合(`chain_analyst`)。

## 下一跳

- [适用性矩阵](../techniques/applicability_matrix.md) —— 取两轴值域、四能力级与 `verification_spec` 五必答时。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 报候选行或写 0 命中**之前**自查时。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律与申报口径。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

六类前缀(正源 contracts §1)。注意:**码空间隔离**:母本 §1.1/§6.3/§10.2 编号、taxonomy §A–N、`PITFALLS.md` 踩坑号全是**上游码空间**;SAML 向量号与 stage 值域 `S1–S16`、踩坑号与母本 deployability 层 `{P1,P2,P3,P4,P9}` 各**同字不同域** -> 禁止裸引,写「母本 §n 第 x 项」。本档面名与级名全为语义名。

### 1. 分界写死:到原语为止

`catalog:111` 本档=「native 缺陷→读/写原语证明;链;禁止」(上游原文如此)、`:171` 裁决行=「到原语为止／原语之后」。判据:结论止于「哪个字节被谁写／能写几字节／偏移与内容可不可控／可否重复触发」(四维活形式=技法篇 §3)-> 本档;一算 gadget 地址、堆喷布局或缓解可否绕 -> `vuln_rop_chain`。同位置双类照常双登记 -> `[K]` 标冲突、`conductor` 仲裁;禁止自裁。**上游库排除**判据的活形式在踩坑篇 §1(母本 `:317-318`)。

### 2. 五面清点面(覆盖矩阵格子清单,投影;g4)

分母=**五面 × native 制品实例**(每 ELF/PE、JNI `.so`、CGO 目标各一行;同函数多 sink 各一行)。sink 签名=母本 §2.1.1–2.1.4+ `taxonomy:403,559`;禁止重列。

| 面 | 算一条 | 0 命中要证 |
|---|---|---|
| 栈与定长缓冲 | 拷贝/格式化点 dst 在栈帧(`:129-133`)或长度与该 dst 大小**无比较**;off-by-one(`strncpy` 未补 `'\0'`、`<=` 边界、末位补零)**逐条另算** | 列读过的制品与 import 表;**单调用点也记**(单点;禁止当零命中) |
| 堆生命周期 | 越界写 chunk(dst=malloc/new 返回,`:131`)|UAF(`:140`)|double-free(`:141`)|类型混淆(`:142`)|未初始化即读或作指针/长度(`:143`);**分配点与释放点各给 file:line** | 无 malloc/free 调用点,或已读全部并给生命周期结论 |
| 算术到长度 | 算术结果被用作 malloc/memcpy/read 长度且无溢出检查(`:153-156`) | 长度参数来源链已读,逐个给常量或已校验 |
| 格式化串 | `printf`/`sprintf`/`fprintf`/`syslog`/`snprintf` 首参是**变量**非字面量(`:166`) | 逐调用点给首参形态;字面量即「已否证」 |
| 映射与共享内存 | 映射区尺寸或权限位与写入长度不匹配;共享段写入方/消费方边界 | 注意:**本地判例 0 命中**(`shm_open`/`shmget`/`MAP_SHARED` 均 0)-> 只登缺口;禁止凭公网通识填格、禁止外推 |

**托管语言**:纯托管可下「无内存破坏 sink」短结论(`taxonomy:507`),仍须给 JNI/CGO 检索证据;vault `02-Java框架漏洞/` 检索 **0 命中** -> **覆盖缺口**非否证。

### 3. 一条的合格线(四件缺一不可;g3)

四件(`contracts:123,143`):① `location`=sink 点 `file:line`(stripped 给重建名+偏移);② `region_and_bounds`=被写/读区**归属段**(栈帧/堆 chunk/全局或 `.bss`/映射区)+边界值来源行(分配尺寸或数组声明)+长度来源(长度字段/`Content-Length`/条目数/算术结果);③ `taint_path`=Source→sink,Source 只取母本 §2.2 四类(协议字段/HTTP header 值/文件内容/JSON-XML 字段,`:173-176`);④ `capability_cell`=技法篇 §3 四能力级之一+四维取值。**逐点拆分(g6)**：`point_id`=面×实例×函数/块×输入向量×机制×地址布局×变体；任一不同即拆。触发按契约选；本地点列符号/约定、输入格式与偏移、分配/布局、状态、地址前提与权限。
**判不出的不自采**:崩溃是否真发生、堆布局可否重复、UAF 是否真触发、缓解是否生效 ->「**待运行实例证据**」+移交 `dynamic_prober`(母本 `:146`)。

### 4. 覆盖矩阵与 0 命中三要件(g4 活形式)

无发现是合法结论但必须附**覆盖缺口**说明;E 类另须附**本类 sink 覆盖矩阵**。每格三段:**分母**=读过的制品与行集|**分子**=走完 §3 四件,结论只 **候选/已否证/待定档**(禁止「看过」充数;否证带 `falsify_by`+行号)|**未覆盖**=逐项「位置＋没走原因＋谁能补」→「已派发」或「skip＋reason」(`[K]`),入 `ar:coverage/matrix.json`。**0 命中三要件**:① **作用域写死**到本 `target_ref`/制品;② **阳性对照**=同一次普查命中异类 >=1(同制品命中命令面而内存面 0 -> 有效;全库 0=普查失败);③ **制品可读已证**——加壳或只有发行说明者;禁止当否证(属【缺失陈述】,登 `NEED_RESTORATION`/`NEED_EXTRACTION`)。

### 5. 停止、标记与移交(g1)

三枚(`contracts:54`;禁止自造互替):`NEED_RESTORATION`=墙未拆+墙类型 `packing｜encryption｜obfuscation`/`NEED_EXTRACTION`=内层未解出/`NEED_SECOND_MEANS`=已引反编译产物但缺二次复验手段。顶层 `Delivery.status` 仅按当前合同枚举填 `complete|partial|blocked`（禁自封 `achieved`）;`stop_reason` 六值=`budget_exhausted｜frontier_stalled｜evidence_unavailable｜out_of_task_scope｜operator_halt｜rework_superseded`。`findings.kind`=`vuln-mem-primitive`(`contracts:143`,禁止下划线那是 `expert_id`),交付字段引 `contracts:123` 本类行**原集合** 禁止扩充。构件(sink 清单、能力行、`verification_spec`)**只在本任务 lab 实例内产出**;禁止落库外或跨任务复用;`verification_spec` 五必答活形式在技法篇 §5。**纯静态 `confidence` <= `med`**(`catalog:141`);`confirmed` 须 `machine_observed`+repro -> `review_attack_validator`。母本 §6.3 止损判定;禁止当 `Delivery.status`;禁止母本状态词(`BLOCKED:*`/`DONE_NO_RCE`)当 `Delivery.status`。
