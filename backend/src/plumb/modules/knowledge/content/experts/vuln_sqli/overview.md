---
title: "vuln_sqli（数据库注入专家）书架地图"
struct: true
---

## 概述

本库支撑 **数据库注入专家(类 E,探索者)** 的工作:SQL/NoSQL sink 的静态清点、构造点研判、方言与危险功能链定位、污点回溯与二次注入,每个接口/sink 变体独立落 `out-{session_id}/points/<point_id>/` 六件套，再以 `verification_spec` 交 `dynamic_prober`;禁止证明成立、禁止写利用脚本、禁止跨类判定。`doc_class` 四类:规程/技法/误判/情报;`annex/` 存原件(**禁止`doc_class`**、默认不读);基座经 `./common/` 可达;角色档见同目录 `AGENTS.md`。

## 本库正文(3 篇;`facts/` 暂无种子文档)

按 **D26** 收敛:拆出的 `methodology/dialect_and_verification.md`(构造点四件/方言五形态/交验四必答/跨类定档)已并入规程篇 **§2·§3·§5·§8** 后**删除**,其 annex 判例册并入 `investigation_protocol__case_law.md` §10–§12(旧册已删)。禁止当内容增量读。读序=规程 → 技法 → 踩坑;三篇互指只在判据依赖处连边,穷举登记只在本文件。

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— SQL/NoSQL sink 清点、构造点、方言与交验规程(`methodology`,`must_read: true`)。gate g1(清点通式 §1+`taint_path` 逐跳 §4)、g2(构造点四件 §2)、g3(方言五形态 §3)、g5(交验四必答 §5)断言源;覆盖矩阵义务①–⑤ 与值域在 §6·§7。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— SQLi 技法适用矩阵(sink 形态 × 上下文 × 回显)(`technique`,`must_read: true`)。gate g4 断言源(§3「缺一＝g4 unmet」+按 `check_kind` 分 `evidence_ref`/`manual` 的可核项);A 轴五族格子清单与 DB 危险功能登记条活形式在 §1。
3. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— SQLi 静态研判误判自查:八族信号与正反对照(`pitfall`,`must_read: true`)。gate gz 断言源;八族可观察信号+§2 越权清单(裁决权优先级、禁止推翻 `machine_observed`)。

## `annex/` 原件(3 册,默认不读)

`investigation_protocol__case_law.md`(规程,含并入的 §10–§12 方言与载荷判例)·`applicability_matrix__payload_forms.md`(技法)·`known_misjudgments__case_law.md`(踩坑)。六段头齐(归属/读取纪律/内容性质/**置信度四值**/凭据纪律/路径基准);明文凭据;禁止抄录,只登 `<file:line>`。

## 下一跳

- [common/discipline/reading_protocol.md](common/discipline/reading_protocol.md) —— 怎么读知识库(rule 类,必读)
- `dynamic_prober` —— `verification_spec` 承接档;`extractor`/`code_restorer` —— 墙=`packing｜encryption｜obfuscation` 时的还原承接档
- [common/contract/vuln_per_point_audit.md](common/contract/vuln_per_point_audit.md) —— 逐点六件套唯一正源
- `chain_analyst` —— 跨类链与 DB 危险功能组合;`vuln_server_injection`(字符集)/`vuln_business_logic`(状态+窗口证据)—— 跨类定档的两处门禁差异