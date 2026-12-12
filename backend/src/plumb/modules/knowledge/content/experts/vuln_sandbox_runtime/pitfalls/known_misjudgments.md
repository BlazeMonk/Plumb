---
title: "运行环境边界误判自查:九族信号与对照"
doc_class: "pitfall"
owner: "vuln_sandbox_runtime"
must_read: true
source: {kind: "retro", ref: "本项目 targets/vault/catalog/contracts 与历史 annex", at: "2026-10-22"}
annex: ["known_misjudgments__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  misjudge_signals:
    - "boundary 的证据行来自我方部署命令或研究云标志，非产品发行物／编排原件"
    - "setuid 助手或设备节点 0 命中，未证提取物保权限位"
    - "用 qemu-user 面下 syscall 可用性当产品内核面"
    - "写「有 AppArmor/seccomp」即当边界有效，未读 profile 本体"
    - "seccomp 是 denylist 却按 allowlist 语义写「危险 syscall 已封」"
    - "capability 只引一行（如 CapEff=0）即断无逃逸原语"
    - "差集行无前提态；或因前置不可达直接删面"
    - "产品容器／自建 namespace 沙箱／我方 harness 层混填一条"
    - "0 命中无作用域与阳性对照；或拿 CVE／接口条数当分母"
    - "多个层、机制、实例、逃逸族或前提态合并成一点；本地触发条件缺符号、调用约定、文件或权限"
    - "文中出现逃逸成立、绕过三态、起容器/VM、发请求、bypass-trace、自封 achieved"
  contrast_ref:
    - "experts/vuln_sandbox_runtime/methodology/investigation_protocol"
    - "experts/vuln_sandbox_runtime/techniques/applicability_matrix"
    - "vuln_sandbox_app"
    - "bypass_tester"
    - "dynamic_prober"
    - "review_attack_validator"
    - "deployment_engineer"
    - "ops_fleet_engineer"
    - "vuln_code_exec"
    - "vuln_file_access"
    - "extractor"
---

## 概述

适用:本档(`vuln_sandbox_runtime`,E 类,`本地可写`)报差集行、写覆盖矩阵或判 `status` **之前**的自查负样本;被指「我方边界当产品边界」「名义当覆盖」时按族处置。不适用:他档误判、真起环境或发请求的结论判读、逃逸是否成立的裁决。自查信号=frontmatter `misjudge_signals` 十一条(1–10 对应 §1,其余对应 §2)。

## 下一跳

- [调查规程](../methodology/investigation_protocol.md) —— ①②③⑦⑨族判据正源(八面、五问、三键、0 命中三要件)。
- [适用性矩阵](../techniques/applicability_matrix.md) —— ④⑤⑥⑧族取七族 `falsify_by`、三轴值域与越权清单时。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律与申报口径。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

A/B/C§n = 三册 annex;命中即回规程篇/技法篇核,核不过即降级。六类前缀(正源 contracts §1)。注意:§1 的 ①–⑨ 是本档**局部族序** 禁止跨档裸引(`vuln_file_access`/`vuln_sqli` 各有同字族序)。注意:`targets/*/PITFALLS.md` 的 `P#` 属**靶档本地域**(上界 >=P29);禁止与母本 `deployability` 层 `{P1,P2,P3,P4,P9}`、RUNBOOK `P0-P2` 混引。

### 1. 九族误判(误判信号 → 合格 → 处置;gz 活形式)

| 族 | 怎么知道自己在踩 | 正反对照与处置 |
|---|---|---|
| ① 我方 harness 边界当产品边界 | `boundary` 证据行来自我方部署命令/研究云标志;或结论写「the deployment」而全文无 harness 登记 | 禁止我方 `--privileged`+systemd 容器被写成部署事实(orchid `:6`/`:22`,全文 `harness`/`非产品差异` **0 命中**,C§1);登记「**harness 适配，禁止非产品差异**」(cloudpanel `:253`)。产品边界只认厂商编排原件(citrix-k8s `:32-37`)与发行物内 conf/profile |
| ② 提取物毁证 -> 假 0 | setuid 助手/设备节点 0 命中而未说提取物怎么来 | 禁止在 rdump 提取物上数"无 setuid"(丢位 `04754`→`0754`,报错不指向权限,C§2);逐件 `debugfs stat` 复核再计数;禁止造 `/dev/*` 假节点当原件;提取物内**绝对 symlink** 是边界物(barix `:12,19`) |
| ③ 仿真面当产品内核面 | 依据是 qemu-user 下某 syscall 能否用 | 禁止「qemu-user 里 `mount` 可用 -> 内核面开放」——它**不是隔离环境**、syscall 直通宿主(hc-qemu `:3,17`);内核面只取制品内 profile/conf 行;运行期实况->「**待运行实例证据**」+`dynamic_prober`;隔离梯度=环境档 |
| ④ 名义沙箱当实际覆盖 | 差集行只写「存在 profile／沙箱」 | 禁止见 `script_sandbox` 即当有效边界:它**配置开关启用**(默认值另找)、TODO 白名单未收敛却放行全 `bin`+`net_raw`(C§4);记 cap、`deny` 及其**权限位**、`flags`;默认值查不到->缺口 |
| ⑤ denylist 当 allowlist | 写「危险 syscall 已封」而 profile 只个位数条目 | 禁止见 5 条 errno 即写内核面已收(该件 `:2` 自述 **denylist**,未列即放行,C§5);先判 list 类型再判"未列出",并给同目标内相反形态(设备闸 allowlist);反例向写「seccomp 无效」 |
| ⑥ capability 读一行 | 结论只引 `CapEff`(或只引 uid)一行 | 禁止「CapEff=0 -> 无逃逸原语」;**五值同读**+bounding set 归属(smartbear `:55-61,72`,C§6);setuid 助手须写门控前提;组门(sudo/docker 组)另层 |
| ⑦ 前提态缺失或反向否证 | 差集行无前提态;或因前置不可达整面删掉 | 禁止「`docker.sock` 挂进容器 -> 逃逸候选」而略过 by-design 与前提(datalore `:20-23`);也;禁止删面(门槛管**漏洞计入**,hc-pre `:323,337`);前提态取技法篇 §1 三值入 `gap`,影响交 `chain_analyst`/`vuln_code_exec` |
| ⑧ 层归属混填 | 一条 `boundary` 含产品容器、产品自建 namespace 沙箱与我方 harness 层 | 禁止用产品 UDF namespace 沙箱解释我方加的 privileged(exasol `:9-11` vs `:29-31`);禁止agent 容器当 server 容器(datalore `:15-18`);禁止`/dev/kvm` 缺失当「无 VM 层」(`:30-33`);逐层各一行+写"逃逸到哪一侧" |
| ⑨ 0 命中当否证/作用域外推 | 0 命中行无作用域与阳性对照;或分母写成 CVE/接口条数 | 禁止「无 SecurityManager -> 无沙箱」(gigaspaces `:88` 是单资产加固清点);禁止资产级外推产品线(prescreen `:354,391`);作用域+阳性对照(`:383`)+未证项显式登记(smartbear `:89-96`),非差分写 `CTRL: N/A（single-observation）` |
| ⑩ 独立点合并 | 一点覆盖多个层、机制、实例、逃逸族或前提态,本地证据丢失调用约定/文件/权限。按 g7 拆点;HTTP 给候选与对照,本地点列完整触发条件。 |

### 2. 档边界类误判(越权=交付无效;活形式)

`forbidden`(AGENTS.md:11)kernel 代码级强制,命中即结论作废,禁止以「为了闭环」正当化。**信号 → 归属**:

- 出现运行期 capability/enforce 态/挂载结果而 TaskPack 未给 env 或 lab -> `dynamic_prober`;起容器/VM 与配额 -> `deployment_engineer`/`ops_fleet_engineer`;本档只写 `verification_spec`。
- 出现「逃逸成立／绕过三态」-> `bypass_tester`;出现 `confirmed`(须 `machine_observed`+repro)-> `review_attack_validator`;**纯静态 `confidence` <= `med`**(技法篇 §4)。
- 产物写成逐控制轨迹 -> 越界:本档只产 `escape-model`{boundary,gap,theory_path},`bypass_tester` 消费作 `ctl:` 产 `bypass-trace`,「**同一控制只演一遍**」(cat:175)、交接走引用;禁止转贴(cat:187)、命中行供 `ar:controls/inventory.json`(cat:225);禁止拿 `cat:254` 下游控制维度建议当八面清单。
- 主体是模板/脚本引擎/表达式白名单/插件 classloader -> `vuln_sandbox_app`;**逃逸后命令面** -> `vuln_code_exec`、**逃逸后文件读写** -> `vuln_file_access`;**链组合** -> `chain_analyst`;**脚本固化** -> `poc_author`。
- 引用解包物/反编译产物 -> `extractor`/`code_restorer`,只登三枚 token(值域=规程篇 §5 禁止自造互替),派单 `[K]`;版本情报 -> `sca_analyst`。

无发现是合法结论但必须附**覆盖缺口**说明+本类 sink 覆盖矩阵(规程篇 §4);「已否证」/「待定档」属**结论类** 禁止当 `Delivery.status`(五值=规程篇 §5);禁止自封 `achieved`(gz)。
