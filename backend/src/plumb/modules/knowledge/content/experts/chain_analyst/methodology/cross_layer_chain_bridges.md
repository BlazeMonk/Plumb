---
title: "跨层漏洞链桥接原子"
doc_class: "methodology"
owner: "chain_analyst"
must_read: true
source: {kind: "external", ref: "public chain construction reports reviewed 2026-10-28; generalized bridge patterns only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S15"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
  prerequisites:
    - "上游事实已由对应专家验证为存在、绕过或真实材料"
    - "每个桥有目标内写侧、读侧、消费者和触发条件"
  stop_conditions:
    - "上游结论仍为 candidate/refuted/unknown -> 禁止进入 complete 链"
    - "缺运行态绑定、材料消费点或真实触发器 -> gap"
  neighbor_boundary: "vuln 族=单点原语 | bypass_tester=控制绕过 | cred_config_hunter=材料 | 本档=跨层组合与授权 lab 复现"
evidence_required:
  - "verified_input_refs"
  - "bridge_write_and_read_refs"
  - "material_or_object_travel_evidence"
  - "consumer_and_runtime_binding_refs"
  - "trigger_condition_and_delay_evidence"
  - "final_effect_evidence"
validity: {as_of: "2026-10-28", review_by: "2027-01-28", target_range: "授权 lab 中已验多原语、材料或控制绕过的组合场景"}
---

## 正文

### 1. 使用规则

本档只提供跨层“桥”，不是固定攻击链。脆弱之处通常是两层之间的时间差、状态迁移和消费者语义。所列桥可拆开、反向、并发、多轮复用，也可以与既有原子任意组合；未列桥不代表不可行。每跳必须绑定本目标的代码、材料、运行态与机器证据，不能凭公开描述推 `complete`。

### 2. 核心桥

| 桥 | 闭合问题 |
|---|---|
| 根可控 -> 归档/上传 -> 可加载文件 | 存储根如何改；条目名是否保留；哪个运行时加载 |
| 日志/审计写 -> 后台解析 -> shell | 字段如何落盘；解析器如何切片；谁在何时执行 |
| 失败动作与生命周期错位 -> 未授权分支 | 哪个保护只写响应不终止执行；受保护功能是否仍消费请求 |
| 反序列化 -> 响应 getter -> 数据源/资源 | 编组器读哪个 getter；连接或文件由哪个身份触发 |
| 命令缓冲寿命差 -> 相邻堆内容 -> 字符串/命令 | 缺失终止符或初始化后，哪个消费者重解析物理长度 |
| 重启/服务完成/崩溃钩子 -> 文件或配置消费者 | 触发器谁读；能否自动把已写状态变成执行或挂载 |
| 本地信任服务 -> 二级对象/文件副作用 | 本地凭据、服务身份或来源 allowlist 如何降低前置；哪个网络暴露组件能代发请求；后续身份继承到何处 |
| map/helper 外部程序 -> 递归 shell | 捕获值如何进入 argv、脚本或二次求值 |
| 配置或管理字 -> 根、路径、开关或调度 | 改动是否被高风险消费者直接加载 |

### 3. 每跳核验

对每座桥回答：

1. 输入来自哪个上游结论和证据；
2. 写侧产物、读侧解析器或克隆路径是谁；
3. 材料/对象在哪一层转换，是否丢失控制；
4. 消费者要求什么权限、状态或时序；
5. 需要延迟、重启、重载、服务完成还是人工触发；
6. 失败后是否有替代 bridge、同类入口或残余材料；
7. 把最终效果写成服务端可观测事实，不写状态码推断。

公开技术描述本身不能替代目标内 dispatcher、allocator、归档器或序列化器的源码证据。若某个桥只差一层能力，登记 `gap` 并写具体 owner。

### 4. 与自由条件求解结合

每获得新文件、新身份、新配置、密钥或日志，立即按需回投这些跨层桥接灵感检查能否消解目标前提。任何桥接路径只有在授权 lab 实跑通过后才能归入 `complete`，并统一交付为 `out-{session_id}/chains/<chain_id>/{exploit.py,chain_summary.md}`。
