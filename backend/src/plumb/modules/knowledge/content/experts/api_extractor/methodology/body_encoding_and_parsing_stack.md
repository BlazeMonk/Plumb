---
title: "请求体编码与解析栈召回"
doc_class: "methodology"
owner: "api_extractor"
must_read: true
source: {kind: "manual", ref: "运营者 2026-10-28 body encoding interface recall 裁定", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S9"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
  prerequisites:
    - "完整业务代码、路由配置、网关配置和部署产物可读"
    - "请求体解析、压缩 inflation、代理或框架 middleware 符号可检索"
  stop_conditions:
    - "只有编码头配置无网络路由 -> 报告排除或缺口"
    - "解析器可读但从无网络入口 bind/ingress -> 排除区"
    - "wrapper 或 runtime codec 不可定位 -> open_items"
    - "运行入口与源码注册冲突 -> 双侧登记"
  neighbor_boundary: "arch_analyst=完整结构桥 | surface_mapper=功能域可达性 | sca_analyst=组件身份 | vuln_mem_primitive=解码缺陷 | dynamic_prober=验证 | 本档只登记网络接口与解析材料"
evidence_required:
  - "route or interface registration evidence"
  - "body parser or middleware ownership"
  - "content encoding or decompression switch evidence"
  - "bind or ingress evidence"
  - "runtime codec or wrapper symbol when locatable"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "产品真实网络入口上的请求体、流式消息体和框架解析栈"}
---

## 正文

接口清点不能只看 handler。凡网络请求体在进入业务对象前经过解析、解压、格式展开或框架转换，必须把该解析栈作为接口材料登记，仍保持现有 10 列输出。

## 必查栈

从路由注册反向核对：

```text
route / stream entry
-> content encoding recognition
-> body parser or inflation middleware
-> object / text / raw conversion
-> runtime transport codec
-> business handler
```

必查信号：`Content-Encoding`、inflation 配置、body parser 注册点、压缩倍率限制、请求大小限制、流式 parser、客户端工厂或协议库中的 decode 调用、网关或反代是否透传编码头。`Transfer-Encoding`、`Content-Length` 与分块边界只作为传输封装证据记录，不能替代路由或 bind 证据。

## 输出规则

不新增列。每个网络可达路由或消息入口仍是一行；`notes` 可写 `body_encoding_stack`；`evidence_ref` 同时引用路由注册、解析器/wrapper 证据，`source_path` 保留静态来源路径，bind/ingress 归属分别写入 `bind_scope` 与 `ingress_or_gateway`。同一 handler 的不同编码分支若影响解析栈或认证边界，必须拆成独立接口行。网关删除编码头、服务端再解压或代理重写编码时，优先登记网关侧入口，并在材料中保留内部映射。

产出只服务召回；解码器缺陷、架构链和可达性分别交 `vuln_mem_primitive`、`arch_analyst` 和 `surface_mapper`。
