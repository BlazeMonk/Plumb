---
title: "脚本引擎运行时身份与指针表解析"
doc_class: "methodology"
owner: "binary_symbol_resolver"
must_read: true
source: {kind: "external", ref: "public V8/JSC sandbox, trusted-table, external-pointer-table, JIT, and Wasm exploitation analyses reviewed 2026-10-28; generalized chains only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S15"}
    - {kind: "artifact_signal", match: "eq:script_engine_or_native_runtime"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
  prerequisites:
    - "当前 build 的运行时对象结构或至少一个稳定堆指针锚点可还原"
    - "指针压缩、tag、sandbox cage、外部表或运行时表的存在已按 build 证实"
  stop_conditions:
    - "历史版本存在但当前 build 已删字段 -> 排除该链"
    - "缺少当前表入口或运行观测 -> partial 交 dynamic_prober"
  neighbor_boundary: "runtime_object_forger=对象和调度 | binary_symbol_resolver=对象身份、表链与目标函数 | heap_layout_planner=锚点来源 | dynamic_prober=重复观测"
evidence_required:
  - "value_representation_ref"
  - "object_table_ref"
  - "table_chain_steps"
  - "trusted_or_native_pointer_target"
  - "runtime_stability"
  - "reuse_limit"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "当前目标的脚本引擎、Wasm、JIT 和 native runtime 地址解析"}
---

## 正文
### 1. 身份层

先固定当前 build 的值表示：pointer tag、NaN-boxing、小整数、压缩指针 sandbox cage、Map、Structure ID 或等效 hidden-class 表。不能把历史表偏移、字段名或对象布局写入当前目标；每个字段要写结构证据、当前哈希、进程和触发身份。

### 2. 表链

解析顺序固定为：稳定 heap or object anchor -> 当前 representation -> hidden-class/Map/class table -> object owner -> backing store or Wasm/JIT target。若内部指针不在 inline，必须确认它指向 External Pointer Table、Trusted Pointer Table、Code Pointer Table、Wasm 函数表或延迟绑定表；写清 table entry tag、权限、懒解析限制、对象生命周期与跨请求继承。

### 3. 目标类型

每个目标地址只允许一种用途：对象身份、backing store、code entry、trusted object entry、raw native pointer、wasm jump table、engine builtin、module symbol。目标必须区分 cage-relative address、sandbox-relative address、native address、table index 和 tagged value。不能说明这五类值间换算方法时登记为缺口。

### 4. 合约

地址方案必须给出重复观测次数、崩溃或读差分、当前 worker 归属和切换后必须重取的字段。历史 exploit 只能提示候选路径；若当前 build 已把 raw pointer 移入 table 并带 tag 校验，必须输出旧链路的失效理由和当前事件的补证需求。
