---
title: "文件读写包含 sink 清点·回溯·覆盖规程"
doc_class: "methodology"
owner: "vuln_file_access"
must_read: true
source: {kind: "vault", ref: "contracts §1,§3,§4.5:123,132 · catalog §3:98,§3.1:160,§3.2:172,177,§3.3:1 · taxonomy:117-144,338,353-359,448,548 · escalation:36-37,86 · anti-stag:90,92 · exit-prog:18,68 · artifact-qa:144,147 · wscfg:161-176,471 · AGENTS g1,g2；短名与判例见 annex", at: "2026-10-17"}
annex: ["investigation_protocol__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  not_applies:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "expert_class", match: "eq:B"}
  prerequisites:
    - "workdir 可 grep(ro)、台账本类行可读；§3–§5 以已命中一行 sink 为前置"
  stop_conditions:
    - "墙不可读 -> blocked＋NEED_RESTORATION＋墙类型；内层未解出/产物缺复验 -> partial＋NEED_EXTRACTION/NEED_SECOND_MEANS"
    - "四问答不出或基准不可定 -> 该行「待定档」＋partial＋open_items(禁止判否)"
    - "运行时事实缺失 -> partial＋逐项「待运行实例证据」＋移交档名"
    - "全族 0 命中且 8 单元复算闭合 -> 报告覆盖 complete、顶层 Delivery.status=complete；存在未闭合单元 -> 报告覆盖 partial + gaps/open_items，顶层 Delivery.status=complete；核心源码不可读 -> blocked"
  neighbor_boundary: "dynamic_prober=行为|review_attack_validator=confirmed|bypass_tester=绕过|chain_analyst=链组合|poc_author=固化|extractor/code_restorer=还原解包|sca_analyst=组件版本|env_restorer=部署形态|surface_mapper/vuln_admin_surface=暴露面|cred_config_hunter=秘密|auth_auditor=认证门|vuln_route_bypass/vuln_http_protocol=URI 归一|vuln_ssrf=file:// 出站|vuln_code_exec=落盘后执行|vuln_deserialization=phar://|vuln_server_injection=CGI|vuln_mem_primitive=native|全清单＝技法篇 §4|禁止本档=清点·覆盖·回溯·校验点·停止"
evidence_required:
  - "sink_row_ref(file:line)"
  - "sink_family_row(A 族＋B 值)"
  - "coverage_statement(分母/分子/未覆盖＋对照)"
  - "taint_path(源→净化→拼接→落点逐跳)"
  - "checkpoint_row(定义行＋调用点或零调用 grep)"
  - "base_dir_row(基址＋拼接＋消解＋终值)"
  - "undecidable_list(待运行实例证据＋移交档名)"
---

## 概述

适用:本档(`vuln_file_access`,E 类,`sandbox: read-write`)**清点**本类 sink(8 族见 §1)、落**覆盖矩阵**、判已命中行 `taint_path` 与校验点够不够格(=g1,g2)、判何时停。不适用:选招与证伪、C 判据(技法篇)、负样本自查(误判篇)、他档动作(`neighbor_boundary`)。

## 下一跳

- [技法适用矩阵](../techniques/applicability_matrix.md) —— 选招、证伪、写 `verification_spec`。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 报候选或判 status 前自查。
- [本库书架地图](../overview.md) —— 看已落地格子。

## 正文

- `[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
- `[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

### 1. 清点与申报

**A 轴 8 族**(活形式=技法篇 §1):①–⑥ 读/写/包含/上传/解压/删除(签名表 6 行,折算)|⑦ 配置面、⑧ 备份与临时残留面(**本档折算新增**,切分 annex §7)。行式三键与三族加码键 annex §10。纪律:**动词全集**(误判篇 §1 ⑧)。

申报=`findings.kind=vuln-file-access`(连字符;禁止下划线){`sink_row_ref`,`taint_path`,`location`,`verification_spec`}(contracts §4.5:123)+覆盖声明+行为验证设计;逐点六件套;`point_id`=动词+入口+可控段+基准/落点+变体;六类前缀 `ev:/dl:/wo:/ar:/env:/ctl:`(contracts §1);同位置双类 -> kernel 标冲突、`conductor` 仲裁(§3.2),禁止本档自判归属

### 2. 覆盖矩阵(=g3;无发现是合法结论但必须附**覆盖缺口**说明,E 类还必须附**本类 sink 覆盖矩阵**;g5 活形式)

**格子清单**:行=A 8 族 × **B 轴可控形态 4 值**(`不可控常量段｜仅文件名可控｜相对段可控（可含 ..）｜绝对路径或协议包装器可控`,展开与折算依据 annex §9)命中行;列=**C 轴落点 4 级**(`web 可执行目录｜特权进程后续加载路径｜只读敏感文件｜无敏感落点`,判据技法篇 §1)+**结论 3 值**(候选/已否证/待定档)。

义务 **①–⑤ 活形式在此**(技法篇 §3 指回):① **分母**=A×B 命中行+台账本类行未走者+配置面 include 树与全量 `.htaccess`+归档 entry 面,口径自报(签名行数;禁止换路径参数总数);上游 checklist 8 项(折算)入分母,禁止以「不是直接 RCE」排除(annex §1.2、§2)。② **每行落 C 判级**,不可判 ->「**待运行实例证据**」+移交档名③ **分子**=走完回溯并给结论的行(禁止「看过」充数);已否证须带机制(`falsify_by`+行号)。④ **未覆盖**=差集逐项「位置＋为何没走＋谁能补(`[K]` 派谁)」->「已派发」或「显式 skip+reason」入 `ar:coverage/matrix.json`。⑤ **0 命中两件套**=阳性对照(同一次普查异类命中 >=1)+作用域写死「本资产无」;禁止外推产品线。
**矩阵终态纪律**:「待定档」是过程诊断,不是可交付矩阵值。任一 A×B×C 行/落点格无法在静态轮闭合时,必须落为显式 gap,并给出 `row_identity`(A 族+B 可控形态+C 落点),`uncovered_reason`(缺哪一跳/哪类事实),`next_owner`(需要实例事实交 `dynamic_prober`;需要提取或还原交对应准备专家;确实无人承接才写 `gap`)与支撑 `evidence_refs`。没有 `uncovered_reason＋next_owner` 的 `undecided`/`unclear` 格视为未闭合:不得计入 examined/excluded/covered,整体交付不得自报 complete,只能 partial 或 blocked;禁止用「矩阵已列出该格」替代逐格归因。


**哪些 0 有证明力**(两件齐,否则缺失陈述;禁止当否证):负结论;禁止建立在解包件上,否则须双证(误判篇 §1 ⑦)|软链·挂载点·mode 位三格;禁止用解包树 0 命中关闭(annex §4)。禁止「只是个文件读/写、不是 RCE」关格(误判篇 §1 ⑨);升级路径**枚举**登记为链材料(annex §9,归 `chain_analyst`)

### 3. 源面与 `taint_path` 合格粒度（g2 活形式）

**够格线**=§3+§4+§5 齐,缺一 ->「待定档」;禁止降「已否证」/推测补全。源面逐类问(禁止只查 query;annex §10):① HTTP 参数/路径变量 ② header/cookie/body ③ multipart 外层文件名 ④ **归档内 entry 名**(与 ③ **不同层**)⑤ **上传后二次消费路径**(与落点是**两个基准**)⑥ 数据库/配置二阶值 ⑦ 消息队列 ⑧ 环境变量/部署期注入路径。

`taint_path` 粒度=逐跳 `file:line` **且必含净化那一跳**:源 → 规范化/校验函数(或 §4 ② 零调用 grep 证据)→ 拼接点 → 落点。禁止只给两端、禁止写「可能经过某函数」、禁止把源侧取值函数当净化(净化须在**路径拼接那一行**)。

### 4. 校验点四问（g1 活形式）

① **定位**=净化函数的**定义行**行号。② **调用**=在**本 sink 调用链上**被调用:给调用点行,或给「grep `startsWith｜canonical｜normalize｜toRealPath｜getCanonicalPath` 全方法零命中」式与计数。③ **作用域**=净化哪一段(外层文件名/归档 entry 名/二次拼接段/整条终值)且与可控段**同一层**。④ **库层前提**=库名+版本+来源行+对 `..` 的处置(技法篇招 3)。否证:仅 ①+② 给出**净化实现行**且 ③ 覆盖可控段 -> 可写「已净化」,缺一 ->「待定档」;变体逐变体给依据;禁止由「挡住 `../`」外推(形态与值域=误判篇 §1 ①②⑤⑥,判例 技法册 §1–§2)。

### 5. 基准四步与静态不可判项

**基准四步**(禁止只写终值):基址(给出行)+可控段 → 拼接串 → **逐段消解** → 终值;**基准已是 web 可达目录 -> 不需任何 `..`**,否则**层数=基准到目标的目录段数**,落盘成败写进 `verification_spec`(误判形态与判例=误判篇 §1 ③、技法册 §3)。**静态不可判项**(逐项「**待运行实例证据**」+移交档名;归属=`neighbor_boundary`;禁止断言、禁止沉默):解码层与次数|FS 大小写与 Unicode 归一|目标是否被进程持有|运行时身份与 ACL|部署形态阻断因子|补丁在其它动词/面是否同步。

### 6. status 与置信封顶

**详表(七情形)=annex §5**;`open_items` 写缺哪跳(源/净化/基准/落点);全族 0 命中且 8 单元复算闭合 -> 报告覆盖 complete、顶层 `Delivery.status=complete`;禁止早收敛(一轮 0 命中 != 无构造点)。三枚 `NEED_RESTORATION`(+墙类型三值 `packing｜encryption｜obfuscation`)/`NEED_EXTRACTION`/`NEED_SECOND_MEANS`;顶层 `Delivery.status` 仅按当前合同枚举填 `complete|partial|blocked`（禁自封 `achieved`）;`stop_reason` **六值** `budget_exhausted｜frontier_stalled｜evidence_unavailable｜out_of_task_scope｜operator_halt｜rework_superseded`。置信封顶与 `confirmed` 归口=技法篇 §4(纯静态;禁止超 `med`);禁止HTTP 码当否证(误判篇 §1 ④)。
