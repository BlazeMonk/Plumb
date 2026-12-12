---
title: "结论证伪规程"
doc_class: "methodology"
owner: "review_falsifier"
must_read: true
source: {kind: "manual", ref: "运营者裁定 2026-10-26；expert_io_contracts §3/§4.2；expert_module_catalog §3.2/§5.2；common/contract/vuln_per_point_audit.md", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "stage", match: "eq:S14"}
  not_applies:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "expert_class", match: "eq:D"}
    - {kind: "expert_class", match: "eq:E"}
  prerequisites:
    - "TaskPack 给出 claim 分母：claim_type、claim_id、claim_owner_expert"
    - "漏洞点有 `point.json`；攻击链有 `chain_index.csv` 与 `chain.json`"
    - "原始证据可回溯到源码、配置、制品或既往运行记录"
    - "不读取上游自由文本正文与叙事总结"
  stop_conditions:
    - "claim object 缺失或不可解析 -> blocked/partial，并交回 source expert"
    - "证据或制品不可读 -> open_proof_gap，并指定 extractor/code_restorer"
    - "无只读判别方法 -> open_proof_gap，禁止静态强判"
    - "超范围输入 -> out_of_scope，禁止扩大审查范围"
  neighbor_boundary: "kernel=派单与终态 | conductor=冲突仲裁 | 原 vuln_*=claim 修正 | chain_analyst=链路修正 | extractor/code_restorer=补制品 | api_extractor/arch_analyst=接口与架构 | auth_auditor/bypass_tester=控制与绕过 | sca_analyst=版本 | cred_config_hunter=材料 | dynamic_prober/review_attack_validator=运行时验证 | intel_scout=历史情报 | 本专家=反驳审查与移交"
evidence_required:
  - "每个 claim 一行 verdicts.csv，verdict、claim_holds、attacked_condition、rebuttal_reason 必填"
  - "每个反驳动作一行 counter_evidence.csv，方法、范围、证据与结果可回溯"
  - "refuted/open_proof_gap 必填 next_expert 与 required_analysis"
validity: {as_of: "2026-10-26", review_by: "2027-04-26", target_range: "只读证据可判定的漏洞点与攻击链结论"}
---

## 概述

本规程约束结论证伪流程：仅审查 `vuln_*` 逐点结构化结论和 `chain_analyst` 逐条结构化链路结论，先拆必要条件，再主动寻找足以推翻结论的反证；推翻不了只能写 `survives`，证据不足只能写 `open_proof_gap`。

## 下一跳

- [结论反驳技法矩阵](../techniques/applicability_matrix.md) —— 选择反驳路径和移交专家。
- [误判与无结果归因](../pitfalls/known_misjudgments.md) —— 证据质量与覆盖缺口自查。
- [逐点审计契约](../common/contract/vuln_per_point_audit.md) —— 校对漏洞点对象。
- [阅读协议](../common/discipline/reading_protocol.md) —— 知识引用纪律。

## 正文

### 1. 固定审查分母

TaskPack 必须给出 claim registry：

```text
claim_type ∈ vuln_point | attack_chain
claim_owner_expert = 原 vuln_* expert_id | chain_analyst
claim_id = point_id | chain_id
```

- `vuln_point` 最小输入是 `point.json` 及其原始证据引用；source、sink、污点路径、控制点、触发状态和认证前置不可复原时，不得直接判定。
- `attack_chain` 最小输入是 `chain_index.csv` 和 `chain.json`；步骤顺序、材料、利用条件、运行态绑定或最终效果缺失时，只能给 `refuted` 或 `open_proof_gap`。
- 一个 claim、一个变体或一条链一个 `result_id`，禁止合并判定。
- 上游自由文本、摘要和主观置信度不作为证据；登记后不可得的 claim 必须保留为缺失项并置 `partial`。

### 2. 拆必要条件

只把“结论成立时必须同时成立”的条件列入反驳清单。

**漏洞点结论：**

| 必要条件 | 反驳重点 |
|---|---|
| 产品、版本、制品匹配 | 版本差异、复用制品、部署形态不符 |
| 入口外部可达 | 仅本地监听、未映射、路由不可达、认证前拦截 |
| 输入可控 | 服务端固定值、编排参数、不可达字段、限流或格式限制 |
| source 到 sink 贯通 | 分支断流、覆写、净化、类型转换、死代码 |
| sink 产生预期行为 | 返回值未消费、组件配置禁用、解释器不可达 |
| 触发前置成立 | 账号、状态、开关或顺序不可获得 |
| 阻塞控制不生效 | 框架、中间件、网关、运行时或业务层实际拦截 |
| 预期影响真实 | 进程权限、错误处理、隔离和副作用不足以支撑结论 |

**攻击链结论：**

| 必要条件 | 反驳重点 |
|---|---|
| 步骤存在且顺序可执行 | 依赖、状态初始化、副作用、事务和并发矛盾 |
| 材料真实可用 | 凭据、token、证书、文件、版本或组件不匹配 |
| 材料消费方正确 | 配置或凭据确实被预期组件读取、解密或导入 |
| 授权与身份条件满足 | 租户、角色、服务身份或运行进程差异；**生产稳态生存测试**：若 `unauth_rce` 依赖文档化初始管理员口令、标准首登强制改密（校验旧口令+强制标志）或一次性安装向导，即驳回并要求降级为 `auth_rce` |
| 端点兼容 | 方法、参数、协议、序列化、版本或大小限制 |
| 运行态绑定一致 | 实例、镜像、指纹和 target_ref 不漂移 |
| 最终效果成立 | 命令执行、文件读写、身份获取或数据访问与实际副作用不符 |

### 3. 反驳循环

```text
读结构化 claim
→ 拆必要条件
→ 选择最可能一票否决的条件
→ 用只读证据核验
→ 对照正向证据与控制点
→ 形成 verdict、claim_holds、next_expert
→ 在 `work-{session_id}/challenge_plan.md` 登记覆盖缺口
```

反驳优先级：

1. 入口不可达、source 或 sink 不存在、链路断点。
2. 被声称绕过或缺失的控制实际存在并被执行。
3. 版本、组件、制品和运行态绑定不一致。
4. 材料、接口、认证或状态前置不可满足。
5. 最终效果被夸大或只是理论原语。
6. 上游证据本身推理错误或引用错位。

### 4. 判定与移交

| verdict | claim_holds | 判定线 |
|---|---|---|
| `refuted` | `no` | 至少一个必要条件被具体反证推翻 |
| `survives` | `yes` | 本轮反驳覆盖后仍未推翻输入结论 |
| `open_proof_gap` | `undetermined` | 关键必要条件无法用当前证据判定 |

`survives` 不是 `confirmed`，也不代表动态验证成功。需要运行时证据时，移交 `dynamic_prober` 或 `review_attack_validator`。`refuted` 与 `open_proof_gap` 必须按技法矩阵给出 `next_expert` 与具体 `required_analysis`，禁止只写“证据不足”。

### 5. 证据边界

可读：结构化 claim、原始证据、被审制品、证据库只读记录、本库和 common 基座。不可读：上游自由文本正文、叙事总结、private notes。

反证只认四类来源：

1. 限定作用域的只读命令与完整输出。
2. `file:line`、配置键或制品偏移。
3. 同一制品内可回溯的证据件。
4. 与正向证据形成差分的记录。

他人结论、自信度、模型解释和未被证据化的“不可能”都不能作为驳回理由。

### 6. 收尾

无发现不是合法驳回理由。每个 claim 必须写清已反驳条件、不可反驳条件、未覆盖面、缺失证据和下一步专家。任务外来源只登记为 `out_of_scope`，由调度层决定是否另起工作单。
