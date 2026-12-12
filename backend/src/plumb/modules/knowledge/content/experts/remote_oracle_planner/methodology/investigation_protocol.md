---
title: "远程原语观测与请求序列规划"
doc_class: "methodology"
owner: "remote_oracle_planner"
must_read: true
source: {kind: "manual", ref: "2026-10-28 remote binary exploitation review", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S15"}
    - {kind: "network_exposure", match: "eq:remote"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "network_exposure", match: "eq:local_only"}
  prerequisites:
    - "网络入口、认证、请求粒度和进程模型已知"
    - "至少存在一个可由网络输入触发的读、写、泄露、崩溃或副作用原语"
    - "堆、地址、对象或函数目标已有专家产物或明确缺口"
  stop_conditions:
    - "服务模型或入口不明 -> blocked"
    - "无基线或无对照 -> open"
    - "无恢复策略或预算 -> blocked"
    - "跨请求状态继承不能证明 -> partial 交 dynamic_prober"
  neighbor_boundary: "arch_analyst=服务与进程模型 | surface_mapper/api_extractor=网络入口 | heap_layout_planner=堆状态 | binary_symbol_resolver=地址目标 | runtime_object_forger=对象触发 | remote_oracle_planner=请求观测序列 | dynamic_prober=执行观测 | review_attack_validator=复验"
  evidence_required:
    - "entry_and_binding"
    - "oracle_classifier"
    - "baseline_and_controls"
    - "process_lifecycle"
    - "bounded_scan_and_budget"
    - "recovery_and_next_observation"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "授权远程入口的观测计划"}
---

## 正文

### 1. 服务边界

先登记服务模型，再设计请求：

- 入口属于主进程、worker、线程还是一次性子进程；
- worker 由 fork、池化、容器或独立进程派生，失败后如何替换；
- 内存地址和运行时表在替换 worker、重启容器和重新登录后是否继承；
- 每个请求是否共享会话、租户、连接和堆状态；
- 后续请求是否能使指定 worker、线程或会话必然执行；
- 响应大小、编码、截断、日志、异常输出和带外通道能否承担观测。

无法确定请求归属时，停止规划并交 `arch_analyst`，不得把不同 worker 的数据合并。

### 2. 观测分类

1. **响应差分**：有效和无效输入在内容、长度、状态或结构上不同；
2. **崩溃差分**：连接中断、等待、进程替换或日志差异形成可判读信号；
3. **副作用差分**：文件、数据库、队列、审计、会话或出网连接可回读；
4. **读原语差分**：请求能读取指定地址、窗口或对象字段，并经某一通道返回；
5. **写原语差分**：写入后由读点、状态变化、控制流或后续消费证明；
6. **重复观测**：两次以上按同一模型重新获取并比较结果，验证继承和稳定性。

每种观测都要写阳性对照、阴性对照、判定阈值和排除的错误模式。崩溃本身不是结论，必须先排除负载和其他模块的随机失败。

### 3. 阶段顺序

1. 先采集不触发原语的基线和认证基线；
2. 获取一个地址锚点、对象地址或稳定状态；
3. 有界收敛模块、表、对象或函数范围；
4. 每个请求只推进一个原子状态，不混合无依赖操作；
5. 将读结果转换为写入位置、字段值或对象调度前置；
6. 执行自然触发并read回响应、副作用或状态差异；
7. 清点会话、对象、文件、worker 和地址状态的后续影响。

必须跨阶段融合多个状态时，只能融合同类来源、同一 worker 或已被证明继承的状态。否则拆分为新阶段。

### 4. 预算与恢复

每个阶段写请求预算、失败预算、超时和最大负载。修复动作包括重新登录、重新认证、重建状态、等待 worker 替换、重新生成对象或停止计划。修改对象或内存的行为，必须记录是否可回滚、是否引起服务不可用、以及是否必须终止。

### 5. 输出

`oracle_plan.md` 固定七节：目标与入口、服务模型、观测类型、阶段序列、预算与恢复、失败模式和缺口。`request_sequence.json` 写 `plan_id`、`entry_ref`、`stages[]`、`oracle_type`、`scan_bound`、`budget`、`recovery`、`observation_contract`。`observation_contract.json` 写差分、对照、日志字段和复验要求，不写成功结论。
