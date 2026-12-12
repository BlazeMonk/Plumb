---
title: "管理面/调试面静态清点规程与二十四格覆盖矩阵"
doc_class: "methodology"
owner: "vuln_admin_surface"
must_read: true
source: {kind: "vault", ref: "本项目 vault/catalog/contracts 与历史 annex", at: "2026-10-22"}
annex: ["investigation_protocol__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S9"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "product_family", match: "eq:no_admin_or_debug_plane"}
  prerequisites:
    - "workdir ro 可 grep；台账本类行可读（catalog:182）"
    - "架构模型与接口清单已装配（contracts:79）"
    - "deny-by-default -> 绑定实测非本档输入（AGENTS.md:40）"
  stop_conditions:
    - "墙不可读 -> blocked＋NEED_RESTORATION＋墙类型三值"
    - "内层未解出 -> partial＋NEED_EXTRACTION"
    - "只到反编译产物 -> partial＋NEED_SECOND_MEANS"
    - "须实测绑定地址或发请求 ->「待运行实例证据」＋dynamic_prober"
    - "6 个管理/调试面语义单元全 0 且复算闭合 -> 报告覆盖 complete、顶层 Delivery.status=complete；存在未闭合单元 -> 报告覆盖 partial + gaps/open_items，顶层 Delivery.status=complete；核心源码不可读 -> blocked"
  neighbor_boundary: "cred_config_hunter=秘密本体|auth_auditor=认证门真伪|vuln_authz_vertical=角色校验|vuln_code_exec=命令执行|vuln_http_protocol=面开关解析层|vuln_route_bypass=配置驱动路由侧|bypass_tester=绕过三态|surface_mapper=暴露面清单|api_extractor=接口穷举|dynamic_prober=发请求|review_attack_validator=confirmed|chain_analyst=链组合|code_restorer=解包还原|kernel=派单/终态|conductor=仲裁|禁止本档=面存在与网络位置"
evidence_required:
  - "sink_row_ref（g2：file:line/config_key）"
  - "family_cell（六面＋四位置值）"
  - "gate_declared（门装饰；禁止判真伪）"
  - "chain_hop（g1：逐跳证据或 candidate）"
  - "coverage_statement（§4 三段）"
  - "verification_spec（§5 四必答）"
  - "per_point：完整请求或非请求触发条件与 trigger/chain（§3）"
---

## 概述

适用:本档(`vuln_admin_surface`,E 类,`本地可写`)清点**管理面/调试面**的存在性、位点、其**声明的**网络位置与门,产二十四格矩阵与 `verification_spec`。不适用:判门能否绕过、判角色跨越、取秘密本体、发请求重放、下 `confirmed`、链组合、脚本固化、解包还原、他类 sink(清单=技法篇 §4)。

## 下一跳

- [适用性矩阵](../techniques/applicability_matrix.md) —— 为某格选招、证伪某招、取四必答与越权清单时。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 报候选或写覆盖矩阵前的自查负样本。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律与申报口径。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

引用走六类前缀(正源 contracts §1)。

### 1. 分界写死(四邻互指)

判据:答「**在不在制品里**、**在哪一行**、**声明挂哪个位置**」-> `[本]`;答「门**挡不挡得住**」-> 禁止。四条只登指针;禁止重定义判据:
- 秘密本体与高熵抽查 -> `cred_config_hunter`(catalog:185「清证集中」)。只登**位点+形态** 禁止抄值;禁止抄哈希(例 annex §3②)。
- 认证门与角色校验真伪 -> `auth_auditor`/`vuln_authz_vertical`。只登 `gate_declared`=**制品可见门装饰**(同口径 contracts:79);「某配置位算不算放行」移交(annex §5②)。
- 命令执行本体 -> `vuln_code_exec`;面开关解析层 -> `vuln_http_protocol`;配置驱动路由侧 -> `vuln_route_bypass`。
- 暴露面清单 -> `surface_mapper`;接口穷举 -> `api_extractor`(消费 `reachability=public/internal` 对照,contracts:161);层归属 -> `arch_analyst`。同位置双类照常申报 -> 冲突标记 `[K]`、仲裁 `conductor`。禁止越权清单与 `confidence` 上限(纯静态 <= `med`)=技法篇 §4。

### 2. 六面清点面(=矩阵行清单,活形式)

- **管理控制台与后台端点**:admin UI 树|adminapi/RPC|命令分发表(逐命令一行)|管理口分离|安装向导、管理员引导、license、迁移、导入导出、备份恢复和升级确认页
- **调试与诊断接口**:框架自描述端点(actuator/JMX/Jolokia/pprof/H2)|自研 dump/状态页|swagger
- **内置账号位点**:出厂账号定义位|维护/支持/工厂账号位|magic 与 token 常量位|存储载体
- **维护通道与厂商后门**:支持隧道/回连|远程协助入口|升级与归档部署|DMZ 转发
- **隐藏开关与特性旗标**:调试模式键|鉴权约束注释出货|功能包默认装否|需 flag 启用的面
- **诊断命令面**:ping/traceroute/nslookup/test-connection 端点|参数入口行

逐面**清点对象与 grep 起点**=annex §2;原语判定;禁止本档。**网络位置四值**(列清单,源 preamble:336-349):`对外`=产品默认/文档化部署绑对外网卡或经反代|`研究绑定`=研究环境为安全绑回环而产品真实形态对外 -> **按对外判**并注明属研究环境绑定|`默认回环`=产品默认绑回环内部用 -> 登记 same-host/loopback 为触发与可达前置，不因此从静态分母或候选中删除|`非网络`=Unix socket/IPC/容器内 bridge -> 登记 IPC/同主机为触发与可达前置，不因此从静态分母或候选中删除。

筛选三条:① 只清自研层与产品配置/集成,标准件上游 CVE 转版本情报,命中豁免仍清点;② 绑定地址静态只到声明,实测交 `dynamic_prober`;③ 面≠启用,写位点、默认值和功能包状态,禁止记 `默认回环`。

### 3. 一条的合格线(g1+g2;g2 活形式)

四件缺一不合格:① 位点 `file:line` 或 `config_key`;② **面归属**(§2 六面);③ **四值之一+依据行**;④ `gate_declared` 原文行(**禁止判真伪**;确无门也写「该面无门装饰,作用域=…」)。
`chain_hop`(g1=链至少一跳 machine 证据,否则标 `candidate`):**每跳各一行**=上游面位点行+下游 sink 位点行,链形取下游后果(凭据提取/配置重载/heapdump/命令面);缺跳 -> 标 `candidate` 写缺哪跳;禁止推断补跳。对照=annex §3②③。
**重进生命周期面**:初始化完成后的 setup/admin-bootstrap/license/migration/import-export/backup-restore/upgrade 页仍属分母。每面给完成态、解析/回调、绑定声明和入口形态；禁止按页面名或一次性安装语义排除。

**逐点拆分(g5)**:`point_id`=面族×入口/命令/键×位置×门声明×变体。HTTP 给无凭证与同形错凭证对照;本地/未启用面写触发式和网络绑定、角色、默认值、功能包、会话/证书、代理与进程身份。

### 4. 覆盖矩阵(E 类义务;g3)

无发现是合法结论但必须附**覆盖缺口**说明;E 类另须附**本类 sink 覆盖矩阵**。**分母=六面 × 四值 = 二十四格**(清单 §2 禁止用接口条数当分母)。每格三段:**分母**=命中位点行集合(「不可枚举」也算一格)|**分子**=走完四件并给结论的行,结论只三种 **候选/已否证/待定档**(禁止「看过」充数),已否证带 `falsify_by`+行号|**未覆盖**=差集逐项「位置＋为何没走＋谁能补」,落「已派发」或「显式 skip＋reason」(派单 `[K]`),进 `ar:coverage/matrix.json`。
**0 命中三要件**:① **作用域写死**本 `target_ref` 与本资产,「本资产无」;禁止推广「产品线无」;② **阳性对照**=同次普查命中异类 >=1(全库 0=普查失败);③ 负断言**措辞精度**:「无匹配文件」;禁止写成「无该类存储文件」,只登真核过的(annex §4①)。

### 5. 停止、标记与 `verification_spec`(g4 投影)

三枚(contracts:54 禁止自造互替,派单 `[K]`):`NEED_RESTORATION`=墙+墙类型 `packing｜encryption｜obfuscation`/`NEED_EXTRACTION`=内层未解出/`NEED_SECOND_MEANS`=缺二次复验手段。顶层 `Delivery.status` 仅按当前合同枚举填 `complete|partial|blocked`（禁自封 `achieved`）;`stop_reason` 六值=`budget_exhausted｜frontier_stalled｜evidence_unavailable｜out_of_task_scope｜operator_halt｜rework_superseded`。「候选／已否证／待定档」属**结论类** 禁止当 `status`;禁止母本状态词(`BLOCKED:*`/`DONE_NO_RCE`)当 `Delivery.status`。
`verification_spec`=请求规格,四必答在技法篇 §5;绑定、门真伪、功能包真装否须写「待运行实例证据」并交 `dynamic_prober`。消费方沿用 contracts 原集合;`findings.kind`=`vuln-admin-surface`。
