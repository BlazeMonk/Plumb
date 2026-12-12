---
title: "文件读写包含技法矩阵（sink × 可控度 × 落点）"
doc_class: "technique"
owner: "vuln_file_access"
must_read: true
source: {kind: "vault", ref: "contracts §4.1:81,§4.5:123,132 · catalog §3:98,§3.1:160,§3.2:169,172,177,§5.3 · taxonomy:117-144,338,353-359 · escalation:37,129-140 · media:353-357 · wscfg:161-197,471 · vault black 与 targets 判例（file:line 见 annex §1–§9）", at: "2026-10-17"}
annex: ["applicability_matrix__source_excerpts.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  prerequisites:
    - "workdir 可 grep（read-only）；已走完规程篇的清点与四问"
  falsify_by: "A 轴 8 族全 0 命中且附阳性对照与作用域写死 -> 整篇不适用，走「无发现＋覆盖缺口」；或全部命中行四问均已给出净化实现行且作用域覆盖可控段 -> 只剩覆盖与登记义务；或墙不可读 -> blocked＋NEED_RESTORATION"
  failure_modes:
    - "把「有校验函数」当已净化：未证其在本 sink 调用链上被调用"
    - "把「无回显/HTTP 4xx」当否证：解压先于校验、异常被吞、缺中间目录三态都伪装成沉默"
    - "基准未定就猜层数：基准即 webroot -> 不需 `..`；少一层落中间、多一层逃出落点"
    - "净化作用域错层：外层文件名被净化 -> 判归档 entry 名也净化"
    - "越权：发请求/重放、自封 confirmed、出绕过三态、跑还原/解包"
evidence_required:
  - "sink_row_ref（A 族＋B 值双标，file:line 或 config_key）"
  - "technique_pick（选中招＋命中信号＋前置行）"
  - "landing_tier（C 判级＋依据行；不可判者标「待运行实例证据」）"
  - "verification_spec（四必答，交 dynamic_prober）"
validity: {as_of: "2026-10-17", review_by: "2027-04-17", target_range: "任意含文件系统操作面的目标（Web/API/固件/桌面服务端），语言与服务器不预设；无文件系统面者先天不适用"}
---

## 概述

适用:已有一行命中 sink、要**选招或证伪某招**并判**落点级别**(`vuln_file_access`,stage `S10`/`S11`)。不适用:清点与覆盖格子、status selector(规程篇 §2/§6)、四问合格粒度(规程篇 §3–§5)、他档动作(§4)。

四节:§1 三轴值域与 C 判据|§2 判别表(十招)|§3 覆盖与 gate 断言形态|§4 档边界。判例与长表在 annex。

## 下一跳

- [清点·回溯·覆盖规程](../methodology/investigation_protocol.md) —— 取分母、格子清单、义务①–⑤、四问、基准四步、status 时。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 自查「有校验就算净化」等九族时。
- [本库书架地图](../overview.md) —— 已落地格子。

## 正文

### 1. 三轴值域(A 族活形式;B 值域活形式在规程篇 §2)

**A sink 形态 8 族**:① 读(下载/预览/导出/日志/配置)② 写(路径或文件名可控)③ 包含(`include`/`require`、模板引擎相对根、`auto_prepend_file`)④ 上传 ⑤ 解压(zip/tar entry 名)⑥ 删除 ⑦ 静态资源与路径映射配置面(`alias`/`root`/`Alias`/`DocumentRoot`/`mod_rewrite`)⑧ 备份与临时残留面(`.bak`/`.swp`/`~`/`backup`/source map)。签名表见规程篇 annex §1;⑦⑧ 依 `wscfg:161-176`、`taxonomy:338`。
**B 路径可控形态 4 值**:活形式在规程篇 §2。
**C 落点 4 级判据(活形式在本节)**:**web 可执行目录**=docroot 行+执行映射行齐(证伪:不在 docroot 或无解释器覆盖;`escalation` W1「web-served + 有解释器」,注意:`W1` 是该文件码空间)|**特权进程后续加载**=写路径可预测+消费者行(`dlopen`/`exec`/解析点;`media:353-357` P4 三问)|**只读敏感文件**=目标类别+结果可观测面行(证伪:不回显且不落观测面)|**无敏感落点**=三项否证行齐(web 不可达 ∧ 无特权消费者 ∧ 目标非敏感),禁止用「找不到用途」代替否证。

### 2. 判别表(十招;判例 annex §1–§8)

每点绑定一个动词、可控段与落点;同机制载荷可列多条 Burp 请求,但绕过不同校验层或落点即拆点。multipart/归档请求给完整边界、entry 名与文件体。
| 招 | 适用信号 | 前置 | `falsify_by` | `failure_modes` |
|---|---|---|---|---|
| 1 校验点定位与调用 | A①–⑥ 有 canonical/`normalize` 类函数 | 定义行+调用链可读 | 定义行+调用点行齐且覆盖可控段 | 凭函数名记「已净化」;净化器零调用死码 |
| 2 净化作用域配对 | A④⑤ 外层名与归档 entry 名并存 | 两名各自净化行都定位 | 两处同一实现且都作用于本 sink | 外层名净化 -> 判 entry 名也净化 |
| 3 归档库 normalize 前提 | A⑤ 落盘由第三方归档库完成 | 库名+版本+来源行 | 该版本内建拒绝 `..` 且有行号 | 「用了某库所以安全」;无版本证据说「已修」 |
| 4 基准定位与层数测算 | A②④⑤⑥ 写落类 | 基准由哪一行给出 | 基准不可定 -> 待定档,禁止猜层数 | 基准即 webroot 却套 `..\..\`;少一层落中间 |
| 5 上传白名单与配置执行 | A④,或 A④∩A⑦ 上传目录 | 白名单行+`.htaccess`/handler 行 | 白名单逐字匹配**且**执行映射不覆盖该目录 | 只看应用层白名单;只列 `.php` 漏 `.phtml` |
| 6 include/LFI 与 ini 开关 | A③,或 A① 目标可作包含源 | `include` 相对根行+ini 取值与来源 | `open_basedir` 已限定且覆盖该根 | 漏查 `disable_functions`;CGI 环境变量注入当本档入口 |
| 7 静态资源映射面 | A⑦:`alias`/`root`/`Alias`/`DocumentRoot` | 全量配置 dump(含 include 树与 `.htaccess`) | 映射前缀与别名尾斜杠一致**且**目标不含敏感目录 | 只看主配置;`location` 无尾斜杠+`alias` 有尾斜杠漏判 |
| 8 落点性质判级 | 任意 A 族已定位落点 | §1 C 判据依据行 | 四级依据行全为否证且带行号 | 用「web 可达」代替执行映射行;受约束写当无害 |
| 9 编码与解码层数 | A①②④⑤⑦ 可控段经编码传入 | 解码在哪层、几次有实现行 | 解码链逐跳有实现行且 `..` 已消解 | 只试 `../`;某变体 404 外推「不可穿越」;matcher 差异当本档 |
| 10 删除与写竞态 | A⑥,或 A②与 A①③ 共落点 | 删除/写目标行+竞态两侧 | 目标路径不可控 -> 非本档;竞态须并发验证 -> 只登记 | 把「须并发才可见」当「不存在」;对破坏性直接下结论 |

### 3. 覆盖与 gate 断言形态（g4 活形式）

**等价关系(全档一处写死)**:g3 assert「本类 sink 覆盖声明已给出(含未覆盖清单与原因)」(`AGENTS.md`、contracts:123、catalog:160)的**工件形态**=本类 sink 覆盖矩阵 -> E 类义务「必须附**本类 sink 覆盖矩阵**」**折算自**上游「覆盖声明」;义务 ①–⑤ 与格子清单**活形式在规程篇 §2**。无发现是合法结论但必须附**覆盖缺口**说明。

**gate 可断言形态**(供主控填 `exit_gate.items[].source_doc`)——`evidence_ref`:`evidence_required` 四项齐+`taint_path` 含净化跳+`checkpoint_row`(定义行+调用点行或零调用 grep)+`base_dir_row` 四步;`manual`:校验点在本调用链上、作用域同层、层数与基准一致、C 判级与证据匹配、不可判项逐项标「**待运行实例证据**」。

`verification_spec` **四必答**(交 `dynamic_prober`):① 请求形态(方法/路径/参数位与编码层数假设)② 预期观测面(回显/日志/落盘/错误串)③ 阴性对照(同形良性请求应得什么)④ 目标侧证据形态(marker 路径与属主/长度或内容特征)。

### 4. 档边界

- `[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
- `[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

选招/落点判级 = `[本]`;发请求验证 = `dynamic_prober`;`confirmed`(须 `machine_observed`+repro)与重放 = `review_attack_validator`;绕过成立 = `bypass_tester` 三态 `bypassed/not_bypassed/control_absent`(contracts §4.1:81,catalog §5.3)禁止自证,本档只登记绕过**面**;链组合 = `chain_analyst`;脚本固化 = `poc_author`;还原/解包 = `extractor`/`code_restorer`,只登记 `open_items` 三枚(值域规程篇 §6);暴露面/秘密/组件 CVE = `surface_mapper`·`vuln_admin_surface`/`cred_config_hunter`/`sca_analyst`。**纯静态 `confidence` <= `med`**(catalog §3:65);需实测一律「**待运行实例证据**」+移交档名。
