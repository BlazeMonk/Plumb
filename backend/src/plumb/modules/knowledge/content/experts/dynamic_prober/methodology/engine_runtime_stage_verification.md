---
title: "脚本引擎运行时阶段实测"
doc_class: "methodology"
owner: "dynamic_prober"
must_read: false
source: {kind: "external", ref: "public script-engine and runtime exploitation analyses reviewed 2026-10-28; generalized stage-verification patterns only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:dynamic_prober"}
    - {kind: "stage", match: "in:S11,S12,S15"}
    - {kind: "artifact_signal", match: "eq:script_engine_or_native_runtime"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
  prerequisites:
    - "heap、地址、对象、远程或蓝图专家提供 stage contract"
    - "contract 指明 tier、state、对象族或 chunk 边界"
    - "环境可重复回滚，且可生成 baseline、positive、negative 三对照"
  stop_conditions:
    - "contract 缺 stage 或对照 -> blocked 交原专家"
    - "tier 或对象族无法被当前环境真实触发 -> inconclusive"
    - "无损观测关闭，或异常不可恢复 -> blocked"
  neighbor_boundary: "上游阶段专家=假设 | dynamic_prober=单阶段实测 | chain_analyst=成链 | review_attack_validator=复验"
evidence_required:
  - "stage_contract_ref"
  - "environment_fingerprint"
  - "tier_or_state_observable"
  - "baseline_positive_negative"
  - "single_stage_marker"
  - "error_class_separation"
  - "worker_succession_and_recovery"
  - "recovery_and_recheck"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "授权 lab 中脚本引擎、Node native 运行时与压缩解码器阶段"}
---

## 正文

### 1. 阶段契约与适用性

先判断当前点合同是否声明脚本引擎、native 运行时或 transport decoder 阶段信号。未命中或无 applicable stage contract 时，在私有 `work/` 记录 `stage_applicability=not_applicable_no_contract`（不额外提交 `analysis_report.md` 或 `runlog.json`），本门禁可判 met，不得请求不适用合同。命中但合同缺失或要素不全时，保留 blocked/inconclusive。

命中后，按单阶段动作读取 `stage_contract_ref`，不合并上游蓝图中的其他阶段。每次测试前先确认：目标 build、架构、入口、请求归属、旧状态引用、隔离环境、崩溃恢复和测试期限。若 stage 依赖 lower-tier 状态或上一次堆布局，先确认它能被重放到同一 step，否则保留为 `blocked` 或 `inconclusive`，不得把组合跑成默认事实。

### 2. 观测对象

按以下顺序切换到本阶段专属观测点，逐点形成 baseline→candidate→negative→re-run 闭环：

1. **引擎 tier 状态**：确认 optimizer、interpreter、OSR、deopt 或 runtime callback 是否真实进入目标阶段；不得用理论推导替代实际 stage 判据。
2. **堆/栈布局**:：确认对象、数组、双视容器、backing store 或旧引用是否在目标 slot 上留驻并重复命中。
3. **地址/表状态**：确认锚点、对象头或表索引是否能在同一 worker 内重复读取；若 worker 演替会重新映射，必须记录 boundary 并试一次另行计数。
4. **对象与调度状态**：确认字段值、长度、引用计数、hidden-class、entry、signed/unsigned 警戒位和触发点是否维持一个可验证状态。
5. **解码器/流状态**：确认 parser error class、chunk boundary、固定内部缓冲追加、decoder state、重试状态和 worker 归属一次只推进一项。每次运行把“格式可解析”与“内存状态推进”分开记录；能解码成功而 native 状态未推进时不得判阶段通过。
6. **worker / isolate 边界**：确认状态是否跨 worker 继承或重新初始化，以及请求是否必然进入同一 isolate。

### 3. 单阶段触发

每条 stage 只用一个动作推进一个状态。若同一动作改变多个状态，调试排布直到每个状态独立可检。若无法隔离，记录下哪个变量混同，并把结论降为 `partial`，不得把混合观测当作 stage 通过。

### 4. 证据闭环

每个阶段至少落留 baseline、candidate、negative 和一次重跑。证据须包含 tier/状态号、对象族、入口、请求参数、目标 result type、异常栈或日志、崩溃或读回内容，以及恢复后的对齐 hash。缺任一项即 `partial` 或 `inconclusive`。得到的只写 `exists`、`not_exists` 或 `inconclusive`，不得合并成最终利用结论。

### 5. 结论映射

- `exists`：同一 stage 的 baseline/negative 均稳定，且 marker 可由两次 run 重演。
- `not_exists`：动作可稳定触发，但结果与 contract 不符，且有反例证据。
- `inconclusive`：tier 或对象族无法被当前环境触发；观测不可辨别；恢复不完整；或 stage 混入多个变量。

所有触发脚本和原始证据按 common 的 `dynamic_vulnerability_verdict` 逐点绑定，不改变现有输出目录。
