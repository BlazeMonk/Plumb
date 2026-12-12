---
title: "托管程序集还原契约"
doc_class: "methodology"
owner: "code_restorer"
source: {kind: "manual", ref: "plumb preparation_tools.ilspy fixed capability", at: "2026-11-20"}
must_read: false
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "artifact_type", match: "eq:dotnet_managed_assembly"}
  not_applies:
    - {kind: "artifact_type", match: "eq:no_managed_assembly"}
    - {kind: "artifact_type", match: "eq:original_source_available"}
  prerequisites:
    - "assembly path、SHA-256 与归属证据可追溯"
    - "assembly 类型、命名空间或类型清单已有初步证据"
  stop_conditions:
    - "输入不是 exact .NET .dll/.exe -> blocked"
    - "受信 ILSpy 缺失或版本不匹配 -> partial + capability_missing"
    - "任一计划类型未恢复 -> partial + residual"
evidence_required:
  - "assembly hash and path"
  - "planned type inventory"
  - "tool version evidence"
  - "restoration-coverage/v3 location handoff"
  - "raw-to-recovered map"
neighbor_boundary: "extractor=制品提取 | code_restorer=还原组织与覆盖裁决 | runner/kernel=受信工具执行 | 下游专家=只消费已登记 recoverable unit"
---

## 正文

## 固定动作

1. 只对 exact observed `.dll` / `.exe` 托管程序集请求 `ilspy.path`；追加 `ilspy.type=<exact fully-qualified name>` 可只还原一个计划类型。不要把整个安装目录或猜测路径传给工具。
2. 先建立 `planned_units`：类型、命名空间、入口类、路由/反射调用点等实际审计需要的最小语义单元；大型程序集优先逐类型请求，避免整包输出撞上固定捕获上限；不能把“程序集存在”等同于“类型已覆盖”。
3. `ilspy` 输出是 C# 重建代码，不是原始源码。交付必须保留 `semantic_equivalence_verified=false` 语义。
4. 输出必须拆到 `src/managed/<assembly>/<namespace>/` 下，禁止生成 `all.cs`。
5. 按 `restoration-coverage/v3` 对账：真实 C# 多文件源码树与 `location.json` 是主产物；ILSpy 的轻量 manifest 可作为可选证据。已知类型、程序集或能力缺口写入 open_items，不生成普通成功大表。

所有托管控件/框架/第三方程序集、嵌入在应用包内的 managed assembly、以及运行时动态加载的 .NET 依赖，都必须进入同一还原分母。若因能力受限无法恢复，必须显式登记 `partial + capability_missing`，不得因为其属于第三方依赖而视为可忽略资源。
6. ILSpy 输出缺失、解析失败或超过捕获限制时，保留已恢复类型与 residual；不得手写伪源码补洞。
7. 下游需要变量级审计时，只能消费 `included recovered` / `partial reconstruction` 的明确 unit；`missing` / `unavailable` 是静态盲区。
