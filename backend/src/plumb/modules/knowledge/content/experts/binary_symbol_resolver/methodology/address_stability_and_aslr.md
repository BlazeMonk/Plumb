---
title: "地址稳定性与 ASLR"
doc_class: "methodology"
owner: "binary_symbol_resolver"
must_read: true
source: {kind: "manual", ref: "2026-10-28 address stability review; generalized target-specific rules only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S15"}
    - {kind: "target_ref", match: "prefix:native"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "product_family", match: "eq:pure_managed_runtime"}
  prerequisites:
    - "至少一个当前实例指针锚点、结构锚点、映射锚点或间接锚点"
    - "目标模块 hash、build 指纹、装载路径和进程归属可绑定"
    - "同一服务模型下可重复观测"
  stop_conditions:
    - "锚点为空 -> partial 交 dynamic_prober / heap_layout_planner"
    - "锚点不属于当前 worker -> blocked"
    - "地址只能在历史 build 中推回 -> open 交 code_restorer"
  neighbor_boundary: "binary_symbol_resolver=地址起源与稳定性 | heap_layout_planner=锚点来源 | dynamic_prober=重复观测 | binary_exploit_architect=蓝图书写 | chain_analyst=链路合并"
  evidence_required:
    - "address_class_ref"
    - "address_provenance_ref"
    - "address stability_range"
    - "same_worker_or_process_ref"
    - "repeat_observation"
    - "aslr_effect_or_gap"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "当前目标的无固定地址场景"}
---

## 正文

ASLR 不是“开关项”，而是一种地址状态。本篇只回答三件事：地址从哪来、是否可重复、在哪个边界里可用。

### 1. 地址类型

先固定地址类别，禁止互相换算：

1. **absolute address**：指向本进程空间内页或对象；
2. **module-relative**：目标仍在当前映像内，仅基址随机；
3. **heap-relative**：目标只在某个 allocator 或对象簇内固定；
4. **stack-relative**：只在同一个栈帧或调用窗口内可用；
5. **table index / object identity**：表项、隐藏类、类表或 ID，不代表绝对地址；
6. **sandbox-relative**：只在某个隔离边界内可解释。

多类别同时存在时，逐项分别记录。不能将“在模块内看到稳定偏移”直接推为“堆地址稳定”。

### 2. 稳定性判定

一个地址只能通过四种状态描述：

- **stable**：同一 worker、同一 build、同一运行窗口内至少两次重复命中；
- **stable within scope**：只在当前请求、当前栈帧或当前 isolate 内稳定；
- **unstable**：同一触发内漂移；
- **unknown**：尚无重复观测。

评估只看当前 build 的观测，**不看历史案例或 `checksec` 汇总**。如果地址只在某次手工复现时出现，只能登记为 `sample`，不能转化为 `stable`。

### 3. ASLR 影响链

按下面顺序重建：

1. 找出地址锚点；
2. 判断它属于哪个模块、对象或表；
3. 判断能否从锚点推到目标地址；
4. 判断基址、对象或页是否随机；
5. 判断是否需要额外读原语或换 worker；
6. 判断二次触发时是否仍然成立。

如果第 2 步失败，不得跳到第 5 步继续套用固定偏移。若只有模块内相对地址，不能直接得到绝对页；若只有堆/栈内的地址，也不能直接推到全局函数。

### 4. 交付约束

每个地址必须保留 `address_class`、 provenance、稳定范围和所属 worker。ASLR 开启只说明“不会拿到固定全局地址”，它不是关闭链路的理由；若地址不稳定，输出 `partial`，并把补证需求交给 `dynamic_prober`。禁止为了简化蓝图把 `unknown` 写成 `stable`。
