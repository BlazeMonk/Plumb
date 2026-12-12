---
title: "模块锚点与符号解析规程"
doc_class: "methodology"
owner: "binary_symbol_resolver"
must_read: true
source: {kind: "manual", ref: "2026-10-28 target-specific native address resolution review", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S15"}
    - {kind: "target_ref", match: "prefix:native"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
  prerequisites:
    - "目标模块可由制品 hash、build 指纹和装载路径唯一识别"
    - "至少有一个指针锚点、结构锚点、映射锚点或可观测锚点"
    - "符号表、导入导出表、重定位表或运行时表至少一种可读"
  stop_conditions:
    - "制品完全不可读 -> blocked"
    - "无原生模块、运行锚点缺失或表结构不可用 -> 交付 analysis_report.md 与 14 列 module_resolution_index.csv 登记具体观测需求与责任专家，顶层 Delivery.status=complete"
  neighbor_boundary: "code_restorer=还原结构与元数据 | arch_analyst=装载与进程映射 | heap_layout_planner=对象锚点 | binary_symbol_resolver=地址到表与目标 | dynamic_prober=运行观测 | binary_exploit_architect=蓝图整合"
  evidence_required:
    - "module_identity"
    - "anchor_provenance"
    - "table_chain"
    - "resolution_steps"
    - "runtime_stability"
    - "failure_branches"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "当前目标二进制的授权静态与运行期解析"}
---

## 正文

### 1. 模块分母

只登记当前 `target_ref` 的四类对象：主程序和插件，脚本引擎或虚拟机运行时，实际装载的依赖库，以及运行期产生的关键表。每类模块绑定文件哈希、build 指纹、平台位数、装载路径、进程实例、映射范围和证据引用。

### 2. 锚点分型

| 锚点 | 来源 | 稳定性要求 |
|---|---|---|
| 指针锚 | 对象指针、返回地址、回调表项、全局引用 | 绑定触发请求和进程 |
| 结构锚 | vtable、类表、调度表、全局对象 | 结构属于当前 build |
| 映射锚 | 模块映射、映像首页、动态装载信息 | 指向可读页面或可观测状态 |
| 间接锚 | 输出差异、崩溃窗口、运行时表读取 | 差分能区分有效页和无效页 |

ASLR 不是常量。只有同一 build、同一服务模型和可重复观测确认，才可说明某 cohort 中地址稳定。

### 3. 地址推导链

每个目标按固定链条推导：

1. 确认锚点的来源、触发身份和生命窗口；
2. 通过结构布局、映射范围或模块表推回所属模块；
3. 校验二进制 hash、格式头、架构和 build 指纹；
4. 定位本模块的符号表、导入表、导出表、重定位表、GOT/IAT、类表或调度表；
5. 解析目标地址、目标函数或目标表项，并记录其在功能中的用途。

每一步写失败分支：锚点失效、模块归属错误、表不可读、位数不符、延迟绑定未发生、目标在运行期不存在或缺权限。失败分支是下一步观测请求，不写成绝对不可能。

### 4. 格式规则

- ELF：先从程序头和动态段定位装载结构，再解析动态符号、hash 表、重定位表和 GOT/PLT；读取值需与运行映射交叉。
- PE：以 import/export directory、delay import、重定位表和 IAT为主；不得把节名当成地址语义。
- 打包或运行时生成模块：先确认真实入口、承载页面和表来源，再识别模块身份；临时数据不得当作函数表。
- 剥离符号的模块：用运行时函数表、全局表、对象引用、跨模块指针或内存 dump 交叉；输出必须标记 `symbol_source='runtime_table'`，并给出唯一性证据。

### 5. 输出

`metadata_map.md` 固定七节：模块身份、锚点表、地址推导链、关键表、目标用途、失败分支和缺口。`resolution_plan.json` 写清锚点、步骤、表链、目标、失败分支和运行观测需求。CSV 不得把不同 build 或同名模块合并在一行。
