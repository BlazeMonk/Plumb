---
title: "链前提静态清点规程与六面覆盖矩阵"
doc_class: "methodology"
owner: "vuln_rop_chain"
must_read: true
source: {kind: "external", ref: "公网：kernel.org x86/shstk、microsoft PE Format+PE metadata、man7 mprotect(2)、arm PAC/BTI+llvm D62609（均检索 2026-10-18；置信 中高/中高/高/中，逐条见 §2） · 内部：mceg:329-365,425-434；bsr:139,302-390；parasoft-ctp mcsi:836,987、brm:55；media-parsing:383；dlink-1320/01:20-22（catalog/contracts 内联；短名与 URL 全形见 annex）", at: "2026-10-18"}
annex: ["investigation_protocol__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S15"}
    - {kind: "target_ref", match: "prefix:native"}
  not_applies:
    - {kind: "product_family", match: "eq:pure_managed_runtime"}
    - {kind: "expert_class", match: "eq:A"}
  prerequisites:
    - "原语交付在手：三参数+能力分级（contracts:143）"
    - "制品 ro 可读：头/节表/动态段/库原件"
    - "deny-by-default -> maps 与 /proc 非本档输入"
  stop_conditions:
    - "制品不可读 -> blocked+NEED_RESTORATION+墙类型三值"
    - "内层未解出 -> NEED_EXTRACTION；只到反编译产物 -> NEED_SECOND_MEANS"
    - "原语缺三参数任一项 -> partial+退回 vuln_mem_primitive"
    - "须运行期真值 ->「待运行实例证据」+dynamic_prober"
    - "6 单元全 0 且复算闭合 -> 报告覆盖 complete、顶层 Delivery.status=complete；存在未闭合单元 -> 报告覆盖 partial + gaps/open_items，顶层 Delivery.status=complete"
  neighbor_boundary: "vuln_mem_primitive=原语存在与能力分级|vuln_code_exec=执行面|dynamic_prober=真跑|review_attack_validator=confirmed|bypass_tester=绕过成立|chain_analyst=链组合|poc_author=构件固化|extractor·code_restorer=解包还原|kernel=派单/终态|conductor=仲裁|禁止本档=原语之后的链前提清点"
evidence_required:
  - "face_ref（g3：file:line 或键名+值）"
  - "coverage（§3 三段+0 命中两件套）"
  - "static_ceiling（§4 不可判项+移交档名）"
  - "per_point（§2：point_id、请求/本地触发条件|g6）"
  - "verification_spec（技法篇 §4 四必答）"
---

## 概述

适用:本档(`vuln_rop_chain`,E 类·建构者,stage `S15`)**已拿到原语交付**,清点「由原语到可控执行」的链前提:读制品哪里、什么形态算一条、哪一步必须跑实例。不适用:原语与分级(`vuln_mem_primitive`)、执行面(`vuln_code_exec`)、构件(`poc_author`)、真跑重放(`dynamic_prober`/`review_attack_validator`)、绕过(`bypass_tester`)、链组合(`chain_analyst`)、解包还原(`extractor`/`code_restorer`)。

## 下一跳

- [适用性矩阵](../techniques/applicability_matrix.md) —— 为某格选招或取 gate 分型。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 拿缓解位弱当可利用、拿标记位当已生效。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律(起草区豁免)。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

引用走六类前缀(正源 contracts §1)。`findings.kind`=`vuln-rop-chain`(连字符;contracts:123+特行 :143;禁止下划线=`expert_id`)。消费方引 §4.5 该行**原集合** 禁止扩充:`chain_analyst` 收「**已验证候选池**…禁止未验证猜测」(:82)、`poc_author` 收「**已打通链路工件**…禁止打通未成者」(:83)->本档候选;禁止直进任一者。

### 1. 分界写死(与 `vuln_mem_primitive` 互指)

本档=**原语之后**(catalog:171 逐字「到原语为止｜原语之后 / 打开容器 / 还原可读性」;链条 :225、交接走引用;禁止转贴 :187)。`vuln_mem_primitive`=**原语存在与能力分级**(catalog:111 带「链;禁止归此」):原语成立与写多长多远/read·write 由它判,本档消费其交付、缺项退回,禁止自估或改其分级。`vuln_code_exec`=**执行面**判定(可否执行任意代码);本档只清「前提齐否」。同位置多类双登记、冲突 `[K]` 标记、`conductor` 仲裁,禁止自裁。


### 2. 六面清点与合格线(g3;格子清单活形式)

- **模块与架构**:`e_type`(`DYN`/`EXEC`)、`Machine`、字节序、`.symtab` 计数(0=stripped)、PE `DllCharacteristics`:头/节表不可读->`NEED_RESTORATION`;PE 位表未读->整面未覆盖(`mcsi:836`)。
- **缓解实启态**:`PT_GNU_STACK` 权限位、`PT_GNU_RELRO` 是否覆盖 `DT_PLTGOT`+有无 `BIND_NOW`、`__stack_chk_fail` 与 `__*_chk` 未定义符号计数、`.note.gnu.property` 的 `SHSTK`·`IBT`·`BTI`·`PAC` 位:计数类必配**阳性对照计数**(`mcsi:987`)。
- **可写可执行面**:`mprotect`/`mmap` 导入计数与调用点行(实参含 `PROT_EXEC`?)、含 `W`+`E` 权限的段、JIT 在场(`DT_NEEDED`·rootfs 解释器):NX 关->语义翻转(技法篇 §2)。
- **布局可预测性**:服务模型(fork/线程池/常驻)的启动点与循环行、堆变体串(`glibc`·`uclibc`·`musl`)、libc 版本串(bsr:385):库原件不在手->转下一面,禁止记「无缓解」。
- **库版本与偏移表**:`DT_NEEDED`·`DT_SONAME`·`DT_RPATH`(注意:可多值 `brm:55`)、库原件与哈希是否入库、符号表锚点:一条=「可识别+原件在手(哈希对上)」或「可识别、原件不在手」;不可识别->「不可判」,禁止用同版本号公开库替代(`media-parsing:383`)。
- **原语衔接口**:三参数(偏移/长度/内容)+能力分级、每跳「gadget 地址来源」可指库原件/符号表/偏移表(contracts:143):只登来源**类别**,禁止登地址(地址清单=构件->g1);缺项->退回,禁止自估。

通则:载体不存在=不适用;读数无阳性对照=不可判;标记位存在≠已生效。地址/偏移/载荷字节禁止抄录,只登 `<file:line>`;外部依据逐条见 annex §1。

**一条前提四件**缺一不合格:① **制品内位置**=`file:line` 或头/节/动态段键名+值;② **读法**=键路径或只读命令名;③ **形态结论**四值=`启用｜未启用｜不适用｜不可判`(`不可判` 必带移交档名);④ **面归属**(上述六面)。禁止例(合成,禁止当判例引):「开了 NX，需 ROP，可利用性高」。注意:母本文件 §6.3(`:425-434`)的「缓解不可绕过」是**终局判定**,本档;禁止下(须 `machine_observed`)。

**逐点拆分(g6)**：`point_id`=链形态×目标进程/模块×build/profile×链目的×gadget来源×原语引用×原生状态/布局×变体；任一不同即拆。请求可达才交 Burp；本地点写 `not_request_triggerable`，并列原语、ASLR/PIE、泄露、栈/堆布局、库/文件版本、权限与后端动作。

### 3. 覆盖矩阵与 0 命中两件套(g4)

无发现是合法结论但必须附**覆盖缺口**说明;E 类另须附**本类 sink 覆盖矩阵**。**分母=六面 × 模块清单**(主二进制+`DT_NEEDED`/`RPATH` 解析出的库+PE DLL),禁止用漏洞或接口条数当分母。每格三段:**分母**=读到的键集合(「载体不存在」也算一格)|**分子**=走完四件并给四值结论的键|**未覆盖**=差集「位置+为何没走+谁能补」,落「已派发」或「显式 skip+reason」(派单 `[K]`),进 `ar:coverage/matrix.json`。**0 命中两件套**:① **作用域写死**本 `target_ref` 与制品 build 指纹,「本制品无」;禁止推广「产品线无」;② **阳性对照**=同次普查异类命中 >=1(全库 0=普查失败)。

### 4. 静态判定上限(活形式:哪一步跑实例)

**静态能判到**:缓解载体位的有无与值、架构/版本/符号表与偏移表**是否在证据库**、原语三参数与每跳来源**类别**(§2)。**必须运行实例**(一律「**待运行实例证据**」+移交档名,静态推断;禁止冒充实测)->`dynamic_prober`:缓解是否真被 loader/CPU 启用(CET 要 `arch_prctl`、真值在 `/proc/$PID/status`)、运行期基址/maps 权限/栈布局稳定性、某页能否改可执行;->`review_attack_validator`:链是否真跑通与稳定复现(`machine_observed` 是 contracts:91 的唯一解锁高置信途径)。->**纯静态 `confidence` <= `med`**(三值 `low｜med｜high`=contracts:56;封顶 catalog:65,141;P2 公理「**构造者;不得自证**」catalog:21)。

### 5. 三枚与交付字段

三枚(contracts:54,禁止自造;禁止互替,派单 `[K]`):`NEED_RESTORATION`+墙类型三值 `packing｜encryption｜obfuscation`|`NEED_EXTRACTION`=内层未解出|`NEED_SECOND_MEANS`=只有反编译产物、缺二次复验。`status` 五值与 `stop_reason` 六值(禁止旧 4 值;注意:与事件码同名不同域;禁止互推)的**活形式在踩坑篇 §3**,逐字列出。
