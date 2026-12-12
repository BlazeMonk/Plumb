---
title: "free_auditor 常见误判与边界自查"
doc_class: "pitfall"
owner: "free_auditor"
must_read: true
source: {kind: "manual", ref: "Sprint 2 free_auditor anti-hallucination pitfalls", at: "2026-12-02"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  misjudge_signals:
    - "在已提供 extracted_root_abs 或 source_root_abs 时仍反复解压 tar.gz 浪费算力"
    - "仅凭 grep 命中危险函数名就提交 point.json，未验证外部路由可达与参数可控"
    - "将测试代码、未挂载的死代码或纯客户端 CLI 工具误报为服务端网络漏洞"
    - "point.json 的 point_id 与目录名不一致，或缺失 entry_point/location、vuln_class、evidence_refs"
  contrast_ref: "experts/free_auditor/methodology/investigation_protocol"
---

## 概述

列出自由深度审计中最常浪费算力或导致 `review_falsifier` / `dynamic_prober` 驳回的四类典型误判。

## 下一跳

- [自由深度审计规程](../methodology/investigation_protocol.md)
- [跨族狩猎技法矩阵](../techniques/applicability_matrix.md)

## 正文

### 1. 重复解包与盲目全盘 grep

- **症状**：无视物化只读目录树指针，重新对大型归档包运行解压或无过滤倾倒数万行匹配输出。
- **正判**：直接读取 `extracted_root_abs` / `source_root_abs` 只读目录，用有界 Python 脚本聚合输出关键命中摘要。

### 2. 有 Sink 无可达链路

- **症状**：看到 `Runtime.exec`、`eval` 或 SQL 拼接立即报候选，但参数全部来自常量、受信本地配置或未挂载的废弃类。
- **正判**：每个 `point.json` 必须追清从网络可达入口（Controller/Servlet/RPC/消息入口）到 Sink 的参数传递链，并在 `evidence_refs` 绑定真实代码观测。

### 3. 混淆研究环境与产品真实鉴权态

- **症状**：忽略全局 Filter/Interceptor 或反向代理前置限制，把受保护接口直接标成 `unauth`；或反过来看到表面鉴权注解就直接放弃，未检查路径解析绕过与默认密钥。
- **正判**：如实标注 `auth_precondition`；若需前置绕过或凭据跳板，在 `trigger.md` 写明组合条件供 `dynamic_prober` 与 `chain_analyst` 承接。

### 4. 破坏轻量 `point.json` 字段契约

- **症状**：`points/<point_id>/point.json` 内 `point_id` 与 `<point_id>` 目录名不一致，或漏填 `entry_point`/`location`、`vuln_class`/`expert_class_state`、`evidence_refs`。
- **正判**：提交前核对每个 `point.json` 必填四要素齐全，无孤立附属文件。
