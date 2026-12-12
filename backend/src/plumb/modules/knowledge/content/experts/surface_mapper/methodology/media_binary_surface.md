---
title: "媒体与二进制编码攻击面专项"
doc_class: "methodology"
owner: "surface_mapper"
must_read: true
source: {kind: "manual", ref: "运营者 2026-10-27 媒体攻击面专项裁定", at: "2026-10-27"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S9"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
  prerequisites:
    - "已部署运行态与服务清单可观测"
    - "产品存在或疑似存在媒体处理能力线索"
  optional_inputs:
    - "架构文档"
    - "产品能力说明"
  stop_conditions:
    - "运行态不可读 -> blocked"
    - "媒体入口缺组件或证据 -> partial"
    - "确认无媒体能力 -> no_media_surface"
  neighbor_boundary: "arch_analyst=处理链 | sca_analyst=组件版本 | vuln_mem_primitive=自研解析缺陷 | dynamic_prober=验证 | 本档只登记可达面"
evidence_required:
  - "network entry and runtime component evidence"
  - "protocol and auth boundary evidence"
  - "trigger mode and media family evidence"
validity: {as_of: "2026-10-27", review_by: "2027-04-27", target_range: "已部署目标产品的网络可达媒体与二进制解析面"}
---

## 概述

当产品接收或处理图片、视频、音频、压缩流、元数据或文档内嵌媒体时，本规程把这些能力收敛为网络可达的后端解析面；无媒体能力时必须显式给出否定覆盖口径。

## 下一跳

- [运行时攻击面梳理规程](investigation_protocol.md) —— 输出字段、排除与状态。
- [运行时取证技法](../techniques/applicability_matrix.md) —— 进程、监听、网关与配置证据。
- [本库书架地图](../overview.md) —— 全部文档读序。

## 正文

### 1. 能力分母

必查六类，未命中也写检索范围：`media_ingest`（上传、导入、附件、归档媒体、摄像头/流）、`media_preview`（预览、缩略图、回放）、`media_metadata`（EXIF/XMP/ICC/字幕/封面）、`media_transform`（转码、缩放、水印、格式转换）、`media_scan`（病毒、DLP、OCR、二维码、水印识别）、`media_export`（打包、下载、分享、缓存）。

### 2. 入口定位

每条链必须从网络入口追到真实解析者，登记：入口、协议、方法、网关映射、身份边界、触发方式（`automatic|manual|scheduled|streaming`）、目标组件、文件来源和 `media_family`。重点覆盖自动扫描、附件预览、录像转码、消息媒体识别等免点击路径，不得只登记上传接口。

### 3. 纳入与排除

目标产品通过 HTTP、WebSocket、流协议、消息通道、网关或本地监听暴露的媒体/二进制入口，均进入固定 13 列 `surface_inventory.csv`（按实际绑定填 `public | gateway | internal | local_only`）；`notes` 写 `media_family=<family>` 与触发方式。仅前端处理且无后端解析证据则排除；若外网入口将文件交给本地服务，同时保留到内部组件的链。每行必须有运行时证据，仅凭扩展名、MIME、组件名或文档描述不得入表。

### 4. 收口

交付三类结论：可达面、入口到组件链、未覆盖或排除项。组件 CVE、解析缺陷与验证移交对应专家；本档不发请求、不下漏洞结论。
