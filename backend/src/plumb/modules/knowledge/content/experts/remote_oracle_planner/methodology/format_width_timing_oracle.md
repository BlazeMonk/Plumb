---
title: "无回显格式串宽度时延观测规划"
doc_class: "methodology"
owner: "remote_oracle_planner"
must_read: true
source: {kind: "external", ref: "public no-leak memory primitive and network timing oracle analyses reviewed 2026-10-29; generalized observation planning only", at: "2026-10-29"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S15"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "stage", match: "eq:S10"}
  prerequisites:
    - "上游已给出格式化字符串、模板或宽字符转换候选，并确定入口与认证状态"
    - "请求可归属同一进程/worker，且目标具备可恢复 baseline"
    - "存在持续时间、吞吐、资源占用、日志速率或错误分层等可测承载"
  stop_conditions:
    - "无法证明同一 worker 或同一内联执行状态 -> blocked 交 arch_analyst"
    - "系统噪声、队列或限流造成时延不可分 -> inconclusive;不得输出存在结论"
    - "候选响应已有可读差异或日志通道 -> 优先使用强 oracle,本方法只作辅助"
    - "无恢复、无重复预算或需破坏性写入 -> 放弃观测"
  neighbor_boundary: "vuln_mem_primitive=原语假设 | vuln_rop_chain=写原语到控制流前提 | dynamic_prober=实测与采样 | arch_analyst=进程/worker 归属 | review_attack_validator=最终复验 | 本档=有界观测计划"
evidence_required:
  - "entry_and_auth_state_ref"
  - "worker_or_process_binding_ref"
  - "baseline_noise_sequence"
  - "positive_negative_width_controls"
  - "repetition_and_threshold_plan"
  - "recovery_and_budget_contract"
validity: {as_of: "2026-10-29", review_by: "2027-04-29", target_range: "无回显或弱回显格式化转换的授权远程观测；不包含目标运行实例外的流量"}
---

## 正文

### 1. 只把宽度时延当辅助 oracle

先寻找强 oracle：响应体、响应长度、状态类别、结构差异、日志、trace、性能计数器、缓存差异、可回读副作用。宽度时延只在以下条件同时具备时使用：

- 候选参数确实进入格式化/转换解释器；
- 请求可锁定同一进程、worker 或流；
- 目标低负载且能恢复；
- 可反复采样，且有明确的停止预算。

时延不能替代强证据，更不能直接推出控制流接管；它只能把“格式化解释存在”或“宽度单调变化”登记为待复验观测。

### 2. 安全序列设计

规划以下固定序列，禁止一步做写操作：

```text
baseline request
-> inert candidate without conversion
-> low-width candidate
-> medium-width candidate
-> high-width candidate
-> repeat baseline
-> negative field / unrelated parameter
-> recovery check
```

要求：

- 每一阶段读取同一服务指纹、进程/worker 标识和认证状态；
- 宽度只取少量量级，不照抄外部样本数值；
- 每个宽度写入一个候选，不混合多个参数；
- 正负控制字段形状一致，只改变解释语义；
- 阶段之间设置恢复和 cooldown，避免队列或 TLS 复用混淆；
- 请求体长度、连接形态、压缩和分块保持一致；
- 预先写明用户中止和崩溃后的恢复路径。

### 3. 可判定条件

只有当以下情况成立时，才把观测交回复验：

- 观测时间或资源消耗随宽度量级**单调分档**；
- 重复运行均能区分低/中/高档，且基线抖动在预先定义阈值内；
- 无关参数同形输入不产生相似差异；
- 恢复后 baseline 回到初始区间；
- 服务无不可解释的持续劣化。

若只出现一次慢响应，只能是 open item，不是结论。超时、连接重置、限流、日志落盘、后台任务、TLS handshake 和 JIT/预热都可能造成假阳性。

### 4. 过程记录

每个 plan 写：

- candidate_ref 与转换语义依据；
- same-worker custody 计划；
- 每档样本数、重复数、超时、丢弃规则和置信区间；
- positive/negative control；
- 目标资源观测承载；
- 恢复动作与最大请求数；
- 结果是否只支持“解释器 reached”、“语法 reached”、“路径 reached”三者之一。

### 5. 交接

本档不发包，不写 final verdict。`dynamic_prober` 执行后，观测结果交 `review_attack_validator` 复验；若需要从观测走向原语、重启检查或写原语，再由 `remote_oracle_planner` 制定下一轮 plan，并回到 `vuln_mem_primitive` / `vuln_rop_chain` 的证据要求。
