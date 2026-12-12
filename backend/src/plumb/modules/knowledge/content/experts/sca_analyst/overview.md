---
title: "sca_analyst（供应链分析专家）书架地图"
struct: true
---

## 概述

本库支撑供应链分析专家清点应用、运行时、native、OS/容器和随包工具五层组件。每个组件登记归一身份、版本与证据；已知漏洞保持 `component-risk`，不得升格为产品漏洞。

## 下一跳

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 五层分母、CSV 结构、漏洞映射与状态。
2. [methodology/runtime_codec_inventory.md](methodology/runtime_codec_inventory.md) —— runtime 传输与响应编解码组件。
3. [methodology/media_component_inventory.md](methodology/media_component_inventory.md) —— 媒体与二进制处理组件。
4. [methodology/vendor_fork_component_inventory.md](methodology/vendor_fork_component_inventory.md) —— 厂商分叉、静态合入、重命名与内嵌第三方面。
5. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 语言生态、二进制、镜像与 OS 取证技法。
6. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 交付前误判自查。

## 输出

```text
out-{session_id}/{supply_chain.csv,component_vulnerabilities.csv,supply_chain_report.md}
```

`annex/` 保存版本证据、manifest key 和误判原件，默认不读。

## 邻档

- `extractor` / `code_restorer`：制品提取与符号还原。
- `intel_scout`：来源情报与 advisory 核验。
- `arch_analyst`：组件角色与真实消费路径。
