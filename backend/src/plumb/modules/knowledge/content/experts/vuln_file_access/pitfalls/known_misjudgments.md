---
title: "文件读写与包含静态研判误判自查：九族信号与正反对照"
doc_class: "pitfall"
owner: "vuln_file_access"
must_read: true
source: {kind: "vault", ref: "contracts §3,§4.1:81,§4.5:123 · catalog §3:98,§3.1:160,§3.2:172,§3.3:5,§5.2,§5.3 · taxonomy:134-144 · escalation:86 · anti-stag:90 · artifact-qa:141-147 · media:353-357 · wscfg:457 · vault black 与 targets 判例（file:line 见 annex §1–§8）", at: "2026-10-17"}
annex: ["known_misjudgments__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  misjudge_signals:
    - "grep 到 canonical/normalize/startsWith 类函数即记「已净化」，无定义行与调用点行"
    - "上传面有净化即判整个落盘面已净化，未分外层文件名与归档 entry 名"
    - "未定基准目录就报载荷，或层数按印象给（少一层落中间、多一层逃出）"
    - "用 HTTP 400/404/500 或「无回显」当否证，未查校验是否晚于 sink"
    - "只试一种编码变体，或由某变体 404 外推「路径不可穿越」"
    - "凭库名或「新版已修」判上游库会替我 normalize，无版本与来源行"
    - "在解包件上下「无软链/不可写/无此文件」的负结论且无双证"
    - "以一个 CVE 补丁或一个动词的修复推定同族其它面已修"
    - "把受约束写当无害，或把「只是个文件读」写成非 RCE 供披露"
    - "多个动词、可控段、校验层或落点被合并成一点"
    - "文中出现 confirmed、绕过成立、实测请求/响应码、解包或反编译产物"
  contrast_ref:
    - "experts/vuln_file_access/methodology/investigation_protocol"
    - "experts/vuln_file_access/techniques/applicability_matrix"
    - "dynamic_prober"
    - "review_attack_validator"
    - "bypass_tester"
    - "chain_analyst"
    - "extractor"
    - "code_restorer"
---

## 概述

适用:本档(`vuln_file_access`,`sandbox: read-write`)在 stage `S10`/`S11` 报候选、写覆盖矩阵或判 status 之前的自查负样本;被指「有校验就算净化」「HTTP 码当否证」「解包件 0 命中当否证」时按族处置。不适用:他档误判、真发请求与重放的结论、绕过裁决。

**自查信号统一见 frontmatter `misjudge_signals` 十条**(1–9 对应 §1 ①–⑨,第 10 条对应 §2)。判例在 annex。

## 下一跳

- [清点·回溯·覆盖规程](../methodology/investigation_protocol.md) —— ①②③⑤⑥⑦⑧⑨族正源(分母、动词全集、四问、基准四步、0 命中两件套与双证)。
- [技法适用矩阵](../techniques/applicability_matrix.md) —— ④⑥族的招级证伪列与落点四级判据。
- [本库书架地图](../overview.md) —— 看已落地格子。

## 正文

- `[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
- `[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

**本档加严**:禁止解包写盘/跑还原工具/自下 `confirmed`/判绕过成立(§2)。记号:A=本篇 annex 判例、P=规程篇、M=技法篇(「技法册」=M 的 annex)。命中即回 P/M 核,核不过即降级;引用走六类前缀(正源 contracts §1)。

### 1. 九族误判(禁止误判 → 处置;gz 活形式)

| 族 | 对照与处置 |
|---|---|
| ① 校验=净化 | 禁止grep 到 `normalize`/`startsWith` 即记「已校验」(A§1:canonical 校验**只在构造函数**调用、解压链不调用;另一形态是净化器零调用死码,技法册 §1)。定义行+调用点行齐,或「全方法 grep `<函数族>` 零命中」+表达式;三项并列否证(canonical/扩展白名单/前缀校验)。处置:P§4 四问①②,缺 -> 待定档 |
| ② 作用域错层 | 禁止上传端点有 `leaf()`/basename 净化即判落盘面无穿越(A§1:外层名净化、**归档 entry 名不净化**);反例向:一处缺失即判全面缺失。逐层指名净化对象(外层名/entry 名/二次拼接段/整条终值)各给行号;切分器 != 归一化器。处置:M 招 2,`taint_path` 落到 entry 名那一跳 |
| ③ 基准与层数 | 禁止基准未定就报 `..\..\x`(A§2:基准即 webroot -> 该载荷「escapes too far」,正解不带 `..`);禁止层数按印象给(少一层落中间、多一层逃出;两落点两套层数);禁止忽略「中间目录须已存在」(A§2)。基准四步写全:基址行→拼接串→逐段消解→终值。处置:P§5,缺 -> 待定档 |
| ④ HTTP 码当否证 | 禁止用 `400`/`404`/`500`/「无回显」当否证(A§3 三形态:校验晚于 sink -> 400 而已落盘;异常被吞 -> 200 而未落盘;缺中间目录 -> 500)。禁止引 HTTP 码作静态结论;观测面与阴性对照写进 `verification_spec`。处置:`dynamic_prober`/`review_attack_validator` |
| ⑤ 编码变体外推 | 禁止只试 `../`;禁止由某变体 404 外推「不可穿越」(A§4:`%2F` 404、`%255C` 404、仅 `%5C` 200);反例向把某产品验过的变体当通用判据(A§4)。变体逐项登记 `../`、`..\`、`%2e%2e%2f`、`%5C`、`%255C`、`%00`、绝对路径、UNC,每项标「解码在哪层几次」的实现行或「**待运行实例证据**」。处置:M 招 9 |
| ⑥ 库内建净化 | 禁止「用了某压缩库所以安全」「新版已修」(A§5:commons-compress 由调用方负责;容器侧 URL normalize 不触及归档 entry 名)。库名+版本+来源行(依赖树/FileVersion/打包清单)+该版本对 `..` 的处置。处置:M 招 3;CVE 归 `sca_analyst` |
| ⑦ 解包件负结论 | 禁止在解包树上写「无软链／不可写／无此文件」(A§6:软链降为 `*.LINK.txt`、mode 全写 `0644`,「提取工具的缺陷会被误读成产品的安全属性」)。双证:换独立解包树或直接验发布包原始成员;不能双证 ->「**待运行实例证据**」+移交 `extractor`/`env_restorer`。处置:P§2 |
| ⑧ 补丁族当全覆盖 | 禁止一个 CVE 已修即判本面关闭(A§7:只修 uploads/,download/backup/import 可能未修;只堵 delete 而同族 MKCOL/MOVE/COPY/rename 仍可穿越);禁止见已有校验就停手(须找变体:另一解压路径/归档类型/校验自身缺陷)。同 handler 类**动词全集**逐个对照规范化;补丁只作模式对照。处置:P§1 |
| ⑨ 落点与覆盖 | 禁止受约束写当无害(A§8:路径可预测+被特权进程 `dlopen`/`exec` -> staging 原语);禁止把一种部署形态的落点结论当产品属性;禁止目标被进程持有时断言「可覆盖」;禁止「只是个文件读/写」当结论关格(`anti-stag:90`、`escalation:86`)。四级落点各给依据行,无敏感落点须三项否证行齐;升级路径逐条登记为链材料。处置:M§1,成立性归 `chain_analyst` |

### 2. 边界类误判(越权=交付无效)

`forbidden` 每项 kernel 代码级强制(`AGENTS.md`),命中即结论作废;归属清单**活形式在 M§4**,本节只给**信号**。

- **自己发请求/重放**:信号=文中出现 HTTP 码/响应体/请求日志而 TaskPack 未给 lab -> 证明写进 `verification_spec` 交 `dynamic_prober`,重放归 `review_attack_validator`。
- **自己下 `confirmed`**:信号=用「已确认/可利用」而证据无 `machine_observed`+复现引用 -> `confidence` 三值 `low｜med｜high`,纯静态封顶 `med`;禁止推翻 `machine_observed`(catalog §5.2,P5 不可改)。
- **自己跑还原/解包**:信号=引用本档产出的解包物或反编译产物 -> 只登记三枚 token(`NEED_RESTORATION`+墙类型三值/`NEED_EXTRACTION`/`NEED_SECOND_MEANS`,值域 P§6),派单归 `[K]`。
- **把绕过写成结论**:信号=出现「绕过成立」「绕过了 WAF/黑名单/认证」-> 只登记校验点与残余控制;注意:双重编码绕**认证 location** 属 `vuln_route_bypass`(A§4)。

未按动词/可控段/落点拆点=g6 unmet。无发现是合法结论但必须附**覆盖缺口**说明,E 类还必须附**本类 sink 覆盖矩阵**(活形式=P§2)。「候选／已否证／待定档」=P§2 结论三值;禁止当 `status`;`status` 五值与 `stop_reason` **六值**正源 contracts §3(禁止母本状态词,详表 P§6)。凭据纪律:明文口令/密钥;禁止抄录,只登 `file:line`(值走 `cred_config_hunter`)。
