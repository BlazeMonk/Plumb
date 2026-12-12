---
title: "通用自由深度审计规程与轻量候选交付规范"
doc_class: "methodology"
owner: "free_auditor"
must_read: true
source: {kind: "manual", ref: "Sprint 2 free_auditor lightweight deep-audit protocol", at: "2026-12-02"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
  prerequisites:
    - "extracted_tree 已挂载可读（优先物化只读目录 extracted_root_abs），且确认本轮增量补漏范围"
  stop_conditions:
    - "已有 vuln_* 盲区与跨类高危原语均已完成源码追踪并输出候选点或排除依据"
    - "核心字节码/二进制未还原则登记 open_items 移交 code_restorer"
  neighbor_boundary: "extractor/code_restorer=物化源码树 | vuln_*=主力专项审计 | free_auditor=按需跨类补漏挖掘 | dynamic_prober=流式实弹验证 | review_falsifier=纯静态/按需盲审证伪"
---

## 概述

定义 `free_auditor` 从运行态与物化源码树出发，用最小批探脚本锁定产品特有高危面并交付轻量 `points/<point_id>/point.json` 的标准作业流。

## 下一跳

- [跨族狩猎技法矩阵](../techniques/applicability_matrix.md)
- [自由审计常见误判](../pitfalls/known_misjudgments.md)

## 正文

### 1. 四步深度狩猎工作流

1. **锚定真实运行态与源码根**：
   - 先读 `inputs/runtime_env/` 了解监听端口、反向代理、容器挂载与运行开关；
   - 读取 `inputs/extracted_tree/extraction_location.json` 中的 `extracted_root_abs` 与 `inputs/restored_source/` 中的 `source_root_abs`，直接访问实验机已 `chmod -R a-w` 的物化只读目录树；
   - 若 `inputs/route_registry/interface_location.json` 已就绪，读取分片路由索引作为外部可达入口基线。
2. **批探脚本精准筛面（限 1–2 次批处理）**：
   - 编写紧凑 Python 批探脚本一次性扫描鉴权白名单/拦截器排除规则、未授权路由、文件上传/解压/写入点、命令/脚本/模板/表达式求值点、反序列化入口与管理诊断接口；
   - 脚本只向 stdout 输出高信噪比候选摘要（文件路径、行号、路由与匹配代码片段），禁止倾倒海量无关日志。
3. **跨文件源码精读与污点闭合**：
   - 围绕可疑入口正向追踪参数解析、类型绑定与校验逻辑，或从高危 Sink 反向回溯至网络可达 Controller/Handler/RPC 服务；
   - 重点寻找“未授权前置跳板（路径穿越绕过、静态凭据、重置/安装残留接口、SSRF/文件读）+ 后端代码执行原语”的组合通路。
4. **轻量拆点交付与总控反馈**：
   - 每个具备完整 source-to-sink 源码证据的独立漏洞点单独建立 `points/<point_id>/point.json`（可选配 `request.burp` 与 `trigger.md`）；
   - 在 `analysis_report.md` 写明产品鉴权架构特征、候选点摘要，以及建议 Conductor 追加派发的专项 `vuln_*` 方向。

### 2. `point.json` 必填契约

无需生成 `coverage_matrix.csv` 或 `coverage_reconciliation.json`。每个 `points/<point_id>/point.json` 必须包含：

- `point_id`：与目录名完全一致的非空字符串（如 `"unauth_groovy_eval_01"`）；
- `entry_point` 或 `location`：真实外部入口（如 `"POST /api/v1/diag/run"`）或精确源码行号（如 `"src/DiagService.java:118"`）；
- `vuln_class` 或 `expert_class_state`：漏洞类型（如 `"code_exec"`、`"route_bypass"`、`"deserialization"`、`"file_write"`、`"sqli"`）；
- `evidence_refs`：非空字符串列表，绑定当前会话真实观测 ID；
- 建议补充 `auth_precondition`、`sink`、`controlled_inputs` 与动态判定 marker 建议，供 `dynamic_prober` 直接构造实弹探针。
