---
title: "运行环境逃逸族判别表（层×族×前提）"
doc_class: "technique"
owner: "vuln_sandbox_runtime"
must_read: true
source: {kind: "vault", ref: "vault《ise-cn》:53-70,75,83 · vault《osee》:43,65 · digi-lxc／digi-aa 原件 · smartbear-idprivesc:55-96 · datalore-pf:15-23,30-33 · exasol-pf:9-11,29-31 · citrix-k8s:32-37,98 · hc-pre:323,337 · catalog:65,109,175 · contracts:54,56,123,142 · 键名与原文见 annex B§1-§8", at: "2026-10-18"}
annex: ["applicability_matrix__source_excerpts.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  prerequisites:
    - "规程篇 §2 八面与 §3 三键＋五问已走完"
    - "边界层实例已定（我方 harness 层单列）"
    - "deny-by-default -> 前提态非本档输入"
  falsify_by: "任一即整篇不适用：① 边界全由应用内策略代码实施 -> 交 `vuln_sandbox_app`，本档只登八面 0 命中＋阳性对照；② 制品内无边界声明 -> 只登缺口与索取动作;禁止判无沙箱；③ 命中仅属标准件自身漏洞 -> 转 `sca_analyst`／`intel_scout`；④ 墙不可读 -> `blocked`＋`NEED_RESTORATION`"
  failure_modes:
    - "profile 存在当覆盖面（denylist 只列 N 条即写「内核面已收」）"
    - "我方 harness 的 privileged／绑定当产品边界（C§1）"
    - "capability 只读一行就断言无逃逸原语（C§6）"
    - "前提态不写，把差集当可达候选"
    - "越权：起容器/VM、发请求、判绕过、自封 confirmed、演 bypass-trace"
evidence_required:
  - "family_cell＋sink_row_ref"
  - "layer_axis（层轴判据行）"
  - "precond_axis（前提态＋依据行）"
  - "gap_row（名义 − 前提）"
  - "falsify_or_gap（证伪行或未覆盖格）"
  - "verification_spec（§5 四必答）"
validity: {as_of: "2026-10-18", review_by: "2027-04-18", target_range: "含容器／VM／JVM／wasm 边界层的目标（自研编排、发行物内 conf 与 profile、客机 appliance）；纯应用内策略沙箱先天不适用"}
---

## 概述

适用:本档(`vuln_sandbox_runtime`,`本地可写`)已按规程篇 §2 清点八面,为某格**选族或证伪某族**(stage `S10`/`S11`)。不适用:清点与差集三键(规程篇)、判逃逸成立(`bypass_tester`)、运行期取证(`dynamic_prober`)、`confirmed`(`review_attack_validator`)、逃逸后利用(`vuln_code_exec`/`vuln_file_access`)、链组合(`chain_analyst`)。按**层×族×前提态**定族。

## 下一跳

- [调查规程](../methodology/investigation_protocol.md) —— 取八面清单、差集三键与 0 命中三要件时。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 被指「名义当覆盖」或「我方边界当产品边界」时。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律与申报口径。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

### 1. 三轴值域(先层后族;g2)

**层轴 4 值**:`container`(OCI/Docker/k8s/LXC)|`vm`(hypervisor)|`jvm`(policy、`java.security.manager`、JPMS、反序列化过滤器)|`wasm`(host imports、WASI)。层不成立 -> 先天不适用;禁止硬凑。
**机理族 7 值**(`theory_path` 只取这七名;禁止自造):① 内核控制面接管族|② 控制套接字与派生面族|③ 设备与内核模块族|④ 文件系统跨界族|⑤ 身份与映射族|⑥ 内核接口与 syscall 面族|⑦ 宿主侧服务接口族。
**前提态轴 3 值**:`远程前置可达`|`容器内低权`|`容器内 root`。前提态;禁止留空;是否真达成非本档判(门槛管**漏洞计入**,`hc-pre:323`),只写进 `gap`。

### 2. 判别表(七族;判例 B§1–§7)

| 族(命中面 → 机理) | 适用信号 | 前置 | `falsify_by` | `failure_modes` |
|---|---|---|---|---|
| ①内核控制面接管(面 5/6) | `/sys/fs/cgroup` 类可写、`release_agent`/`notify_on_release` 被写 | 前提 `容器内 root` 或特权/`CAP_SYS_ADMIN` | cgroup `ro`/`maskedPaths` 覆盖/profile deny 该写 | 见 `mount -t cgroup` 即报成立未查前提|限额当逃逸面 |
| ②控制套接字与派生面(面 2) | `docker.sock`/`containerd.sock` 在 volumes 或派生调用点 | 前提 `容器内 root` 或该套接字属主/属组 | 只经 socket-proxy 且代理白名单可定位|`ro` 且派生走宿主侧服务 | 略过 by-design 与前提即报逃逸|派生参数构造当本档(->`vuln_code_exec`) |
| ③设备与内核模块(面 2/6) | 设备四段式含 `r`+`w`(非仅 `m`)、`/dev/*` 直通、模块加载未封 | 放行行可读;**提取物权限位已证保真**(规程篇 §4③) | 设备闸 allowlist 且无目标设备 rwm|已封 `init_module` 类 | 提取物上的 0 命中当否证|`*:* m`(仅 mknod)当可读写 |
| ④文件系统跨界(面 2/7) | 宿主路径 `rw` 挂入、宿主 rootfs 绑定、**绝对 symlink** 指宿主 | 挂载行或 symlink 行可读;写点对得上宿主路径 | 挂载 `ro`|相对 symlink 仍在容器内|`readOnlyRootFilesystem` 且无 tmpfs 承接 | 只读挂载记成可写|相对 symlink 当绝对穿越 |
| ⑤身份与映射(面 1/3) | rootful(uid 0 直通宿主)、无 idmap、`host*` 共享、危险 cap 保留、产品自带 setuid | cap 五值同读;**身份属产品非我方 harness** | 有 idmap 且映射后 cap 集为空|bounding set 为发行版默认|setuid 仅 stock 且被门控 | 只读 `CapEff`=0 即写「无逃逸原语」|我方 uid/特权当产品身份 |
| ⑥内核接口与 syscall 面(面 4/6) | profile 为 **denylist** 且危险 syscall 未列(名单 B§5)、`/proc`/`/sys` 写放行、`net_raw` | 须读 profile 本体;禁止凭指针键判;list 类型已判 | profile 为 allowlist 且目标未列|daemon 默认已声明且制品未自改 | 见「有 seccomp/AppArmor」即写内核面已收|denylist 5 条却写「已封危险 syscall」 |
| ⑦宿主侧服务接口(面 1/8) | 层 `vm`:B§6 键族任一项(后门机制、共享通道、guest tools、设备直通、宿主侧 VMM);层 `jvm`/`wasm`:§1 机制声明可定位 | 层轴成立(否则本格分母 0);禁止凭公网通识填格 | 层轴不含 VM/JVM/wasm|共享通道显式关闭|host imports 为空集 | `/dev/kvm` 缺失当「无 VM 层」|竞赛记录当本产品结论|解释器内策略当宿主侧接口 |

### 3. gate 断言分型(供 `exit_gate.items`;g3+g5 投影)

`evidence_ref`:核 `evidence_required` 六项各带行号或「**待运行实例证据**」+移交档名(重点=`gap_row` 前提态、七族名、两轴非空)。`manual`:核七族逐族 met/unmet、0 命中带**作用域写死**+**阳性对照**、四必答齐、无 `confirmed`/绕过三态/起环境或发请求字样、产物是 `escape-model`;禁止`bypass-trace`。分母三段=规程篇 §4 禁止另立。

### 4. 档边界(越权即交付无效;g3;g3 投影

`forbidden`(全清单 AGENTS.md:11)kernel 强制,命中即作废:`network_request`/`execute_in_target`/`self_replay_request`/`cross_class_verdict` 等。清点/定族/写 `verification_spec`=`[本]`。归属:判逃逸与逐控制绕过=`bypass_tester`|起容器/VM 与配额=`deployment_engineer`/`ops_fleet_engineer`|发请求与运行期取证=`dynamic_prober`|`confirmed`(须 `machine_observed`+repro)=`review_attack_validator`|逃逸后命令面=`vuln_code_exec`/文件面=`vuln_file_access`|链组合=`chain_analyst`|脚本固化=`poc_author`|还原/解包=`extractor`/`code_restorer`(token 值域=规程篇 §5)。**纯静态 `confidence` <= `med`**(cat:141;三值 `low｜med｜high`)。

### 5. 逐点请求与拆分(g7 活形式)

有 HTTP 入口按实际路由/参数构造候选与对照;无入口写 `not_request_triggerable` 并给符号、调用约定、本地文件、环境与权限。保留配置、路径、权限位与字节。独立层、机制/实例、逃逸族或前提态拆点。

### 6. `verification_spec` 四必答(活形式;g6/g7)

① **前置态原样**:起点身份与位置(三值之一)+层实例+从哪份配置读到(行号)。② **预期差异**:观测点须**跨边界**(容器内路径;禁止当宿主落点,B§8),写两侧各应看到什么(宿主 marker/进程/网络面)。③ **对照**:良性同形+规程篇 §4 阳性对照面;非差分写 `CTRL: N/A（single-observation）`。④ **留给对方定的**:前提态是否真达成、profile 是否 enforce、`mount` 能否成 ->「**待运行实例证据**」+移交 `dynamic_prober`,禁止自证、禁止自演 `bypass-trace`。
