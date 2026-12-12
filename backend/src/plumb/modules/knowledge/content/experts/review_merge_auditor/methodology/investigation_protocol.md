---
title: "根因合并审计规程"
doc_class: "methodology"
owner: "review_merge_auditor"
must_read: true
source: {kind: "manual", ref: "AGENTS.md;expert_io_contracts.md §4.2;expert_module_catalog.md §3.2", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "stage", match: "eq:S13"}
  not_applies:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S14"}
  prerequisites:
    - "TaskPack 已给出候选分母、candidate_id、source_expert_id、candidate_kind 和证据引用"
    - "每条候选可定位到组件、入口、sink、数据流、控制缺口或修复面，或已登记缺口"
    - "当前任务只做只读比对，不执行目标、不重写 PoC、不判级"
  stop_conditions:
    - "分母缺失或大面积根因字段缺失 -> blocked，需要上游漏洞或链路专家补结构化字段"
    - "个别候选缺根因字段 -> 该条 unknown，不阻断其他候选"
    - "同一位置多类型申报或主条目冲突 -> conflict，移交给 conductor"
    - "需要目标机器确认两处触发面是否同一 -> 移交 review_attack_validator"
  neighbor_boundary: "上游漏洞与链路专家=产出候选｜本专家=按根因组合并｜review_attack_validator=机器触发验证｜review_severity_ranker=根因组判级｜review_falsifier/review_reanalyst=补证或独立重算｜conductor=裁决冲突"
evidence_required:
  - "每条候选一行 merge decision"
  - "每个根因组一行 root cause group"
  - "每个合并组有共同根因、成员、修复面与排除边界"
validity: {as_of: "2026-10-26", review_by: "2027-04-26", target_range: "同一 TaskPack 的候选分母"}
---

## 概述

本规程用于把重复上报的已产出漏洞合并为根因组。合并单位不是漏洞类型、接口名或 CVE 编号，而是**同一处可由同一修复方案覆盖的缺陷**。

## 下一跳

- [技法矩阵](../techniques/applicability_matrix.md) —— 常见候选形态的合并与排除规则。
- [误判负样本](../pitfalls/known_misjudgments.md) —— 输出前防止误并、漏并和计数漂移。
- [阅读协议](../common/discipline/reading_protocol.md) —— 只读证据与引用纪律。

## 正文

### 1. 候选分母

从 TaskPack 读取输入分母，记录：

```text
candidate_id
source_expert_id
candidate_kind
vulnerability_class
component_ref
entry_ref
entry_parameters
sink_ref
dataflow_signature
control_gap
fix_scope
evidence_refs
```

`candidate_kind` 可为单点漏洞、链路、组件级缺陷或凭据类缺陷。分母以输入条目数为准，禁止按产品、版本、构建号或接口参数名拆分自增。

### 2. 根因指纹

对每条候选计算或登记根因指纹。建议使用以下六段的规范化拼接后计算 SHA-256：

```text
component_ref
root_defect_ref
sink_ref
dataflow_signature
control_gap
fix_scope
```

规范化要求：

- 路径按目标工程实际文件路径比较，不做无关大小写折叠。
- 接口参数名仅用于判断映射，不作为根因本身。
- 请求方法、Content-Type、载荷编码和字段别名必须先映射到真实 handler 与后端变量。
- 等价的反编译逻辑、函数名常量差异和平台地址差异不改变根因指纹。
- 版本或构建号进入 `component_ref`，但同一根因在不同构建中的重复报告仍应归入同一组。

### 3. 可以合并的标准

只有以下条件全部成立，才允许将候选归入同一根因组：

1. **同组件**：目标组件、文件、服务、制品或包一致，或有证据证明是同一代码逻辑的构建差异。
2. **同缺陷**：存在同一处源代码、配置、规则、凭据校验、算法或底层组件缺陷。
3. **等效数据流**：候选输入能沿同一 handler、函数、数据流或调用链影响同一后端变量或 sink。
4. **同控制缺口**：缺少的 sanitizer、校验器、授权门、签名检查或隔离边界相同。
5. **单一修复面**：指得出一个明确的函数、规则、补丁、升级或配置修复点，可同时移除全部成员的根因。
6. **证据可回溯**：每个成员能通过结构化证据引用追溯到该组件、数据流、控制缺口和修复面。

满足以上条件时，`merge_decision` 为：

- 主条目写 `canonical`。
- 重复成员写 `merge_into`，并在 `root_group_id`、`merge_rule`、`evidence_ref` 中说明归入原因。

### 4. 同一接口不同参数

- 多个参数名、字段别名、请求方法、编码形式或 payload 变体解码后进入同一 handler、同一后端变量和同一 sink，且控制缺口相同：合并。
- 同一接口中仅部分参数链路抵达未修复 sink：只合并抵达该 sink 的候选，不把其他参数候选并入。
- 不同参数分别进入不同 handler、sink、校验点或修复点：不合并。
- 同一参数能触发注入和文件读写等不同 sink：不自动合并，按 sink、数据流和控制缺口判断。
- 报告只有接口名和 payload，缺 handler、sink 或数据流证据：`unknown`，补证后再比。

禁止把同一接口每个参数或每种编码机械重复计数，而不说明其是否落到同一根因。

### 5. 不合并标准

出现任一情况即判 `independent`：

- 只有漏洞类型相同，但组件、sink、数据流或控制缺口不同。
- 同一接口、不同 handler 或不同路由进入不同缺陷。
- 相邻代码行、不同格式串、不同 sanitizer 遗漏或不同认证模型。
- 同一 sink 可通过多个不同修复点分别修复，说明缺少单一修复面。
- 同一底层 CVE 在不同组件实现中被触发，或同一 CVE 包含多个补丁段。
- 不同凭据、不同默认口令、不同证书或不同密钥位置。
- 基础漏洞与由其构成的不同攻击链不互并；攻击链重复只在链路分母内比较。
- 两个攻击链使不同身份原语或产生不同最终效果。
- 证据只有叙述相似、时间接近或报告来源相同。

### 6. 主条目选择

同一根因组只保留一个主条目，成员不删除。选择顺序如下：

1. TaskPack 已指定 canonical 或既有根因组有稳定主条目时，继续使用。
2. 优先选择直接根因证据最完整的候选。
3. 若证据强度相同，优先选择无身份前提的入口。
4. 若仍相同，选择最短数据流或拥有最完整接口与 sink 映射的候选。
5. 不得为了计数目标改主条目；必须更换时先写 `conflict` 移交 `conductor`。

主条目应能代表根因和修复面；认证、方法、参数或包装差异在成员行或报告说明中保留，不因归并丢失。

### 7. 输出报告

`merge_decisions.csv` 覆盖每个输入候选，不允许遗漏、删除或改写 candidate_id。

`root_cause_groups.csv` 覆盖每个根因组；多成员组必须逐列写明成员、根因、入口、sink、数据流、控制缺口、修复面、共同证据和排除边界。

`merge_report.md` 固定五节：

1. **分母与方法**：输入条数、比较字段、方法边界和证据来源。
2. **合并结论摘要**：根因组数、主条目数、合并条数、独立条数、冲突和未知数。
3. **根因组清单**：每个多成员组列出主条目、成员、共同根因、共同数据流、控制缺口、修复面和证据。
4. **不合并说明**：独立组和被排除的相似候选，写明组件、入口、sink、数据流或控制缺口差异。
5. **冲突与缺口**：`conflict`、`unknown` 的原因、缺什么字段、由哪个专家补。

每个合并组以 `RG-<序号> <根因名>` 为标题，逐项说明主条目、合并成员、根因、组件入口、sink、数据流、控制缺口、统一修复面、排除的相似候选及其原因。

### 8. 计数闭合

逐候选计数必须满足：

```text
input_count = canonical_count + merge_into_count + independent_count
             + conflict_count + unknown_count
```

另给：

```text
root_group_count = canonical_count + independent_count
multi_member_group_count = canonical_count
merged_candidate_count = merge_into_count
```

所有计数由 `merge_decisions.csv` 直接统计得出；报告中的计数必须与 CSV 完全一致。禁止把被并入候选从分母中删除，禁止用产品、版本、构建或接口参数自动乘积分母。
