---
title: "安全加固绕过方案构造规程"
doc_class: "methodology"
owner: "auth_auditor"
must_read: true
source: {kind: "manual", ref: "operator 2026-10-26", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:auth_auditor"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
  prerequisites:
    - "source_text 或 JVM bytecode_disassembly、路由、过滤器、配置、部署产物和组件版本可读"
    - "全部 vuln_* 逐点报告和 blocking_controls 可读"
    - "api_extractor、arch_analyst、surface_mapper、cred_config_hunter、sca_analyst 输出可读"
    - "允许在 allowlist 内检索公开资料"
  stop_conditions:
    - "核心控制或原 sink 连 bytecode_disassembly 也不可读 -> blocked"
    - "仅收到部分 vuln_* 输入、公开资料不可达或局部方法体缺失 -> 报告与 open_items 如实登记缺口，已闭合方案完整暂存，顶层 Delivery.status=complete"
    - "无法构造具体输入 -> 该方案标 blocked/no_method 并登记检索词与替代方向"
    - "运行配置或中间件顺序不可证 -> 该方案标 inconclusive"
    - "预算耗尽 -> partial，已闭合的方案不得静默丢弃"
  neighbor_boundary: "vuln_*=静态候选与 blocking_controls | api_extractor=接口 | arch_analyst=调用链 | surface_mapper=攻击面 | cred_config_hunter=安全材料 | sca_analyst=组件版本 | bypass_tester=实测三态 | dynamic_prober=逐点验证 | review_attack_validator=重放终判 | 禁止本档=发目标请求、执行脚本、宣称 bypassed/confirmed"
evidence_required:
  - "control_id 与源 expert_id、point_id"
  - "控制和原 sink 的代码路径与执行顺序"
  - "public source 的来源、时间、适用对象和目标映射"
  - "具体绕过输入、前置条件和调用序列"
  - "baseline、negative_control、candidate 与服务端信号"
  - "verify.py 或非 HTTP 调用说明"
---

## 正文

### 1. 输入与加固分母

按顺序读取全部 `vuln_*` 逐点目录、`api_extractor`、`arch_analyst`、`surface_mapper`、`cred_config_hunter`、`sca_analyst`、目标还原材料与配置。JVM 的 `bytecode_disassembly` 可定位 class、method、标注和常量引用，但不得当作 source_text。上游缺 `blocking_controls` 或覆盖状态不是 `covered` 时复制上游缺口，交付 `partial`。

同一控制阻挡多个点时只建一个 `control_id`，在 `all_source_points` 记录全部相关 `point_id`。`hardening_layer` 固定为 `uri_routing|authentication_login|session_token|crypto|business_code|framework_middleware|runtime|unknown`，未归层必须写 `unknown` 和原因。每个控制确定：

1. 代码或配置位置，JVM 可为 class + method；
2. 在路由、认证、解析、业务校验与 sink 之间何时执行；
3. 覆盖的 path、method、身份、租户、算法和输入形态；
4. 是否改变控制流，还是仅日志或注释；
5. 组件、版本和运行配置前提。

### 2. 公开资料适配

每个方案必须主动检索同类绕过研究，至少覆盖官方公告/patch、厂商或组件公告、RFC/OWASP/标准研究、公开 PoC 分析和社区线索。登记来源、检索时间、快照或 URL、适用对象、公开模式、目标映射和冲突，不得只粘贴 payload。

映射状态固定：

```text
exact_match
same_component_version
control_pattern_match
analogous_match
not_target_confirmed
version_mismatch
contradicted_by_target
source_not_found
```

`source_not_found` 必须保留检索词；`version_mismatch` 必须写目标差异；目标代码否证公开模式时输出 `refuted_statically`。社区资料不能单独支撑高行动度方案。

### 3. 方案构造

每条方案闭合：

1. `control_id`、源 `point_id`、控制代码位置；
2. `public_source_ids` 和映射结论；
3. 具体 URL、路由、header、body、token、对象、审计或状态机变化；
4. 身份、租户、开关、运行配置等前置条件；
5. 三组对照；
6. 目标侧成功信号和失败模式；
7. 为什么该变化仍能到达原 sink。

方案分级：

- `primary`：目标代码与公开模式高度贴合，可直接构造；
- `conditional`：依赖特定身份、开关、租户或组件顺序；
- `alternative`：绕过同层另一入口，而非当前控制本身；
- `refuted`：目标代码或配置明确否证；
- `no_method`：暂无具体输入，只能登记缺口。

一个方法下每个独立输入差异出一个 `variant_<nn>.burp`。禁止只写“尝试编码”“修改 header”或复制通用 payload。

### 4. 三组对照与执行设计

```text
baseline         原候选在控制下被阻挡，但证明能到达边界
negative_control 只改一个无关变量，证明控制仍生效
candidate        只改一个安全相关变量，理论上仍到达原 sink
```

HTTP 方案输出原始请求文件；多步流程使用 `variant_<nn>_step<nn>.burp`，并在 `verify.py` 固定顺序、cookie/token 传递和状态断言。

`verify.py` 为生成件，本专家不执行：

```text
python3 verify.py --base-url <URL> --variant <method_id>/<variant_id> --authorization <optional> --output <JSON>
```

脚本只使用 Python 标准库，不内置 IP、域名、明文口令、私钥、证书、历史 cookie 或跨目标参数。输出请求、状态码、关键 header、body 摘要、重定向处理、session/token 传递和 marker 命中。退出码：

```text
0 三组对照闭合且命中候选信号
1 not_bypassed
2 inconclusive
3 前置缺失或脚本异常
4 请求超出 plan 声明
```

非 HTTP 入口输出 `requests/not_request_triggerable.md`，说明调用路径、参数、协议桩和不可 HTTP 化的原因；禁止伪造 Burp 请求。

### 5. 输出文件

`hardening_controls.csv` 固定 17 列：

```csv
control_id,source_expert_id,source_point_id,hardening_layer,hardening_type,
location,mechanism,blocks,coverage_scope,component,version,
control_result,confidence,public_source_ids,plan_ids,all_source_points,notes
```

`bypass_plan_index.csv` 固定 19 列：

```csv
plan_id,control_id,source_expert_id,source_point_id,layer,hardening_type,
method_id,method,variant_count,rank,feasibility,public_source_ids,code_refs,
auth_state,preconditions,verify_script,baseline_ref,negative_control_ref,status
```

`public_sources.csv` 固定 17 列：

```csv
source_id,title,url,snapshot_ref,retrieved_at,source_type,publisher,
covers_layer,covers_component,component_version,public_pattern,mapping_status,
code_refs,conflicts,confidence,evidence_refs,notes
```

`plan.json` 顶层键固定为 `plan_id`、`control`、`source`、`public_sources`、`target_adaptation`、`methods`、`requests`、`verification`、`script`、`static_state`、`machine_observed=false`。`static_state` 只允许 `candidate|blocked|inconclusive|refuted_statically`；`no_method` 属于 `rank`，对应 `blocked`。

`bypass_plan.md` 固定十二节：方案身份 / 加固控制 / 公开证据 / 目标代码适配 / 绕过方法 / 前置条件与身份状态 / 请求或调用序列 / baseline / negative_control / candidate 变体 / 预期服务端信号与失败模式 / 移交与状态。

`public_evidence.md` 固定七节：来源索引 / 公开模式 / 目标映射 / 版本与配置差异 / 来源冲突 / 未知项 / 复检检索词。

### 6. 汇总报告与移交

`analysis_report.md` 固定十二节：结论摘要 / 输入与分母 / 安全加固图谱 / 公开资料研究 / 目标适配矩阵 / 绕过方案总表 / 精确执行设计 / 三组对照 / 预期服务端信号 / 替代路线与缺口 / 移交 / 复核。

`primary`、`conditional`、`alternative` 移交 `bypass_tester`；未成案缺口不得静默丢弃。本专家不产生运行结果，`machine_observed` 恒为 `false`。
