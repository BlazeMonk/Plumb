---
title: "全量接口提取技法矩阵"
doc_class: "technique"
owner: "api_extractor"
must_read: true
source: {kind: "manual", ref: "运营者 2026-10-23 裁定", at: "2026-10-23"}
annex: []
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S9"}
  prerequisites:
    - "完整业务代码与反编译产物已入库"
    - "网关 / 反向代理配置已入库"
  falsify_by:
    - "缺少操作或注册证据；bind/ingress 属性未知须明确保留"
    - "只有字符串命中、无路由或协议入口"
    - "源码与配置交叉不一致"
  failure_modes:
    - "把契约文件中的路径当已挂载入口"
    - "把本地 only 接口当作网络面"
    - "把 SPA 兜底页当 API"
    - "把协议名当成接口"
  evidence_required:
    - "source_code_ref"
    - "bind_or_ingress_ref"
    - "protocol_family"
    - "interface_entry"
validity: {as_of: "2026-10-23", review_by: "2027-01-23", target_range: "完整业务代码与网关配置"}
---

## 概述

按协议族和载体找接口，并把“网络暴露”证据落到每一行。

## 正文

`[K]` ＝ kernel/wrapper 才有权：派单与输入装配、门禁判定、rework 与终态、冲突台账标记。
`[本]` ＝ api_extractor：只读代码、配置、反编译产物与网关信息，不执行代码、不发请求。

| 协议 / 载体 | 提取办法 | 需要的证据 |
|---|---|---|
| Framework/runtime route universe | 先识别 framework/runtime，再收集该框架全部公开路由注册机制，最后得到协议无关候选宇宙 | framework identity、route definition、handler、bind、ingress/gateway 交叉证据 |
| HTTP / HTTPS | 路由注册点、注解、Swo/Gin/Express/FastAPI 等 handler 和 path | 后端 handler、bind、入网关或 ingress 行 |
| WS / WSS | 握手 handler、upgrade 装饰器、subprotocol 常量 | upgrade 入口、bind、网关映射 |
| gRPC | service 定义、registration、proto 反编译产物 | 入口注册、bind、网关 |
| GraphQL | schema、resolver、路由挂载 | schema/resolver 行、bind |
| SOAP / XML-RPC / JSON-RPC | WSDL、wsdl2java、dispatch map、method registry | 后端服务注册、bind |
| MQTT / AMQP | broker、topic/routing key、message handler | broker 入口、topic、bind |
| binary / custom | socket inspect、日志、协议注册表、反射框架、包体常量 | 真实 handler、bind、协议入口 |

按组件共享证据进行交叉，不逐接口重复收集三份材料：

1. 后端代码 / 反编译符号
2. 配置或网关
3. 部署产物或启动装配

### 判别标准

1. 操作与注册有证据；`bind` 或 ingress 未知时保留属性缺口，不伪造地址。
2. 有网络入口或网关映射。
3. 有协议族。
4. 有后端候选符号。
5. 有源码或反编译证据。
