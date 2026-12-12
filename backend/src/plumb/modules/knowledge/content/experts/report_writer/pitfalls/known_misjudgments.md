---
title: "报告误判与反例"
doc_class: "pitfall"
owner: "report_writer"
must_read: true
source: {kind: "retro", ref: "报告交付审查、历史退回案例与 0day_Rubbish 写作复盘", at: "2026-12-07"}
annex: ["known_misjudgments__case_law.md"]
constraints:
  applies_to: [{kind: "expert_class", match: "eq:D"}, {kind: "stage", match: "eq:S16"}]
  misjudge_signals:
    - "把 partial 写成基本完成或把 candidate/unresolved 升格为 confirmed"
    - "把登录后 RCE 写成 unauth_rce，或未交代链头移除了哪道认证门"
    - "单漏洞报告缺 12 节骨架、代码机理、数据流图、阴性对照或把多漏洞混写"
    - "编造源码行号、n-day 冒充 0-day、隐瞒仿真局限、截断复核/缺口或泄露我方秘密"
  contrast_ref:
    - "experts/report_writer/methodology/investigation_protocol"
    - "experts/report_writer/techniques/applicability_matrix"
    - "common/contract/product_final_output"
    - "common/discipline/lab_repro_banner"
evidence_required: ["report_ref", "coverage_ref", "independent_review_ref"]
validity: {as_of: "2026-12-07", review_by: "2027-06-07", target_range: "最终报告装配阶段"}
---

## 概述

本篇保存报告装配与技术写作的常见误判。交付前逐条反向核对；命中后先修正对应报告或降级结论，再进入最终自检。

## 下一跳

- [报告装配规程](../methodology/investigation_protocol.md) —— 12 节单漏洞报告与 6 节总览规程。
- [报告写法矩阵](../techniques/applicability_matrix.md) —— 出版级写法标准与 `g2` 自检。
- [交付纪律](../common/discipline/delivery_discipline.md) —— 状态、缺口与零发现要求。
- [复现标签](../common/discipline/lab_repro_banner.md) —— confirmed 证据条件。

## 正文

### 1. 状态被措辞绕过或证据被升格

症状：验收未满足却写“基本完成”；或仅凭静态分析、单次响应、HTTP 200 状态码就把 `candidate`/`unresolved` 写成 `confirmed`。
处置：只有机器观测、复现包与最终盲重放齐备才写 `confirmed`；否则保留原判并列明待补验证。

### 2. 单漏洞报告写成敷衍摘要或多漏洞混写

症状：`reports/<auth_mode>/<chain_id>/<poc_id>/analysis_report.md` 只有几段泛泛描述（缺少代码机理、数据流图、阴性对照、分层修复或 CWE/CVSS），或把多个 PoC 混在同一文件。
处置：严格一 PoC 一份独立 12 节报告，并在 `report.json.findings[]` 一一绑定 `report_path`；产品总览 `analysis_report.md` 仅做 6 节导航与汇总。

### 3. 单侧动态验证与隐瞒验证边界

症状：第 9 节只贴一条“执行成功”的日志，没有良性输入阴性对照、安全分支门禁对照，也不交代仿真/容器环境补充项或未证变体。
处置：阳性运行、阴性对照、门禁对照（如适用）与负面局限必须并列呈现，让读者准确判断因果紧度与复现边界。

### 4. 认证边界混淆与新颖性夸大

症状：需要有效登录态、文档化出厂初始管理员口令或“校验旧口令 + 首次登录强制改密/EULA”标准初始化流程的能力被放入 `unauth_rce`；或链头使用了已知 CVE（n-day）却在概述里笼统宣称整链为新 0-day。
处置：`unauth_rce` 必须通过生产稳态生存测试（管理员正常首登改密后仍有效）；否则必归 `auth_rce`。第 3 节讲清每道门与绕过机制；第 1.3 节明确排重已知 CVE 并区分 n-day 链头与新汇点。

### 5. 覆盖隐藏、复核截断或私改上游原值

症状：未覆盖面写“其余无风险”、删减独立复核反对意见或 `open_items`、按叙事重排严重度或计数。
处置：`coverage_limits.csv` 与总览第 5 节完整呈现分母、未查面、反对意见与上游原值；有异议只登记为建议，不改事实。

### 6. 源码编造、大段转贴与脱敏遗漏

症状：凭印象编造未核实的函数名/行号；或整文件粘贴源码与长日志；或把实验机公网 IP、我方账号口令、token、私钥写入报告。
处置：只从只读源码树核实并摘录 10–30 行核心机理代码，原始长日志改用上游 `dl:/ev:/ar:` 引用；彻底脱敏我方环境与私密信息。

### 7. 修复建议流于泛泛清单

症状：第 11 节只写“加强输入过滤、升级版本、最小权限”等无代码落点的通用口号。
处置：按“根除漏洞类 → 输入/权限纵深防御 → 链头/认证加固 → 回归测试 → 运维缓解”五层落到具体函数/字段/配置边界。
