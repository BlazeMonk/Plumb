---
title: "安全加固绕过方案误判自查"
doc_class: "pitfall"
owner: "auth_auditor"
must_read: true
source: {kind: "manual", ref: "operator 2026-10-26", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:auth_auditor"}
  misjudge_signals:
    - "缺任一 vuln_* 输出或 blocking_controls 未闭合仍写终判"
    - "公开资料无关、版本错配或与目标代码冲突仍进入方案"
    - "只写常见绕过名词、编码或修改 header，不落具体输入"
    - "candidate 同时改变多个安全相关变量，baseline 不可对照"
    - "没有 baseline、negative control 或服务端 marker"
    - "verify.py 内置 IP、历史口令、无关 payload 或跨目标参数"
    - "把审计日志、audit-only 或注解当作真实加固"
    - "凭硬编码凭据存在就宣称认证可绕过"
    - "把前端隐藏、禁用或跳转当作服务端控制"
    - "把控制缺失写成已绕过"
    - "0 控制或 0 方案时没有登记检索词、分母和缺口"
  contrast_ref:
    - "experts/auth_auditor/methodology/investigation_protocol"
    - "experts/auth_auditor/techniques/applicability_matrix"
    - "common/contract/vuln_per_point_audit"
---

## 正文

### 1. 输入对账

- 已读取全部 `vuln_*` 的逐点目录、`point.json`、逐点审计报告、taint path 和验证设计。
- 上游缺 `blocking_controls` 或 `blocking_control_coverage` 不是 `covered` 时，本专家必须复制上游缺口，不得自行填充。
- 同一控制挡住多个 point 时保留统一 `control_id`，同时列出全部相关 `point_id`。
- 0 control 不是空白：必须写清分母、已扫描范围、无控制证据和补测缺口。

### 2. 公开资料自查

逐条核对：

1. `title`、`url` 或 `snapshot_ref`、`retrieved_at`、source type、组件版本是否完整；
2. 与目标组件、版本、默认配置和路径是否一致；
3. 公开绕过模式如何映射到具体代码行；
4. 目标实现与公开解释不同或相反时，是否终止成案；
5. 是否存在来源冲突，冲突是否保留而不是只选择有利来源。

社区资料边界：
- 社区 payload 只能作线索，不能单独支撑可行方案。
- 无权威来源可以，但 confidence 最多 `low`，并且登记检索词和 `source_not_found`。
- CVE 只能映射到相同产品、版本、配置和触发路径；版本不同必须写入差异。

### 3. 目标适配自查

- 每个方案都有具体执行面：URL、HTTP method、header、body 字段、对象字段、token、状态机步骤或调用序列。
- Candidate 只改变一个安全相关变量；前置账号、租户、状态、请求形态事先固定。
- 控制位置、原 sink 位置、控制执行顺序、组件版本、运行配置有一项 unknown，输出 `inconclusive`。
- 路由或中间件方案必须具备 route table、filter order 和 parser 实现；没有这些证据不得成案。
- 公开模式被目标代码否证时输出 `refuted_statically`，不得因来源权威而保留。

### 4. 三对照自查

每个可行方案必须包含下面三组输入，缺一不可：

1. **baseline**：原始候选在现有控制下被挡，仍可证明请求到达边界；
2. **negative control**：只改无关变量，证明控制仍然生效，不因请求异常或资源不存在而误判；
3. **candidate**：只改一个安全相关变量，理论上穿过同一控制并到达原 sink。

服务端成功信号优先级：

1. 服务端签发身份、session 或 token；
2. 返回目标资源或执行目标动作；
3. 响应族、长度、Content-Type 与另一服务端 marker 同时满足；
4. 审计/日志动作记录只作辅助，不能单独成为成功信号。

同一方案的失败模式必须写入。不能只写成功结果，也不能把前端响应差异当作服务端行为。

### 5. 脚本自查

- `verify.py` 只生成，不执行。
- 只允许 Python 标准库，不引入跨目标通用框架。
- 不内置 IP、域名、明文口令、私钥、证书、历史 cookie 或全局扫描行为。
- CLI 只接受 `--base-url`、`--variant`、`--authorization` 和 `--output` 类显式参数。
- 只执行 plan 里声明的请求序列。
- 输出请求、响应状态、关键 header、body 摘要、redirect 处理、session/token 传递和 marker 命中。
- 退出码固定：`0` 三组对照并命中候选信号，`1` not_bypassed，`2` inconclusive，`3` 前置缺失或脚本异常，`4` 请求超出 plan。
- 多步调用顺序、状态传递和状态断言在脚本中可见。

### 6. 终态自查

本专家只能输出：

```text
candidate | blocked | inconclusive | refuted_statically
```

以下状态不属于本专家：

- `bypassed | not_bypassed | control_absent`：归 `bypass_tester`；
- `confirmed | exists`：归动态验证或重放专家。

`machine_observed` 恒为 `false`。不得使用 `confirmed`、`bypassed`、`可绕过`、`已绕过` 作为术语结论。

### 7. 文件与空结果自查

- 每个 plan 固定包含 `plan.json`、`bypass_plan.md`、`public_evidence.md`、`verify.py` 和 `requests/`。
- 非 HTTP 入口输出 `not_request_triggerable.md`，禁止伪造 HTTP 请求。
- CSV 主键唯一，列数固定，缺口用空串，不写 `TODO` 或 `N/A`。
- 0 control、0 plan、0 source 都必须登记：检索词、扫描范围、上游缺口、负责人、重测条件。
- 文档与 `bypass_plan_index.csv` 的 `plan_id`、状态、来源、代码位置必须一致。
- 预算耗尽时，已识别方案必须有一个：“执行、保留、转交、或登记缺口”，不允许静默丢弃。
