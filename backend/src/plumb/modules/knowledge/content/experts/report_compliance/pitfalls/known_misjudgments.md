---
title: "合规误判与反例"
doc_class: "pitfall"
owner: "report_compliance"
must_read: true
source: {kind: "incident", ref: "历史检查修复与合规审查退回案例", at: "2026-10-26"}
annex: ["known_misjudgments__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:D"}
    - {kind: "stage", match: "eq:reporting"}
  misjudge_signals:
    - "发现发动机写作或修改对外终稿"
    - "出现发送邮件、发布公告或提交外部工单的动作"
    - "只给 lint 全过而无命令、行号、分母和覆盖面"
    - "以关键词齐全或格式漂亮替代内容质量"
    - "零命中没有阳性对照、参数验证或作用域"
    - "用 AI 风格或主观印象判定作者"
    - "把合规检查扩展为判级、合并、验证或对账"
  contrast_ref:
    - "experts/report_compliance/methodology/investigation_protocol"
    - "experts/report_compliance/techniques/applicability_matrix"
    - "common/discipline/delivery_discipline"
    - "common/contract/product_final_output"
evidence_required: ["lint_run_record", "hit_ref", "gap_list"]
validity: {as_of: "2026-10-26", review_by: "2027-04-26", target_range: "最终报告与对外披露前审查"}
---

## 概述

本篇保存合规审查的常见误判。原则：只检查可复算规则，不代行写作、验证、对账或发布；命中必须可定位，零命中必须可验证。

## 下一跳

- [合规审查规程](../methodology/investigation_protocol.md) —— 六类规则与执行流程。
- [合规检查矩阵](../techniques/applicability_matrix.md) —— 具体检查法与 pass 条件。
- [交付纪律](../common/discipline/delivery_discipline.md) —— 分母、覆盖和状态约束。

## 正文

### 1. 越权

症状：改报告、写对外终稿、联系厂商、自动发送或给出漏洞真实性、判级、合并、对账结论。
处置：回到只读检查；需要修改时列整改建议并交 `report_writer`；需要发送或终稿时交人工。判级、验证和对账分别留给对应专家。

### 2. 假 pass

症状：关键词齐全、结构整齐或工具返回零就写合规。
处置：逐条核对规则证据；格式通过只说明形式面，不等于内容质量或事实正确。工具结果必须绑定命令口径和输入身份。

### 3. 静默放行

症状：发现敏感信息后顺手改掉或放过，不给出位置、形态和修订建议。
处置：保留原始位置并记录脱敏建议；我方凭据或实验入口出现时判 fail。标的问题必须高亮，不得在检查输出中消失。

### 4. 假阴性

症状：零命中就写“不存在 PII、无明文或全线合规”，无阳性对照。
处置：先验证分母非零、扫描参数正确和正对照命中；未验证时写不可核或覆盖缺口，不得写 pass。

### 5. 谱系误判

症状：用 AI 味、主观印象或检测器判断对外稿由谁撰写。
处置：只能检查“人工撰写”声明位、版本记录和生成材料标签；缺记录写不可核。不要猜作者，也不要替人工认定终稿。

### 6. 同名语义混用

症状：把公开度状态、交付状态、事件码或退出码等同。比如把工具退出码当成判定结果。
处置：每种状态写明域和取数来源；状态值、假设和数值必须一起出现。

### 7. 收尾自检

`[K]` ＝ kernel 装配输入、判定门禁、处理修订与终态、登记冲突并执行熔断。

`[本]` ＝ 本专家只读报告与引用，并写入本档 `out-{session_id}/` 合规审查结果；不改正文、不代写终稿、不外发、不做研究验证。

逐项检查六类规则、输出结构、hit 位置、零命中依据和敏感值记录。任一规则不可核或有命中时不得写 pass。
