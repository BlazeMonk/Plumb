---
title: "报告装配规程：双层出版级技术报告与引用绑定"
doc_class: "methodology"
owner: "report_writer"
must_read: true
source: {kind: "manual", ref: "common/contract/product_final_output.md · 0day_Rubbish 12-section standard", at: "2026-12-07"}
annex: ["investigation_protocol__source_excerpts.md"]
constraints:
  applies_to: [{kind: "expert_class", match: "eq:D"}, {kind: "stage", match: "eq:S16"}]
  not_applies: [{kind: "expert_class", match: "eq:B"}, {kind: "expert_class", match: "eq:E"}]
  prerequisites:
    - "kernel 已提供任务身份、环境指纹与上游交付引用；只读源码树可读"
  stop_conditions:
    - "任务身份或核心报告规则缺失 -> blocked"
    - "无 accepted PoC -> 立即走 no-chain fast path 交付三件轻量产物"
  neighbor_boundary: "kernel=装配终态 | review_*=验证裁决 | report_compliance=合规lint | report_reconciler=对账 | 本档=装配已给定事实"
evidence_required: ["delivery_ref_set", "report_ref", "lab_instance_ref", "repro_bundle_ref", "independent_review_ref"]
validity: {as_of: "2026-12-07", review_by: "2027-06-07", target_range: "最终产品报告装配阶段"}
---

## 概述

将上游实证装配为**双层出版级技术报告体系**：顶层 6 节产品总览报告（`analysis_report.md`）负责全局视图与缺口收口，每条 `accepted` PoC 对应一份独立 12 节深度技术报告（`reports/<auth_mode>/<chain_id>/<poc_id>/analysis_report.md`，导出至 `~/.plumb/0day/`）。核心铁律：所有主张可溯源、状态不升格、认证边界不混淆、三对照验证与负面局限如实呈现。

## 下一跳

- [产品最终产物规范](../common/contract/product_final_output.md) · [报告写法矩阵](../techniques/applicability_matrix.md) · [报告误判](../pitfalls/known_misjudgments.md) · [引用格式](../common/discipline/citation_format.md) · [复现标签](../common/discipline/lab_repro_banner.md)

## 正文

### 1. 交付产物与双路径分流

```text
out-{session_id}/
├── analysis_report.md                                    # 6 节产品总览报告
├── report.json                                           # 机读索引（含 findings[]）
├── coverage_limits.csv                                   # 固定 10 列覆盖边界表
└── reports/<auth_mode>/<chain_id>/<poc_id>/analysis_report.md  # 每条 PoC 一份 12 节独立报告
```

- **No-Chain Fast Path（无 accepted PoC）**：不生成 `reports/`；直接交付 `findings: []` 的 `report.json`、6 节无链态 `analysis_report.md` 与 `coverage_limits.csv`。
- **完整路径（存在 accepted PoC）**：每条 PoC 一份独立 12 节报告（禁多漏洞合并），在 `report.json.findings[]` 逐条绑定 `{poc_id, chain_id, auth_mode, report_path}`。
- `report.json` 必填：`target`、`sections`、`claims`（含 `section_id/statement/verdict/evidence_refs/confidence`）、`findings`、`open_items`、`stop_reasons`、`coverage_refs`。
- `coverage_limits.csv` 固定 10 列：`scope_id,scope_type,covered_scope,method_source,result,evidence_ref,limit_reason,disposition,next_action,status`。

### 2. 单漏洞 12 节独立深度报告规程（Type A）

每份 `reports/<auth_mode>/<chain_id>/<poc_id>/analysis_report.md` 跨语言/跨框架通用，固定 12 节：

1. **`## 1. Overview — 概述`**：本次发现（入口→枢转→汇点因果、执行身份与回显/盲打）；产品/平台/运行栈简图；公开记录独立性（与历史相近 CVE 在端点/汇函数/根因上的差异，链头含 n-day 须声明）；验证边界（容器/VM/仿真形态、环境补充项、未改产品逻辑声明）。
2. **`## 2. Vulnerability Summary — 漏洞摘要`**：事实表（厂商、产品、版本、运行栈、组件指纹、入口、汇点、执行接口、净化、实测身份、认证门、主/相邻 CWE、CVSS 3.1、状态）；核心机理（从只读源码树核实并摘录 10–30 行关键代码 + 2–3 个决定性实现点）；全部前置条件。
3. **`## 3. Authentication Boundary — 认证与信任边界`**：防护门代码实现与豁免白名单；链条移除了哪道门、未触碰哪道门（界定 `unauth_rce` vs `auth_rce`）；相邻已拦截路径反例。
4. **`## 4. Attack Surface — 攻击面`**：入站端口、协议、反代/网关转发规则与应用路由分发模型；相关前置组件与被排除组件。
5. **`## 5. Sink Identification — 汇点识别`**：危险执行原语完整位置（`file:line`/符号/调用形式）；现有净化/转义/黑名单边界（或确证无净化）；执行身份来源与同根因兄弟汇点。
6. **`## 6. Source Identification — 源识别`**：可控输入字段、载体与解析路径（长度/编码/类型边界）；客户端或前层过滤、载荷必须满足的语法约束。
7. **`## 7. Data Flow — 数据流`**：端到端 ASCII 逐跳调用与污点图；阳性运行中实际送入解释器/OS/引擎的完整拼接结果；关键数据流性质（是否跨内存边界、为何不以状态码为判据等）。
8. **`## 8. Exploit Construction — 利用构造`**：脱敏请求序列；载荷构造逻辑与多载体变体表；随附 PoC CLI、退出码与刻意不做的破坏性行为。
9. **`## 9. Dynamic Verification — 动态验证`**：环境与观测通道表；**阳性运行**（脱敏实测输出、标记文件内容、属主/身份证据、稳定性重跑如 3/3）；**阴性对照**（良性输入零标记）与**门禁对照**（安全分支零标记，如适用）；**如实陈述的负面项、未证变体与局限**。
10. **`## 10. Reachability and Security Impact — 可达性与安全影响`**：逐跳可达性与典型部署网络位置；实际安全影响（权限、凭据/数据/控制面）。
11. **`## 11. Fix Recommendations — 修复建议`**：分层工程改造——① 根除漏洞类；② 输入校验与最小权限纵深防御；③ 链头/认证面加固；④ 自动化回归测试；⑤ 补丁前临时运维缓解。
12. **`## 12. CWE and CVSS — CWE 与 CVSS 定位`**：主类/相邻/前置 CWE 分类理由；CVSS 3.1 逐项指标取值依据；上游证据引用索引（直接引用上游真实原始 `evidence_id` / `artifact_ref`，严禁在 Delivery JSON 的 `evidence_ref`/`evidence_refs` 中添加 `dl:`/`ev:`/`ar:`/`env:`/`ctl:` 冒号前缀）。

### 3. 产品级 6 节总览报告规程（Type B）

适用于 `out-{session_id}/analysis_report.md`：
1. `## 1. 执行摘要与核心发现总表`（总发现数、按 `auth_mode` 汇总表与独立报告路径；无链时明示 No-Chain）；
2. `## 2. 目标产品与授权实验环境`（版本、部署拓扑、环境指纹与验证边界总述）；
3. `## 3. 认证与信任边界总图`（主要入口面认证分布与未授权/认证后严格分界）；
4. `## 4. 逐漏洞独立报告导航`（按 `unauth_rce`/`auth_rce` 列出每条链的一句话机理、PoC CLI 与 12 节独立报告链接，不重复正文）；
5. `## 5. 覆盖分母、未固化链与剩余缺口`（与 `coverage_limits.csv` 对齐，保留 `open_items`、`stop_reason` 与独立复核/反驳全量）；
6. `## 6. 产品级系统性修复优先级建议`（跨漏洞共性架构与安全基线整改路线）。

### 4. 装配流程与状态纪律

先逐条核实源码并写出 12 节独立报告，再装配 `report.json`、6 节总览 `analysis_report.md` 与 `coverage_limits.csv`，确保计数与路径 100% 一致；不升格状态、不泄露我方秘密/实验机公网 IP；产物暂存自验通过后顶层 `Delivery.status="complete"`，已满足门禁报 `"met"`，不适用条件项报 `"not_applicable"`。
