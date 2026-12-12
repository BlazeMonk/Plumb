---
title: "栈路径与控制流收束"
doc_class: "methodology"
owner: "vuln_rop_chain"
must_read: true
source: {kind: "manual", ref: "2026-10-28 stack-path methodology review; generalized constraints only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S15"}
    - {kind: "artifact_signal", match: "eq:stack_write_or_control_flow"}
  not_applies:
    - {kind: "artifact_signal", match: "eq:heap_only_without_control_flow"}
    - {kind: "expert_class", match: "eq:B"}
  prerequisites:
    - "已有栈写、返回地址覆盖、寄存器控制或栈迁移原语"
    - "当前 build 的 ABI、栈帧布局、映射和可用模块可静态或动态回溯"
    - "至少一个地址锚点或可推导的地址类别"
  stop_conditions:
    - "只存在堆分配或对象错位，无栈控制流 -> 移交 heap_layout_planner / runtime_object_forger"
    - "只存在读回显或数据层原语 -> 不收束成控制流"
    - "缺 gadget 与寄存器衔接 -> open 交 binary_symbol_resolver / dynamic_prober"
  neighbor_boundary: "vuln_mem_primitive=原语 | heap_layout_planner=堆布局 | binary_symbol_resolver=地址稳定 | runtime_object_forger=对象调度 | vuln_rop_chain=栈控制流与 ROP | binary_exploit_architect=蓝图收束"
  evidence_required:
    - "primitive_form_ref"
    - "frame_layout_ref"
    - "register_or_sp_ref"
    - "gadget_source_ref"
    - "address_stability_ref"
    - "control_flow_contract"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "当前目标内由栈或控制流原语可选的实际执行路径"}
---

## 正文

栈路径和堆路径不能合并成同一个“内存利用”问题。

### 1. 栈路径成立条件

只有当以下条件同时成立时，本档才进入栈路径：

1. 内存原语能影响返回地址、栈指针、寄存器或控制迁移点；
2. 栈帧当前 build 的布局可回溯；
3. 目标控制迁移点、寄存器内容和目标函数可由当前 build 推导；
4. 地址稳定或可由读原语补齐；
5. 有可自然触发的调用点。

仅能改变堆、对象或内存数据但不能直接或间接影响控制流时，不属于本档。

### 2. 栈与堆的方法差异

栈路径以 **控制迁移点** 为主：返回地址、栈帧恢复、寄存器状态、调用目标、栈迁移、影子栈或 PAC 状态。
堆路径以 **对象生命周期** 为主：释放、回收、相邻对象、类型错位、对象归属和调度消费。

因此本档禁止把堆的 contiguous grooming 逻辑直接套给栈：栈路径需要 `调用帧→返回点→寄存器→触发点` 的完整顺序，而不是“找一个可预测分配”的顺序。

### 3. 栈帧与寄存器规划

栈原语必须先收敛出这些字段：

- 目标函数所在的调用层；
- 栈帧或寄存器的可观测偏移；
- 返回地址被覆盖前的入口条件；
- SP / BP / LR 等关键寄存器的实际形态；
- 需要保持的参数寄存器和 caller-saved/callee-saved 状态；
- 页权限和 fallback 边界。

这些字段完成后，才进入 ROP 或间接分支设计。若没有，禁止先挑 gadget。

### 4. 控制流收束

每个栈控制点按这一步顺序收束：

1. 找到可自然触发的函数调用；
2. 确定被覆盖的返回地址或寄存器；
3. 确定目标地址的稳定范围；
4. 确定首个 gadget 或目标函数；
5. 确定后续跳转与寄存器衔接；
6. 形成一致的执行结果。

若第 3 步只能获得模块相对地址，必须先由 `binary_symbol_resolver` 补齐绝对地址或使用相对地址方案。若只能从堆中获得对象，则先回到 `heap_layout_planner`。

### 5. 与地址层的边界

栈链允许使用模块内偏移，但每个跳转仍需回指当前 build 的地址链。禁止把公开 gadget、旧 offset 或其他 worker 的观测结果直接写入本档交付。若目标在当前 build 中不可静态识别，记录为 `partial` 或 gap，不得猜测。
