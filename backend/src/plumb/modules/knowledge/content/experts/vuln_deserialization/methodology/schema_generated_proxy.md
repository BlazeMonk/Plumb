---
title: "服务契约生成代理审计"
doc_class: "methodology"
owner: "vuln_deserialization"
must_read: true
source: {kind: "external", ref: "public technical reports reviewed 2026-10-28; generalized root-cause patterns only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
    - {kind: "artifact_signal", match: "eq:remote_schema_or_proxy_generation"}
  not_applies:
    - {kind: "artifact_signal", match: "eq:static_local_schema_only"}
  prerequisites:
    - "外部契约导入入口、生成器、编译/加载和调用点可回溯"
    - "契约来源、操作选择和参数来源可判"
  stop_conditions:
    - "契约只被解析为文档，不生成代码、类型或可调用代理 -> 按 XML/HTTP 语言正常收口"
    - "生成类永不加载或无网络入口控制 contract -> 写排除证据"
    - "源码/二进制不可还原 -> NEED_RESTORATION/blocked"
  neighbor_boundary: "api_extractor=入口与合同登记 | vuln_xxe_xml=XML 解析 | vuln_ssrf=URL 取源与scheme | vuln_file_access=文件落点语义 | vuln_code_exec=执行类反噬 | 本档=契约生成动态类型、代理构造与调用"
evidence_required:
  - "remote_contract_entry_ref"
  - "parser_and_generator_ref"
  - "controlled_contract_fields"
  - "compiled_or_loaded_artifact_ref"
  - "proxy_invocation_ref"
  - "transport_binding_and_scheme_ref"
  - "request_body_shape_control"
  - "secondary_effect_evidence"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "导入 WSDL/IDL/远程元数据并在服务端生成客户端代理、类型或反射调用的目标"}
---

## 正文

### 1. 导入链

对每个允许导入服务契约的入口建立链路：

```text
外部 contract URL/内容
│ 解析器读取 schema、service、binding、operation、namespace、parameter
├ 代码生成器产生 proxy/type/serializer/binding
│ 编译、加载或反射实例化
└ 业务代码选择 operation，用外部参数 invoke proxy
```

每一步写代码位置和外部可控字段。入口可能来自管理 API、导入文件、服务注册、测试连接或插件安装；不能只查公开文档中列出的静态操作。

### 2. 可控域

契约至少枚举以下可控面：

1. service endpoint、scheme、host、port、传输类与 binding；
2. operation/method 名、类名、namespace、SOAP action、消息名与参数名；
3. simple/complex type、attribute、wrapped/bare、序列化规则和 body 前后缀；
4. credential、proxy、timeout、redirect、TLS 与客户端证书设置；
5. 最终方法的参数、数组层级、扩展属性和空值。

这些字段不属于单一 SSRF：endpoint 是 outbound，operation/body 影响生成对象，namespace 与包装结构可能成为下游体内容。

### 3. 必答问题

1. 契约内容在生成前是否有 allowlist 与版本校验；
2. 生成器是否证明目标消息为网络流，还是复用通用请求工厂；
3. URL scheme、type 检查、binding binding 和强转失败时是否仍继续；
4. 生成代码是在新程序集、动态类型、脚本或解释对象中执行；
5. 外部选择的 operation 与参数是否直接进入 invoke；
6. 请求体是否可包含完整用户可执行内容、属性、query、多行文本或结构化扩展；
7. 生成失败、传输失败或 TLS 失败是否仍有确定性本地副作用。

### 4. 收口

候选须列出生成代码证据、加载证据、调用证据、外部可控字段和次级原语。若目标出现本地/远端文件写、连接凭据泄露、服务端对象构造或远程方法调用，分别转写为相应材料，双报时保留本档的动态类型构造根因。没有实际加载与调用点时只写 `candidate/open`，不得用注释、帮助文档或示例程序作为目标事实。
