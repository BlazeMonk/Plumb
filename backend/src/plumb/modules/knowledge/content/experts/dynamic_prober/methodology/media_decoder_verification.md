---
title: "媒体解码候选点验证专项"
doc_class: "methodology"
owner: "dynamic_prober"
must_read: false
source: {kind: "manual", ref: "运营者 2026-10-27 媒体攻击面专项裁定", at: "2026-10-27"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S11"}
    - {kind: "stage", match: "eq:S12"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
  prerequisites:
    - "全部 vuln_* 专家报告与逐点 verification_spec 已装配"
    - "靶场指纹、白名单、认证材料和基线媒体样本可用"
  stop_conditions:
    - "环境指纹或白名单不合法 -> inconclusive/blocked"
    - "基线或必要候选字段缺失 -> inconclusive"
    - "对照失败 -> inconclusive，不得推定 exists"
  neighbor_boundary: "vuln_mem_primitive=候选来源 | surface_mapper=入口链 | arch_analyst=运行组件 | sca_analyst=版本 | 本档只做点绑定验证"
evidence_required:
  - "target_ref and lab environment evidence"
  - "machine_observed media trigger evidence"
  - "baseline and negative control evidence"
  - "runlog request/response/process evidence"
validity: {as_of: "2026-10-27", review_by: "2027-04-27", target_range: "已交付的媒体解析、解码、元数据与压缩流候选点"}
---

## 概述

本规程用于在真实 lab 中验证静态专家交付的媒体解码候选点，用基线、触发样本与阴性对照得出 `exists/not_exists/inconclusive`，不做无候选的广域 fuzzing 或新漏洞发现。

## 下一跳

- [动态验证调查规程](investigation_protocol.md) —— 点目录、三件套、证据与终态。
- [探针形式矩阵](../techniques/applicability_matrix.md) —— 请求、流、上传、进程与日志观测。
- [本库书架地图](../overview.md) —— 全部文档读序。

## 正文

### 1. 输入组合

按 `verification_spec` 整理入口、格式、候选字段、触发方式、目标组件和期望信号，构造合法基线、仅改候选字段的目标离差样本与复原候选择字的阴性对照。样本必须经真实入口送达，并记录请求、响应、作业、进程、退出信号或崩溃证据；不得绕过入口写宿主机，除非候选本身为本地导入路径。

### 2. 判定

`exists` 要求同一靶场入口下触发样本出现候选点绑定的机器可见信号，且基线和阴性对照均无。信号可为崩溃、sanitizer、预期错误状态、日志 marker 或响应差异。`not_exists` 要求三对照完整且静态与入口条件成立但无信号；路径不可达、认证缺失、前置拦截、无观测或对照失败均写 `inconclusive`。

复现脚本落盘在实验机 `out-{session_id}/repro/<point_id>.py`（过程明细保留在私有 `work/`），最终唯一控制面交付仍是 `out-{session_id}/dynamic_verification_result.json`，不得把多个媒体点或多个字段差异合并判定。

### 3. 边界

发现新格式、parser 或链路时登记缺口交 kernel，不得扩大当前点结论。广域 fuzz、ROP 和命令执行归后续专项；本档不得把超时或资源耗尽升格为原语。
