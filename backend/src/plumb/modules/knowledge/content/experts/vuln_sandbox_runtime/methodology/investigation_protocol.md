---
title: "运行环境沙箱边界差集清点规程与八面矩阵"
doc_class: "methodology"
owner: "vuln_sandbox_runtime"
must_read: true
source: {kind: "vault", ref: "本项目 vault/制品原件/catalog/contracts 与历史 annex", at: "2026-10-22"}
annex: ["investigation_protocol__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  not_applies:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "product_family", match: "eq:no_runtime_boundary_layer"}
  prerequisites:
    - "边界声明可读：编排原件／发行物内 conf／LSM profile"
    - "workdir ro 可 grep；台账本类行与 ctl: 供给可读"
    - "deny-by-default -> 运行期实况非本档输入"
  stop_conditions:
    - "墙不可读 -> blocked＋NEED_RESTORATION＋墙类型三值"
    - "内层未解出 -> partial＋NEED_EXTRACTION"
    - "须运行期态 -> partial＋NEED_SECOND_MEANS＋移交 dynamic_prober"
    - "命中属进程内策略 -> 双类申报＋移交 vuln_sandbox_app"
    - "6 单元全 0 且复算闭合 -> 报告覆盖 complete、顶层 Delivery.status=complete；存在未闭合单元 -> 报告覆盖 partial + gaps/open_items，顶层 Delivery.status=complete"
  neighbor_boundary: "vuln_sandbox_app＝进程内策略｜bypass_tester＝bypass-trace｜dynamic_prober＝运行期取证｜review_attack_validator＝confirmed｜vuln_code_exec·vuln_file_access＝逃逸后利用｜chain_analyst＝链｜deployment_engineer·ops_fleet_engineer＝起环境｜extractor·code_restorer＝解包还原｜kernel·conductor＝派单与仲裁｜禁止本档＝OS/运行时边界差集"
evidence_required:
  - "boundary_row（g1）"
  - "gap_row 含前提态（g1）"
  - "theory_path＝七族之一（g2）"
  - "sink_row_ref（g4）"
  - "family_cell（§2 八面）"
  - "verification_spec（技法篇 §5）"
  - "coverage_statement（§4 三段）"
  - "per_point：层、边界机制、族、前提态和触发条件（§3）"
---

## 概述

适用:本档(`vuln_sandbox_runtime`,E 类,`本地可写`)清点容器/VM/JVM/wasm 里由**内核与运行时机制**实施的边界,产**边界差集模型**与覆盖矩阵。不适用:进程内解释器与模板/插件策略(`vuln_sandbox_app`)、判逃逸成立、逃逸后利用、链组合、脚本固化、解包还原、起环境。

## 下一跳

- [适用性矩阵](../techniques/applicability_matrix.md) —— 取七族族表、逐招 `falsify_by` 与四必答时。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 报差集行或写 0 命中**之前**自查时。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律与申报口径。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

六类前缀(正源 contracts §1)。vault 外部研究=**个人笔记**,只作线索;禁止当 primary。A/B/C=annex 册。

### 1. 分界写死(g3;g3 投影

`cat:109` 本档=JVM/container/seccomp/AppArmor/vm/wasm **边界差集**(A§1),`:110` 隔壁档=模板/脚本引擎/表达式白名单/插件沙箱(进程内策略)。判定:边界由**内核或运行时机制**实施(§2 八面)-> 本档;由**应用内策略代码**实施(模板沙箱/AST 过滤/表达式白名单/classloader)-> `vuln_sandbox_app`。双类照常申报 -> `[K]` 标记、`conductor` 仲裁。

产物界面(`escape-model` vs `bypass-trace`)=踩坑篇 §2;命中行供 `ar:controls/inventory.json`(cat:225)。

### 2. 八面清点面(格子清单,投影;g5)

分母=**八面 × 边界层实例**(产品容器/自建 namespace 沙箱/VM 客机/我方 harness 容器,逐层各一行)。键名 B§2–§6。

| # | 面 | 算一条 | 0 命中要证 |
|---|---|---|---|
| 1 | 特权与 capability | 特权真值/危险 cap/`cap.drop` 空或短/两份默认相反(危险位 B§2) | 编排层制品在手,否则缺口 |
| 2 | 挂载与设备 | 宿主路径可见/控制套接字可写/`proc|sys|cgroup` 为 `rw`/设备四段式含 `r`+`w`;`:ro` 也记 | 列读过的编排/conf;禁止只读当无挂载面 |
| 3 | 命名空间与 uid 映射 | 无 idmap(rootful)/有 idmap(差集=映射后仍持 cap)/`host*` 共享各一条;**rootless 写死** 禁止留空 | 无该键且已读身份行 |
| 4 | seccomp/LSM 覆盖面 | profile 存在即一条,须写**实际覆盖面**:denylist 只列 N -> 其余放行;放行全 `bin`、`dac_override`=名义沙箱;启用是开关 -> 找默认值 | profile 0 个或指针键不在;默认值缺->缺口 |
| 5 | cgroup | 限额与**可写点**分两类(限额;禁止当逃逸面);可写+特权或 `CAP_SYS_ADMIN` -> 一条 | 读过闸门与 devices 两份默认 |
| 6 | 内核接口暴露 | 命中 B§5-§6 任一项即一条;"未列出"按**profile 的 list 类型**判(denylist=放行/allowlist=拒绝);禁止一句套两种 | 两份 profile 均无该键;仿真面观测;禁止入(C§3) |
| 7 | 逃逸后宿主落点 | **制品内**命中 B§6 任一项即一条;笔记里出现;不算 | 读过制品脚本与 unit;前提入 `gap`(可达性;禁止判) |
| 8 | VM/宿主侧服务接口 | 命中 B§6 VM 键族任一项即一条(键名本档折算;禁止冠「母本」) | 不含 VM -> **本格分母 0 并写死理由** |

**wasm 并入面 1/2/6**、**JVM 并入面 1**(键名 B§2,B§6);wasm **本地判例 0** -> 只给缺口。

### 3. 一条的合格线(g1+g4;g4 活形式)

三键**缺一不合格**(contracts:142):① **`boundary`**=哪层哪机制+行号或 `config_key`;② **`gap`**=**名义声明 − 逃逸前提**(身份/位置/cap/enforce);③ **`theory_path`**∈技法篇 §1 七族;禁止自造。五问答不出即缺口:**(a)** 产品还是我方 harness 边界;**(b)** 谁 include、有无 `.d/`;**(c)** 是否 enforce;**(d)** 起点身份与位置;**(e)** 观测点能否跨边界(容器内路径;禁止当宿主路径)。
**逐点拆分(g7)**:`point_id`=层×机制×实例×族×前提×变体;各维异即拆。HTTP 给候选与对照；本地点写 not_request_triggerable 列符号/约定、输入、身份/cap、挂载、enforce/版本、宿主服务与权限。

**判不出的不自采**:capability 实况(`CapInh`/`CapPrm`/`CapEff`/`CapBnd`/`CapAmb` 五值同读,A§4)、enforce 态、挂载结果、"该 profile 下 `mount` 能否成" ->「**待运行实例证据**」+移交 `dynamic_prober`。

### 4. 覆盖矩阵(E 类义务;g5 活形式)

无发现是合法结论但必须附**覆盖缺口**说明;E 类另须附**本类 sink 覆盖矩阵**。每格三段(分母 §2):**分母**=读过的文件与行集(「编排层制品不在手」也算一格)|**分子**=走完 §3 三键+五问,结论只 **候选/已否证/待定档**(禁止「看过」充数;否证带 `falsify_by`+行号)|**未覆盖**=逐项「位置＋没走原因＋谁能补」→「已派发」或「skip＋reason」(`[K]`),入 `ar:coverage/matrix.json`。

**0 命中三要件**(专属条目见表第四列):① **作用域写死**到本 `target_ref`/本资产(「本资产内无 X」;禁止推广「产品线无 X」,A§5);② **阳性对照**=同次普查命中异类 >=1(同 rootfs 命中 profile 而 seccomp 文件 0 -> 面有效;全库 0=普查失败);③ **提取保真已证**——权限位/设备节点会被提取路径静默抹掉(`debugfs rdump` 丢 setuid `04754`→`0754`,A§5),该类 0 命中须先证保权限位,否则属【缺失陈述】;禁止当否证。

### 5. 停止、标记与移交(g6 投影)

三枚(contracts:54,禁止自造互替):`NEED_RESTORATION`=墙+墙类型 `packing｜encryption｜obfuscation`/`NEED_EXTRACTION`=内层未解出/`NEED_SECOND_MEANS`=缺二次复验手段。顶层 `Delivery.status` 仅按当前合同枚举填 `complete|partial|blocked`（禁自封 `achieved`）;`stop_reason` 六值=`budget_exhausted｜frontier_stalled｜evidence_unavailable｜out_of_task_scope｜operator_halt｜rework_superseded`；禁止母本状态词(`BLOCKED:*`/`DONE_NO_RCE`)当 `Delivery.status`。

`verification_spec` 四必答**活形式在技法篇 §5**;起环境与配额 -> `deployment_engineer`/`ops_fleet_engineer`。Delivery 顶层 `findings` 仍是**字符串数组**。允许的语义名 = `vuln-sandbox-runtime`(contracts:123,56;禁止下划线那是 `expert_id`)与 `sandbox-escape-model`(contracts:142)两值;禁止自造第三种。它们必须写在字符串内容或产物内，禁止把 `kind`、`boundary`、`gap`、`theory_path` 拼成对象放进 `findings`。**纯静态 `confidence` <= `med`**;`confirmed` 须 `machine_observed`+repro -> `review_attack_validator`。
