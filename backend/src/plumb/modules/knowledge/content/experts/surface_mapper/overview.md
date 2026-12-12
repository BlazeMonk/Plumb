---
title: "surface_mapper（运行时攻击面梳理专家）书架地图"
struct: true
---

## 概述

本库把已部署运行态、可访问服务清单、架构图和产品能力说明合成“功能域 × 运行态入口”攻击面报告。完整收录目标产品的全部运行态监听与入口面（`public | gateway | internal | local_only`），不因容器/实验机回环绑定而排除产品主攻击面，并在报告第 9 节清晰区分实验隔离主面、产品原生本地面与非产品排除项。本档不发请求、不验证漏洞、不下可利用性结论。

## 下一跳

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 输入、分母、功能域、本地监听与容器暴露边界及报告格式。
2. [methodology/runtime_surface_recall.md](methodology/runtime_surface_recall.md) —— 证据闭包、高风险功能域、公开情报优先级假设和遗漏自查。
3. [methodology/docker_runtime_collection.md](methodology/docker_runtime_collection.md) —— Docker/宿主机跳板视角的只读采集、网关映射和配置能力闭包。
4. [methodology/runtime_encoding_surface.md](methodology/runtime_encoding_surface.md) —— 条件专项：请求体解码、响应导入、代理流与 runtime codec。
5. [methodology/media_binary_surface.md](methodology/media_binary_surface.md) —— 条件专项：媒体与二进制能力入口。
6. [methodology/server_side_proxy_surface.md](methodology/server_side_proxy_surface.md) —— 条件专项：服务端取回、协议桥、HTML/JS/URL 重写和内容转换面。
7. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 运行时取证与映射技法。
8. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 交付前误判自查。

## 条件专项阅读闭包

前三篇方法论是必读。以下条件专项按当前实例能力触发，不等同于固定调用顺序：

- 命中请求体解码、响应导入、代理转发或流式传输能力线索时，读取 `methodology/runtime_encoding_surface.md`。
- 命中图片、音视频、文档、压缩包、元数据、自动扫描或预览转换能力线索时，读取 `methodology/media_binary_surface.md`。
- 命中服务端取回、协议桥、HTML/JS/URL 重写、内容转换或内部诊断代理线索时，读取 `methodology/server_side_proxy_surface.md`。

触发命中时必须在报告 `## 2. 输入与证据` 登记专项文档名和触发来源；判断不适用时也要写已检查范围。若知识包缺少命中专项文档，登记 `open_item`，不得静默跳过。

## 输出

```text
out-{session_id}/{analysis_report.md,surface_inventory.csv}
```

`surface_inventory.csv` 固定 13 列；`surface_class` 固定 12 值。

## 邻档

- `arch_analyst`：组件与信任域。
- `code_restorer`：只恢复二进制/混淆代码制品，供 `api_extractor` 和静态分析消费；其产物不是本档可达性证据。
- `api_extractor`：接口、method 与 schema。
- `auth_auditor` / `vuln_ssrf` / `chain_analyst`：身份控制、出站与组合利用。
