---
title: "垂直越权 sink→source 反向追溯与非接口覆盖"
doc_class: "methodology"
owner: "vuln_authz_vertical"
must_read: true
source: {kind: "manual", ref: "2026-11-10 operator ruling: deeper static audit without fixed call depth", at: "2026-11-10"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  prerequisites:
    - "accepted interface_inventory is readable; attack_surface, if present, is optional semantic context"
    - "restored source is readable through the authorized lab/read tool"
evidence_required:
  - "reverse_trace with file:line per hop"
  - "entry_coverage_ledger for every interface and non-interface surface"
  - "top level audit verdict block"
---

## 正文

### 1. Reverse trace

先固定**特权效果 sink**:管理动作、权限/策略写入、角色迁移、管理器调用、脚本/部署/诊断动作等。禁止把“缺失的检查”当作 sink。从 sink 向前回溯:

`privilege_effect -> authorization decision/control -> calling service -> component boundary -> real entry`

真实入口包括 JAX-RS 路由、custom-port/protocol parser、协议状态机、scheduler/job、queue consumer、本地 IPC/Unix socket、agent callback、容器/bridge 内部链路。每一跳写 `file:line`;框架边界只登记证据,不是 source。

回溯必须终止于:① `entry`(入口与触发形式);② `unreachable`(调用图/常量/配置证据);③ `blocked`(覆盖该入口的断言表达式、scope 与注册顺序证据);④ `static_unknown`(可补证据与移交档)。禁止停在 handler、facade、注解或 DAO 调用层。

为兼顾深度与速度,可以先按 sink、角色来源、断言位、scope 聚类;只有四者均等价才共享代表性链。每个接口/入口仍在 ledger 单列终态。高危候选优先深挖;非靶或排除项写 `excluded + reason + evidence`,禁止只写“看过”。

### 2. Coverage ledger

接口分母 = accepted `interface_inventory` 全量行。`interface_analysis_status=complete` 要求每行均有 `candidate|refuted|excluded` 或等价聚类终态;类级扫描、handler 计数、路径清单、未追接口 open items 都只能得到 `partial`。候选或排除都必须绑定 `interface_inventory_ref`;无法映射时写 `unmapped_baseline_gap`。

非接口面不并入 20 格新轴,单独建 surface ledger: admin TCP(例如 Akana 8900)、custom TCP/UDP frame parser、反序列化/协议状态机、scheduler/job、queue consumer、本地 IPC/Unix socket、agent callback、容器/bridge 内部服务、配置驱动入口。每项写 `covered|excluded|gap`、`interface_inventory_ref` 与可选 `attack_surface_ref`、证据与效果;loopback/未发布端口只影响前置与移交,不得从静态分母删除。基线缺项写 `baseline_gap` 并指定补证专家,不得凭关键词发明入口。

### 3. Audit verdict block

`analysis_report.md` 顶部必须输出:

```text
vulnerability_found: yes|no|partial
vulnerability_count: <promoted static candidate count>
confirmed_vulnerability_count: 0
full_analysis_status: complete|partial|blocked
interface_analysis_status: complete|partial|blocked
interface_denominator: <accepted row count>
interface_closed_count: <candidate|refuted|excluded count>
non_interface_surface_analysis_status: complete|partial|blocked
top_gaps: <semicolon-separated gap IDs>
```

`yes` 表示存在静态升格候选,不是 dynamic confirmed;`no` 仅在接口与非接口分母全闭合且无候选时使用;存在待定面用 `partial`。`confirmed_vulnerability_count` 静态恒为 0。`full_analysis_status=complete` 只有在接口 ledger、非接口 surface ledger、20 格矩阵全部闭合且无 `baseline_gap` 时允许;任一缺口即为 `partial`,并列出 `top_gaps`。


### 4. Reverse trace artifact

正向 taint 链只是证据摘要,不能证明本方法已执行。每个候选和每个代表性负例/聚类都必须显式交付反向链:

1. `analysis_report.md` 增设固定章节 `## Sink→source reverse trace`,按 sink 到 entry 逐跳排列,每跳带 `file:line` 和动作语义,末尾写 `stop_state: entry|unreachable|blocked|static_unknown`。
2. `chain.md` 在正向链之后追加 `reverse_trace:` 对象;`file:line` 与报告一致,禁止把注解、facade 或 DAO 调用层伪装成 entry。
3. `point.json` 增加 `reverse_trace` 字段:`{"stop_state":"...","hops":[{"location":"<file:line>","action":"..."}]}`。
4. 零候选报告必须为每个类族/入口聚类给出代表性反向链或 `unreachable|blocked|static_unknown` 证据;只有 policy 标签、类名或接口计数不能算 closure。
