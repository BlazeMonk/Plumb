---
title: "控制重定向与对象附带链收束"
doc_class: "methodology"
owner: "vuln_rop_chain"
must_read: true
source: {kind: "external", ref: "public control-flow exploitation analyses reviewed 2026-10-29; generalized redirection and argument-flow rules only", at: "2026-10-29"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S15"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "expert_class", match: "eq:A"}
  prerequisites:
    - "已有受控写、对象字段覆盖、函数表写、返回地址写或等价控制原语"
    - "当前 build 的目标函数、对象布局、调用约定、启用的缓解和 later caller 可回溯"
  stop_conditions:
    - "无 later caller、无参数来源或后续语义无法兼容 -> partial，退回 runtime_object_forger"
    - "地址随运行变化且无动态补锚 -> partial 交 binary_symbol_resolver/dynamic_prober"
    - "仅能造成崩溃，无控制流证据 -> 不进入本档"
    - "目标 handler 必须在验证前不可绕过，无法构成安全前缀 -> partial/open"
  neighbor_boundary: "vuln_mem_primitive=原语 | runtime_object_forger=对象字段与自然 consumer | heap_layout_planner=安置 | binary_symbol_resolver=地址 | remote_oracle_planner=观测 | 本档=控制字段到可执行前置、pivot 与调度链"
evidence_required:
  - "control_site_ref"
  - "write_primitive_limit_ref"
  - "later_caller_and_argument_ref"
  - "current_build_address_chain_ref"
  - "pivot_or_dispatch_model_ref"
  - "register_and_frame_constraint_ref"
  - "verification_spec"
validity: {as_of: "2026-10-29", review_by: "2027-04-29", target_range: "当前 target 内的函数指针、对象字段、可写函数表、GOT/PLT 等间接调用位点"}
---

## 正文

### 1. 先分支再选路

控制重定向有两条常见路径，不能混写：

```text
A. 对象/上下文字段 -> 自然方法调用 -> 控制点 -> 参数与寄存器 -> 执行语义
B. 可写间接调用入口 -> later caller -> 兼容函数 -> 控制参数或执行语义
```

两者都必须证明**写入目标不止是可写，更是会被当前 process 在受控输入之后自然调用**。只有 crash 或一次跳转候选，不算一条。

### 2. 对象附带链

由 `runtime_object_forger` 交入候选时，先登记：

- 真实对象、目标字段与所属 dispatcher；
- 安全前缀字段（哪些早期字段必须先通过语义）；
- 后期 control field；
- caller 是否以对象指针作为第一参数；
- 对象内可附带的数据区、函数表、参数表或 pivot 区域；
- 调用前后的 refcount/lock/buffer 生命周期。

收束顺序：

1. 确定 caller，不直接搜 gadget；
2. 确定可间接调用 control site 及 ABI；
3. 证明 earlier fields 可通过，不会在 target branch 前失败；
4. 若需要 stack pivot，写 pivot 组织说明：输出 buffer 位置与 size、对齐、栈帧保存、shadow stack/PAC 影响；
5. 登记寄存器衔接、从对象参数到最终动作的传递链，以及后续调用 caller-callee保存约束；
6. 给出存储劫持后的必需语义，避免后续程序状态立即 crash。

控制对象本身不能当作最终执行成功；必须获得后续目标动作与退出策略。

### 3. 间接调用表重定向

对 vtable / handler table / GOT-like indirect entry 做写入前，先闭合：

- switch target 的可写性、更新粒度与可得字段位宽；
- 目标 entry 有无 partial/full RELRO、copy relocation、hook guard或 duplicates；
- later caller 的调用时间、调用语义、参数个数；
- 之后哪个产品请求会自然触发该 entry；
- 目标函数位于同一 build 文件、加载库或 PLT 附近等真实地址来源；
- 写入原语能否覆盖 NUL bytes、多次写、short write 或检测。
- 替换函数与 caller 语义是否兼容：参数一致、返回值可用、后续代码不会立刻崩溃。

若找不到 later caller，或写入会破坏必然 initial 调用的其它 entry，则不能包装成可重定向链，退回一个部分写候选。

### 4. 不可外推

- 不把旧版本 target/gadget/offset 迁移到新 build；
- 不把某一次 writable entry 当成全局可写；
- PIE / ASLR 下没有模块基址或相对寻址方案不得交付；
- 让目标函数的语义改变时，后续调用必须使用当前 target 的真实语义、参数来源和 API 层；
- shadow stack、CET、CFI、PAC/BTI、栈保护、object sealing 或运行时校验必须单独登记为前置或阻断，不得假设已禁用。

### 5. 交付

按链路类型拆点：control-site × target module × later caller × write primitive × address strategy × 防护状态。`verification_spec` 必须写证明地址、验证顺序、预期响应/副作用、未触发时的差异说明、崩溃恢复方式和最大重试，禁止直接公布 gadget 或 payload 字节。
