---
title: "运行时解码器与原生状态远程观测规划"
doc_class: "methodology"
owner: "remote_oracle_planner"
must_read: true
source: {kind: "external", ref: "public runtime, transport-codec, and native-state exploitation analyses reviewed 2026-10-28; generalized request-oracle patterns only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S15"}
    - {kind: "network_exposure", match: "eq:remote"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "network_exposure", match: "eq:local_only"}
  prerequisites:
    - "入口、认证、编码方向、解析器、runtime codec 和 worker 归属已由上游产物提及"
    - "至少一个响应、日志、状态或崩溃通道可承载观测"
    - "同一目标有可恢复基线与测试预算"
  stop_conditions:
    - "无法证明请求归属同一进程、worker 或流 -> blocked 交 arch_analyst"
    - "格式上限或路由固定长度使目标状态不可达 -> 输出不可达契约"
    - "崩溃、格式错误、认证错误和环境故障不可区分 -> inconclusive"
    - "无恢复动作或预算 -> blocked"
  neighbor_boundary: "surface_mapper=入口与功能域 | arch_analyst=进程与隔离 | vuln_mem_primitive=原语假设 | heap_layout_planner=布局 | binary_symbol_resolver=地址 | dynamic_prober=实测 | review_attack_validator=复验 | 本档只输出有界观测计划"
evidence_required:
  - "entry_auth_and_direction"
  - "parser_or_transform_owner"
  - "worker_pool_or_isolate_ref"
  - "baseline_success_failure_cleanup_sequence"
  - "observable_delta_and_controls"
  - "bounded_budget_recovery_recheck"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "远程请求体解码、响应导入解码、流式解析和 runtime native state 的授权 lab 观测"}
---

## 正文

### 1. 方向与归属

先区分两类输入方向。`inbound` 指网络请求体经网关、body parser 或 inflation middleware 到达 runtime codec。`outbound` 指产品在导入、代理、fetch、回调或同步功能中解析外部响应体。两者不能共用自己的响应编码、截断或错误传播结论。

对每个方向先固定入口、方法、身份、网关规则、长度/分块限制、解析器 owner、codec owner、worker/线程/隔离模型、返回错误类别、响应承载和日志通道。无法确认外部输入是否真正到达 codec 时，先交 `arch_analyst` 或 `surface_mapper`，不得凭统一格式测试下结论。

### 2. 运行时面分型

JS/Wasm 执行面先固定 script→interpreter→JIT→自然调度的状态顺序，再规划长度递增、slow path、回调、Map/Structure transition、编译或退出版本触发。native appliance 解析面先定位可控 parse 子段、counter、固定数组、对象表、response 差异和日志错误入口；补丁差异只是候选提示，不能替代当前 build 的状态证据。

### 3. Worker custody

规划前确定模型类型：

- 单进程顺序处理；
- 固定线程池或 worker pool；
- 每请求、每流或每任务创建 worker；
- 连接级、租户级或会话级粘滞；
- 不同入口共享同一 worker 或 decoder state；
- worker 失败后自动重启、复用旧输入或丢弃状态。

每条计划必须写出请求归属：首个请求落在哪个 slot；后续请求如何命中或绕开该 slot；worker 演替后哪些地址、输入缓冲、状态对象、会话和缓存继续存在。没有办法保证归属时，只能输出探针组，不输出状态继承结论。

### 4. Grooming 序列

用于维持 decoder/worker 状态的最小四步：

```text
baseline request
-> successful codec request
-> candidate state request
-> cleanup / recovery request
```

每次运行记录顺序号、入口、请求或响应长度、编码分支、响应类别、日志类别、worker 指纹、恢复前状态和恢复后重测。不要把成功请求、失败请求和候选请求混合成一个批量阶段；也不要把正常池流量误当为 grooming。

### 5. 有界观测

- 每条消息只推进一个 parser error class、chunk 边界、stream state、decoder buffer 或 native state transition。
- 每个候选观测写阳性对照、阴性对照、判定阈值和不可区分错误类别。
- 优先使用响应类别、长度差、结构差、日志或副作用作为强 oracle；时延只作为辅助弱 oracle，不得单独定存在。
- 输出通道本身被压缩、转码或截断时，先规划可读的原始差分；不可读时切换承载通道。
- 每个候选状态写重复阈值、失败阈值、最大消息数、中止条件和恢复检查。
- 禁止把扫描当作 grooming；有限重试只能证明局部重复，必须写重测和阈值，不得外推为长期稳定。

成功、恢复后的环境指纹、崩溃类别和 residual state 必须分别记录。若解码成功但目标 native 状态没有推移，验证结果只是 `format accepted`，不是 `memory state advanced`。
