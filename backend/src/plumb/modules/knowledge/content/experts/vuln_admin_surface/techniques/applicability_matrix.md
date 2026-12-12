---
title: "管理面清点技法判别表（载体×门×位置）"
doc_class: "technique"
owner: "vuln_admin_surface"
must_read: true
source: {kind: "vault", ref: "vault《方法论》:258,278 · 《OpManager》:274-2026 · 《vRealize》:712-744 · 《Sophos debug》:1,135 · 《Jolokia》:41,113 · 余判例全清单 annex 路径基准段 · 《preamble》:57-74,336-349 · 《hs-exploit》:96-110 · 《stoploss》:113,127 · catalog:21,65,141 · contracts:54-56,141", at: "2026-10-18"}
annex: ["applicability_matrix__source_excerpts.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S9"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  prerequisites:
    - "规程篇 §2 六面已清点、§3 四件已走完"
    - "制品 ro 可读；依赖或路由注册清单已装配"
    - "deny-by-default -> 门是否真答话非本档输入"
  falsify_by: "① headless 无管理服务与调试面（带阳性对照），只登六面 0 命中；② 命中面全属标准件本体上游缺陷且不落豁免②③（preamble:57-64）-> 版本情报转 `sca_analyst`／`intel_scout`；③ 面全落 `默认回环`／`非网络` 且无反代通路 -> 只能证明现轮没有外部 ingress 证据，不得作废 source→sink 链或从静态分母删除；登记 loopback/IPC/同主机触发前置并交可达性、绕过与动态验证；④ 墙不可读 -> `blocked`＋`NEED_RESTORATION`"
  failure_modes:
    - "沉默当缺席：某格 grep 0 就写「无该面」，缺作用域与阳性对照"
    - "面存在写成面可达：登了端点行就断言未授权可达"
    - "研究态自建账号或自加配置键当产品默认态"
    - "越权：发请求、重放、判绕过、判注入、跑还原工具"
evidence_required:
  - "family_cell＋sink_row_ref（招归属＋位点行）"
  - "carrier_axis（载体轴判据行）"
  - "gate_axis（门轴判据行＋禁止判真伪声明）"
  - "position_axis（四值之一＋声明依据行）"
  - "falsify_or_gap（证伪行或未覆盖格）"
  - "verification_spec（§5 四必答）"
validity: {as_of: "2026-10-18", review_by: "2027-04-18", target_range: "含管理服务或调试面的目标（载体轴四形态），不预设栈；headless 者先天不适用"}
---

## 概述

适用:本档(`vuln_admin_surface`,`本地可写`)已按规程篇 §2 清点六面,要为某格**选招或证伪某招**。不适用:清点秩序与合格线(规程篇)、判门绕过(`bypass_tester`)、判认证角色(`auth_auditor`/`vuln_authz_vertical`)、判注入(`vuln_code_exec`)、发请求重放(`dynamic_prober`)。

## 下一跳

- [调查规程](../methodology/investigation_protocol.md) —— 取六面清单、网络位置四值、四件合格线与分母时(本篇前置)。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 招被判「面存在即面可达」或「门声明即门真伪」时。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律与申报口径。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

### 1. 三轴值域(先位置后载体)

**载体轴 4 值**:`自研管理端`|`框架管理接口层`|`标准件调试端点`|`配置键驱动面`(清点对象与判例=annex §1)。**门轴 4 值**(只登**声明**,真伪移交):`无门装饰`|`会话或角色门`|`凭据常量比较门`|`网络位置门`。**位置轴=网络位置四值**,值域与判据**活形式在规程篇 §2** 禁止另立;本轴先定,它决定该格是否进 `findings`。

位置先行两条:`默认回环`/`非网络` 且无反代通路 -> 只作为触发与可达前置；存在完整 source→sink 时保持 candidate 并交可达性、绕过与动态验证。研究环境的安全绑定;禁止当产品默认(preamble:343,349)。「管理面不对外故无价值」;禁止当否证,须给声明依据行而非部署常识(annex §2①)。

### 2. 判别表(六招对六面;判例 annex §2–§4)

| 招(面) | 适用信号 | 前置 | `falsify_by` | 签名失败 |
|---|---|---|---|---|
| **管理命令面清表**(管理控制台与后台端点) | admin UI/adminapi/管理 RPC;命令、页面、表单或组件分发;安装后向导/迁移/恢复页 | 分发点行;**逐命令一行**;管理口与主口是否同进程;完成态来源行 | 命令全在同一鉴权装饰且无独立管理口(给行。这只证否“独立管理面存在”，不是删除已被 source→sink 闭合的命令候选；鉴权只登记前置)|不经网络分发 | 漏另一管理层;把 setup/wizard 当一次性路径排除 |
| **自描述端点清点**(调试与诊断接口) | 依赖含 actuator/jolokia/pprof/H2,或有自研 dump/状态页、swagger | 依赖命中行**或**路由注册行;前缀(**含被挪前缀**);门装饰行 | 依赖与路由双侧 0 命中且有阳性对照|端点族 0 注册(写死作用域) | SPA fallback 的 200 当端点存在 |
| **内置账号位点定档** | 账号种子在安装脚本/SQL/配置/二进制字符串 | 位点行;载体分型(**安装期种子 vs 编译期常量 vs 运行期生成**);**账号数分母写死** | 存储载体 0 命中且阳性对照成立|账号均由安装向导创建 | 禁止抄值;自建账号当出厂 |
| **维护通道与后门位点** | 支持隧道/回连、维护模式标志、升级与归档部署、内部转发通道 | 通道位点行;**启用由谁决定**(产品强制/管理员/攻击者);默认态行 | 无维护态标志与回连客户端(写死作用域)|默认关且启用需先有权限 | 「维护态未授权面」写成「默认未授权」 |
| **面开关四问**(隐藏开关与特性旗标) | 调试键、鉴权约束块、功能包安装态、参数或 header 驱动的模式位 | 四问各给行:① 键**确实存在**禁止假设 ② **默认值**取自字节或原文;禁止转述 ③ **加载时机**(单例/每请求)④ **可变者与其门** | 键 0 命中且阳性对照成立(面由 edition 派生)|加载者为进程级单例且无可达 mutator | 自造键名写进台账 |
| **诊断命令面登记** | ping/traceroute/nslookup/test-connection/healthCheckCmd 端点或配置项 | 端点行+**参数入口行**+参数怎么进原语(判定;禁止本档) | 只在 CLI 或非网络入口|端点全落鉴权装饰下(给行) | 「面存在」写成「可注入」 |

`failure_modes` 全族清单=**踩坑篇**,本列只给签名失败。

每招同格给**位置轴**:该面挂哪个位置、依据哪一行。禁止招命中即报「未授权可达」(§4)。

### 3. gate 可断言分型(供 `exit_gate.items` cite)

`check_kind` 二型:`evidence_ref` 核 `evidence_required` 六项**各带行号**或「待运行实例证据」+移交档名;`manual` 核二十四格逐格 met/unmet+理由、0 命中带**作用域写死**+**阳性对照**(异类 >=1)、四必答齐、无 `confirmed`/绕过/注入成立/实测请求字样。分母=规程篇 §4。

### 4. 档边界(越权即交付无效)

`forbidden`(AGENTS.md:11)kernel 强制,命中即作废:`network_request`/`execute_in_target`/`self_replay_request`/`cross_class_verdict`/`write_kb`。清点/定位/选招/写 `verification_spec`=`[本]`。**动作归属**(归属分界=规程篇 §1):发请求 -> `dynamic_prober`|`confirmed`(须 `machine_observed`+repro)与重放 -> `review_attack_validator`(catalog P2:21)|绕过三态与假门槛分类 -> `bypass_tester`/`auth_auditor`|链组合 -> `chain_analyst`|脚本固化 -> `poc_author`|还原/反编译/解包 -> `extractor`/`code_restorer`。禁止把「认证后设计能力」当漏洞(判据=踩坑篇族⑦)。**纯静态 `confidence` <= `med`**(catalog:65,141;三值=contracts:56);需实测一律「**待运行实例证据**」+移交档名,静态推断;禁止冒充实测。

### 5. 逐点请求与拆分(g5 活形式)

请求按实际路由/前缀/配置键生成,保留原始参数、头部、正文与绑定线索;HTTP 点给候选与同形错凭证对照。本地或未启用面写触发式与全部前置;独立面族、命令、开关、账号位点、位置、门或转发变体拆点。

### 6. `verification_spec` 四必答(活形式;g4/g5)

① **入口与位置**:入口行(`api_extractor` 清单对照 `reachability`)+位置四值之一+绑定声明行;请求原样写死(前缀、动词、参数名与形态),注明**探针原样发出、禁止客户端归一化**(annex §3③)。
② **预期差异**:**body 指纹优先于状态码**(登录页、SPA fallback、拦截器报错都可能 200),指纹给可判据(特征串或字节数)禁止写「200 -> 可达」。
③ **对照**:良性同形请求一个+规程篇 §4 阳性对照面;对**门**给「无凭证 vs 错凭证」两发差分,判读交 `dynamic_prober`。
④ **留给对方定的**:绑定真值、门真答话否、功能包真装否、开关默认态运行实例取值——一律「**待运行实例证据**」+移交 `dynamic_prober`。
