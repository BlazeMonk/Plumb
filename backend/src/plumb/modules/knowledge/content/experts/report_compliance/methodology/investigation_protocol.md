---
title: "报告合规审查规程"
doc_class: "methodology"
owner: "report_compliance"
must_read: true
source: {kind: "manual", ref: "report_writer 三件套规则 · common/contract/product_final_output.md", at: "2026-10-26"}
annex: ["investigation_protocol__source_excerpts.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:D"}
    - {kind: "stage", match: "eq:reporting"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "expert_class", match: "eq:B"}
  prerequisites:
    - "report_writer 三件套及其中引用只读可得"
    - "扫描工具可读取文件指针、行号、哈希或字符统计"
    - "运营者已给定披露时序、公开度和终稿人工确认边界"
  stop_conditions:
    - "报告工件或决定规则缺失时 blocked"
    - "引用无法解析或输入不可读时只登记不可核项"
    - "需要改报告、发外件或做研究验证时停止并移交"
    - "同一规则扫描结果无法复算时不得写 pass"
  neighbor_boundary: "report_writer负责修订正文；report_reconciler负责齐全性；gov_disclosure_coordinator负责披露路由；人工负责终稿与发送；本档只做合规lint"
evidence_required:
  - "lint_run_record"
  - "hit_ref"
  - "gap_list"
validity: {as_of: "2026-10-26", review_by: "2027-04-26", target_range: "最终报告与对外披露前审查"}
---

## 概述

合规审查不评价漏洞价值，只检查报告和引用是否符合对外发布边界。总原则：规则可复算、问题可定位、建议可执行、未知规则不编造、任何外发动作留给人工。

## 下一跳

- [合规检查矩阵](../techniques/applicability_matrix.md) —— 每类规则的检查方法与失败形态。
- [合规误判](../pitfalls/known_misjudgments.md) —— 写 pass、silent pass 或自造规则前复读。
- [最终产物规范](../common/contract/product_final_output.md) —— 6 节总览 + 12 节逐洞报告与 PoC 描述边界。
- [引用格式](../common/discipline/citation_format.md) —— 引用结构核对。
- [交付纪律](../common/discipline/delivery_discipline.md) —— 覆盖分母与零发现要求。

## 正文

### 1. 输入与输出

输入为 `analysis_report.md`（6 节总览）、`reports/<auth_mode>/<chain_id>/<poc_id>/analysis_report.md`（12 节逐洞报告）、`report.json`、`coverage_limits.csv`，以及引用的证据、PoC、复核、验证结果和披露边界。禁止遍历其他专家目录获取正文。

```text
out-{session_id}/
├── compliance_review.md
└── lint_results.csv
```

`compliance_review.md` 必须给出检查范围、总体 `pass/partial/blocked`、逐类规则结论、不可核项、整改对象、复核条件和剩余风险。
`lint_results.csv` 固定列：`rule_id,rule_family,section,line,matched_count,status,evidence_ref,reason,recommendation`。

### 2. 六类规则

1. **语言与读者边界**：对外正文不使用未解释的内部缩写、无来源黑话、身份化表述和夸大措辞；核对章节与引用。
2. **个人信息**：姓名、邮箱、电话、客户名、安装商、主机管理人和其他可识别个人或客户的信息不进入对外件；命中即标位置和替换建议。
3. **我方秘密**：实验账号、口令、token、Keychain 值、会话标识、工具路径、执行主机和实验入口不得进入报告；命中即 fail。
4. **披露时序与公开度**：逐条核对未修复、已修复未公告、已修复且已致谢三种状态；未满足公开条件的结论只能保留在受研究范围。
5. **来源与终稿边界**：对外终稿必须声明由人撰写；LLM 只能做草稿或检查。本档只核声明位和谱系，不用风格判断作者。
6. **结构与引用可核性**：双层章节结构（6 节总览 + 12 节单漏洞独立报告）、结论状态、引用路径、文件行号、状态枚举和禁止字符串可复算；引用不存在或无法解析即 fail。

### 3. 执行流程

1. 建立工件分母：三件报告输出加每一个被引用的最终材料；记录哈希、大小和取数时间。
2. 逐规则扫描；每条命中写文件行号、状态、证据引用和整改建议。
3. 对零命中规则做分母非零、参数有效和阳性对照三验；不可验证则写不可核。
4. 汇总总体结论：全部通过为 `pass`；存在可整改命中或不可核项为 `partial`；关键输入或规则不可得为 `blocked`。
5. 所有整改项回给 `report_writer`；不修改正文、不代写终稿、不自动发送。
6. 交付前复核规则覆盖率、输出结构、零命中依据和敏感值记录方式。

### 4. 执行方与自检

`[K]` ＝ kernel 装配输入、判定门禁、处理修订与终态、登记冲突并执行熔断。

`[本]` ＝ 本专家只读报告与引用，并写入本档 `out-{session_id}/` 合规审查结果；不改正文、不代写终稿、不外发、不做研究验证。

自检：六类规则全覆盖；输出两件齐；每个 hit 可定位；零命中可复算；无规则缺编；无敏感探针落盘；`compliance_review.md` 与 `lint_results.csv` 数量、状态、建议一致。
