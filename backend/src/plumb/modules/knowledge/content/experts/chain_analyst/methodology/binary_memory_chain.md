---
title: "内存破坏族的原生利用链构造"
doc_class: "methodology"
owner: "chain_analyst"
must_read: true
source: {kind: "manual", ref: "2026-10-28 native exploit construction gap review; generalized method only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:chain_analyst"}
    - {kind: "stage", match: "eq:S15"}
    - {kind: "family_id", match: "eq:memory_chain"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
  prerequisites:
    - "`vuln_mem_primitive` 提供已验原语或明确原语缺口"
    - "`binary_exploit_architect` 已输出蓝图；堆、地址、对象、远程四类子方案或缺失项均已引用"
  stop_conditions:
    - "`vuln_mem_primitive` 未验证 -> 由 chain_analyst 在授权 lab 内直接验证或记 gap（不回调 dynamic_prober）"
    - "`binary_exploit_architect` 缺蓝图 -> 停在原语层"
    - "目标进程、堆态或地址稳定缺失 -> 回 arch_analyst / heap_layout_planner"
    - "运行对象与地址无法绑定 -> 回 runtime_object_forger / binary_symbol_resolver"
  neighbor_boundary: "vuln_mem_primitive=原语 | heap_layout_planner=堆回收 | binary_symbol_resolver=地址与符号 | runtime_object_forger=对象调度 | remote_oracle_planner=远程观测 | binary_exploit_architect=阶段蓝图 | chain_analyst=链路族归并 | review_attack_validator=复验"
  evidence_required:
    - "primitive_ref"
    - "blueprint_ref"
    - "heap_ref"
    - "symbol_ref"
    - "dispatch_ref"
    - "remote_ref"
    - "validation_contract"
    - "gap_owner"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "当前 target 的 memory_chain"}
---

## 正文

### 1. 阶段归属

| 阶段 | 归属 | 必答 |
|---|---|---|
| 原语 | `vuln_mem_primitive` | 是读、写、释放、类型混淆还是崩溃？边界、长度、重复能力和运行身份是什么？ |
| 堆锚点 | `heap_layout_planner` | 何时释放？谁回收？可控对象放在哪里？旧引用是否继续消费？ |
| 地址解析 | `binary_symbol_resolver` | 锚点属于哪个模块？表链如何推导目标函数？地址在哪些进程内稳定？ |
| 控制面 | `runtime_object_forger` / `vuln_rop_chain` | 使用伪对象、handler、函数指针还是 ROP？字段、参数、gadget 约束如何满足？ |
| 远程观测 | `remote_oracle_planner` | 一个请求推进哪一步？预算、差分、恢复和 worker 继承如何定义？ |
| 复验 | `review_attack_validator` | 每一步消耗什么输入？在真实目标机器上如何重复观测？ |

### 2. 原语提升路径

1. **只有崩溃**：由 `chain_analyst` 在授权 lab 内直接稳定复现并记录触发前后状态（不再回调 `dynamic_prober`）；无法稳定复现时不能把随机崩溃当原语。
2. **只有泄露**：把泄露值归为堆地址、对象指针、返回地址或结构字段，交 `binary_symbol_resolver` 做模块与表链推导。
3. **只有写**：写目标必须被识别为地址、长度、类型、状态、handler 或控制流字段；无法消费的写入只能作为候选状态。
4. **类型混淆或旧引用**：交 `heap_layout_planner` 生成同空间替换或字段重合计划，再由 `runtime_object_forger` 重建可消费字段表。
5. **获得有界读写**：先推导布局和地址关系，再进入模块符号、对象构造或控制流设计。
6. **只有数据层收益**：可先形成秘密读取、会话改写或内部接口访问链，再寻找后续控制面。

### 3. 地址与符号规则

- 锚点先绑定模块、build 和进程，再解析关键表；不得把两个 worker 的数据混在一个阶段。
- 目标函数必须经当前符号表、导入表、重定位表、GOT/IAT、类表或运行时调度表推导。
- 任何 ASLR 继承、JIT base、loader 布局或备援依赖都必须由重复观测证明。
- 公开 exploit 和历史 offset 只能提示候选表、字段或目标，不能作为当前事实进入链路。

### 4. 控制面选择

- **对象调度**：真实对象有自然消费点、可控缓冲区、可信 class entry 或 handler 表时优先；必须证明调用前会读取哪些字段，参数如何生成。
- **ROP**：控制流已可控且栈空间、寄存器、gadget 来源、调用语义和地址推导齐时优先；每一跳地址都必须来自当前目标或运行观测。
- **数据层**：没有执行调度时，先利用配置、会话、秘钥或内部接口形成材料收益，并把后续缺口交相关专家。
- **组合路径**：可先通过数据层获得地址或凭据，再构造伪对象或 ROP；每个中间增益都要有用途。

### 5. 远程边界

远程链必须引用 `remote_oracle_planner` 的 stage。每个请求只推进一个原语，地址解析、写入、字段校验、对象安置和自然触发的顺序必须显式分开。worker、会话、认证、响应编码和崩溃恢复不能复用本地假设。若某阶段没有差分和恢复判据，只能登记观测缺口。

### 6. complete 判定

`memory_chain` 标为 `complete` 前必须同时满足：

1. 每个阶段有 `input_ref`、`action`、`expected_gain` 和 observable marker；
2. 堆、地址、对象、远程、复验五个子方案无未指派缺口；
3. 最终收敛为目标专属的控制流、对象调度或数据层结果；
4. 同一目标、同一 build、同一进程模型可重复执行；
5. `review_attack_validator` 在真实目标机器上复验通过。

只有静态蓝图、公开案例总结或一次未排除偶然性的运行记录，不得标为 `complete`。

### 7. 输出字段

`memory_chain` 同样采用统一的轻量分目录结构（`chains/<chain_id>/{exploit.py,chain_summary.md}` + `chain_index.csv`），在 `chain_summary.md` 中简明附注 `primitive_ref`、`heap_ref`、`symbol_ref`、`dispatch_ref`、`remote_ref`、`blueprint_ref`；若有缺口，写明 `gap_owner` 与下一步。
