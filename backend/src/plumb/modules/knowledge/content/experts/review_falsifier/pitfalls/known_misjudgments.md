---
title: "结论反驳误判：信号、纠正与无结果归因"
doc_class: "pitfall"
owner: "review_falsifier"
must_read: true
source: {kind: "manual", ref: "运营者裁定 2026-10-26：审查结论必须用反驳视角验证；contracts §3/§4.2；catalog §3.2/§5.2；common/contract/vuln_per_point_audit.md；历史判例见 annex", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "stage", match: "eq:S14"}
  misjudge_signals:
    - "报告只有“未发现反证”，没有当前 claim_id 的必要条件与反驳方法"
    - "refuted 没有行号、配置键、原始命令输出、控制点或 next_expert"
    - "把 survives 写成 confirmed、成立或动态验证通过"
    - "用 0 命中、超时、无响应或输出截断证明输入结论错误"
    - "next_expert 是多个专家但没有 primary owner，或 required_analysis 无法执行"
    - "输入混入上游自由文本正文或引用上游结论作为反证"
  contrast_ref:
    - "experts/review_falsifier/methodology/investigation_protocol"
    - "experts/review_falsifier/techniques/applicability_matrix"
    - "common/contract/vuln_per_point_audit"
---

## 概述

本篇在交付前强制自检。证伪不是证明结论可信，而是主动找最可能推翻输入结论的条件；证据不是越多越好，必须针对当前必要条件并有可回溯位置。

## 下一跳

- [结论证伪规程](../methodology/investigation_protocol.md) —— 固定分母、判定线与移交。
- [结论反驳技法矩阵](../techniques/applicability_matrix.md) —— 选择反驳条件与 next_expert。
- [基座阅读协议](../common/discipline/reading_protocol.md) —— 读取与证据纪律。
- [证据外置纪律](../common/discipline/evidence_externalization.md) —— 原始命令与输出写法。

## 正文

### 1. 常见误判

| 族 | 可观察信号 | 纠正动作 |
|---|---|---|
| 结论错读 | 报告没有复述输入结论的语言，反驳针对另一个漏洞或相似 payload | 回读 claim_id 与 claim object，逐条对齐 claim_owner_expert、point or chain id、版本和位置 |
| 弱反证 | `counter_evidence.csv` 只有模型自评、他人结论或“看起来不可能” | 用规程的四类只读证据替换；不可观察改 open_proof_gap |
| 静默当缺席 | 一条 0 命中被写成“不存在”或“入口不可达” | 加正向对照与作用域；没有则 open_proof_gap |
| 越权确认 | `survives` 被写成 confirmed 或 high confidence | 明确写“当前反驳未推翻”，需动态证据则交 dynamic_prober / review_attack_validator |
| 驳回缺失 | `claim_holds=no` 但没有具体驳倒条件、位置与控制点 | 写 attacked_condition、rebuttal_reason、evidence_refs、control_point、next_expert 和 required_analysis |
| 范围缺失 | 一族漏洞、一条链或多接口被合并成一行 | 每个 point、chain 和独立变体一行，必需解决有限 source claim 分母 |
| 运行态错位 | source claim 的代码/制品与 target 指纹、版本或 instance 不一致 | 拒用该 evidence；sca_analyst 或 chain_analyst 修正，当前 result 最多 open_proof_gap |
| 证据污染 | 输入混入上游自由文本正文，或反证本身只是上游结论 | kernel 重派;无法完整去除只允许 open_proof_gap，禁止沿用上游推理 |
| 无下一步 | refuted/open_proof_gap 缺 next_expert 或 required_analysis | 按技法矩阵指定一个 primary next expert 与可执行分析 |
| 覆盖缺口不明 | “未发现反证”后没有列出未验证条件和边界 | 写已反驳、未反驳、不可观测和需移交的四类清单 |

### 2. 无结果归因

任何“无 / 0 命中 / 超时 / 不可见”都必须先归因，再决定能否用作证据：

| 归因 | 判定 |
|---|---|
| 作用域不足 | 补树路径、文件数、时间窗、实例或配置面；无法补则 open_proof_gap |
| 检索式错误 | 给查式与预期证据，再用正向对照验证；否则不可用 |
| 响应不可观察 | 记“当前只读面不可判定”，动态特征交 dynamic_prober |
| 输出截断 | 终止后的结论行不清；不可用作反证 |
| 工具版本或语义差异 | 核对工具结果能分开 source expert 声称的运行态与 review_falsifier 本机；否则 `sca_analyst` 复核 |
| 时间窗或实例化差异 | 对齐时间窗、container、target hash 与 service id，必要时交 chain_analyst 或 arch_analyst |
| 不可归因 | 在 result row 记 `undetermined`，不得记 refuted 或 survives |

### 3. 交付前自检

交付前每个 result row 逐条答：

1. 是否攻击的当前 claim_id，而非相似结论？
2. 是否已列出每个必要条件？
3. 是否至少有一次针对当前 claim 的具体反驳？
4. 每条反证是否包含作用域、证据引用和原始输出？
5. `claim_holds` 是否明确写出 yes / no / undetermined？
6. refuted/open_proof_gap 是否同时给出 next_expert 和 required_analysis？
7. survives 是否被误写成 confirmed？
8. 是否存在一条依据静默无结果或模糊文本的结论？
9. 逐 claim 是否覆盖 TaskPack 声明分母？
10. 是否把范围外的新材料标为 out_of_scope 而非扩张审查？

任一条不成立，不得置 achieved；缺证据时降 open_proof_gap，条件完整但未覆盖时置 partial，输入不可得置 blocked。
