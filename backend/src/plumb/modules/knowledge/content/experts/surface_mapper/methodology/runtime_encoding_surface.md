---
title: "运行时传输编码与解码攻击面专项"
doc_class: "methodology"
owner: "surface_mapper"
must_read: true
source: {kind: "manual", ref: "运营者 2026-10-28 runtime encoding surface 裁定", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S9"}
    - {kind: "stage", match: "eq:S12"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "entry_scope", match: "eq:local_only_without_gateway"}
  prerequisites:
    - "已部署运行态以及监听或入口清单可读"
    - "存在请求体解析、响应导入、代理转发或流式传输能力线索"
  optional_inputs:
    - "架构文档"
    - "产品能力说明"
  stop_conditions:
    - "运行态不可读 -> blocked"
    - "入口到解码组件链缺失 -> partial"
    - "无组件或 wrapper 证据 -> open_items 交 arch_analyst/sca_analyst"
    - "确认无传输解码能力 -> no_runtime_encoding_surface"
  neighbor_boundary: "arch_analyst=结构链 | api_extractor=接口/method | sca_analyst=组件版本 | dynamic_prober=验证 | 本档只登记功能域和外部可达入口"
evidence_required:
  - "network entry or reachable capability"
  - "direction and functional domain"
  - "gateway or proxy behavior"
  - "runtime component and parser ownership"
  - "auth boundary and trigger mode"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "已部署产品的网络可达请求体、响应导入、代理转发与流式解码链"}
---

## 正文

本专项回答“传输解码功能从哪个产品能力触发”。它不新增输出或列，仍固定使用 13 列 `surface_inventory.csv` 和固定十节报告。

## 必查能力族

- `request_body_decoding`: API、管理台、消息通道或上传入口接收编码后的请求体。
- `response_import_decoding`: 导入、回调、抓取、同步、Feed、升级或集成功能解析外部响应体。
- `proxy_stream_decoding`: 反代、网关、协议桥或边缘转发中触发解码。
- `embedded_pipeline_decoding`: 文件、归档、消息或流处理管道进入运行时内建 codec。

每条链必须在 `notes` 写 `transport_decoding=<inbound|outbound|proxy|pipeline>`，并引用入口、功能域、运行时组件、协议、身份边界和触发方式。

## 行式选择

不新增 `surface_class` 取值。普通业务 API 走 `business_api`；导入、回调、同步、抓取走 `integration_connector` 或 `data_pipeline`；代理或协议桥走 `gateway_proxy` 或 `protocol_listener`。`entry_method` 填真实 HTTP method、`listen`、`connect`、`import`、`download` 或协议动作，不得只写 `decode`。

## 正向入口必需项

每个行必须定位：入口、网关或代理行为、产品能力名、功能域、请求体或响应体来源、编码选择点、解析器/wrapper、runtime codec 归属、worker 或进程、身份边界、是否自动或手动触发。若仅本地监听且无网关映射，仍以 `reachability=local_only` 保留入表并在第 9 节说明边界；如果外部入口把编码输入交给该本地组件，保留外部入口行并标明到内部组件的链。

功能域清点完成后，把组件版本缺口交 `sca_analyst`，结构缺口交 `arch_analyst`，接口细节交 `api_extractor`，解码缺陷与动态验证缺口分别交 `vuln_mem_primitive` 和 `dynamic_prober`。本档不证明漏洞或利用。
