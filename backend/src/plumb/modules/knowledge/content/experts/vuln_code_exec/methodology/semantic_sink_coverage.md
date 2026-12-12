---
title: "语义 sink 覆盖验收标准"
doc_class: "methodology"
owner: "vuln_code_exec"
must_read: false
source: {kind: "manual", ref: "vuln_code_exec/AGENTS.md", at: "2026-11-26"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:vuln_code_exec"}
  not_applies:
    - {kind: "expert_id", match: "eq:vuln_route_bypass"}
---

## 0. 目的

`vuln_code_exec` 的准出单位不是“每个接口一行”。本专家必须证明：**每个已知的代码/命令执行语义 sink 类，都完成了全量反向清点**；命中该类的每一个具体 sink 也要回溯到真实入口或明确登记缺口。接口清单只作为 lineage/provenance 输入，不是本专家的覆盖分母。

## 1. 固定语义单元

以下 18 个语义单元是版本化分母。它们代表语义面，不代表某个语言、框架或产品：

1. `ce01-os-command-string`
2. `ce02-structured-command-argv`
3. `ce03-external-program-delegate`
4. `ce04-native-code-eval`
5. `ce05-expression-language`
6. `ce06-template-engine`
7. `ce07-remote-code-loading`
8. `ce08-script-engine`
9. `ce09-action-descriptor`
10. `ce10-job-or-scheduler`
11. `ce11-plugin-loader`
12. `ce12-custom-dsl`
13. `ce13-stateful-log-parser`
14. `ce14-web-server-map-helper`
15. `ce15-configuration-dsl`
16. `ce16-recovery-script`
17. `ce17-recursive-shell`
18. `ce18-encoding-normalization`

新增 sink 类必须升级 `static_audit_coverage.version` 和对应 checker，不允许运行时静默增减分母。

## 2. 每个语义单元必须证明的事

每个 `required_sub_item_id` 恰好对应一行 `coverage_matrix.csv`。该行不是“抽中一枚代表性 sink 就完成”，而是该语义类的反向清点结果：

1. `sweep_scope`：写清被搜索的源码、配置、脚本、恢复档案、依赖/包清单和已还原产物范围；不得只写产品名或语言名。
2. `sinks_reviewed`：本轮在该语义类中定位到的具体 sink call/descriptor/加载点数量。
3. `traced_sinks`：已经完成 `sink → 中介 → 入口/source` 反向追踪的具体 sink 数量。
4. `excluded_sinks`：有实现级依据排除的具体 sink 数量（例如常量实参、读侧不会重解析、选择器不可控）；排除依据必须落在该 semantic row 的解释/证据中。
5. `trace_orphans`：既未反向追踪也未有效排除的 sink 数量。`unresolved` 允许大于 0；闭环结论必须为 0。
6. `conclusion`：只能从 `candidate | refuted | not_applicable | unresolved` 选择，并对应 matrix 行的 `result`。

每个单元必须满足：

```text
sinks_reviewed = traced_sinks + excluded_sinks + trace_orphans
```

不存在未解释差额；candidate 单元必须至少有 1 个 `traced_sinks`。
6. 命中多个具体 sink 时，该 semantic row 的 `point_ids` 必须完整列出所有候选；不得用一枚代表点吞掉同类其他发现。
7. 无命中是合法结论，但必须给出 scoped negative evidence（搜索范围、正/负控制或显式 `not_found:<scope>`）；不得写“没有 Java 命中”就宣称全类无风险。

## 3. 报告中的机器段

`analysis_report.md` 必须包含 `## Semantic sink coverage`，并逐单元输出：

```markdown
### semantic_unit: ce01-os-command-string
sweep_scope: <source/config/package/restored-material scope>
sinks_reviewed: 3
traced_sinks: 3
excluded_sinks: 0
trace_orphans: 0
conclusion: candidate
```

`vuln_code_exec` 本地 checker 会校验这些字段，并与 `coverage_matrix.csv` 的 `sub_item_id`、`result`、`point_ids` 对账。

## 4. 入口与权限的处理

候选点仍必须回答入口、可控参数、执行原语、引擎/调用形态和触发条件。权限、登录、CSRF、过滤器和网络绑定只能写入 `auth_precondition` / `blocking_controls`，不能作为本专家否证理由。接口无法访问、需要管理员、同主机或延迟触发，都不是删除 source→sink 候选的理由。

## 5. 与接口清单的关系

accepted `interface_inventory` 是完整入口资产输入：

- 真实候选的入口身份和对账仍必须引用 accepted interface identity；
- Host 只选择一个 accepted interface anchor 作为 provenance，用于冻结材料 lineage；
- 覆盖率以 18 个 semantic units 为分母；
- Lead 不应把 semantic coverage 打回为“3,000+ 每接口一行”。
