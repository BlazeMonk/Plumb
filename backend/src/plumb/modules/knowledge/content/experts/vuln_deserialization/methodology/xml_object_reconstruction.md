---
title: "XML 对象图重构与延迟消费审计"
doc_class: "methodology"
owner: "vuln_deserialization"
must_read: true
source: {kind: "external", ref: "https://www.zerodayinitiative.com/blog/2026/10/20/cve-2026-35273-ssrf-to-rce-in-oracle-peoplesoft; generalized XML object-reconstruction rules only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  not_applies:
    - {kind: "artifact_signal", match: "eq:xml_document_only_without_object_construction"}
  prerequisites:
    - "服务端存在XMLDecoder或其他XML驱动的对象构造接口"
    - "输入源、类型解析、构造器/属性调用和延迟触发关系可回溯"
  stop_conditions:
    - "XML仅被强类型DTO或XML Binding读取，没有用户可控多态对象构造 -> 写排除证据"
    - "无法确认启动、扫描或恢复触发 -> candidate/open + dynamic_prober"
    - "调用链不可还原 -> blocked/NEED_RESTORATION"
  neighbor_boundary: "vuln_xxe_xml=XML解析 | vuln_file_access=写侧与落点 | dynamic_prober=触发观测 | chain_analyst=组合 | 本档=XML对象图构造语义"
evidence_required:
  - "parser_entry_ref"
  - "source_or_file_ref"
  - "object_type_resolution_ref"
  - "constructor_setter_method_ref"
  - "delayed_consumer_ref"
  - "type_gate_ref"
  - "verification_spec"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "支持当前目标XML对象构造语义"}
---

## 正文

### 1. 适用边界

XMLDecoder 等按 XML 描述对象图的接口属于反序列化面，不是普通 XML 文档解析。重点是服务端会按 XML 中的类型创建对象、绑定属性、调用构造器、setter 或 method，并可能触发资源访问。

强类型 DTO 或 XML Binding 不自动产生反序列化漏洞，必须继续核对类型选择、可触发构造器/属性和资源访问。

### 2. 构造链

对每个候选重建四段：

```text
输入来源 -> XML 解析 -> 对象图构造 -> 副作用 sink
```

四段必填：

- 输入来源：request、file、port、service、environment 或 artifact version；
- parse：XMLDecoder或其他XML对象构造接口；
- object construction：resolved class、constructors、properties、method calls、resource refs；
- sink：file、socket、interpreter、service call 或 command/package boundary。

### 3. 延迟消费

若输入源是 file，必须补启动扫描目录、初始化顺序、调度点或恢复触发。写入、加载和求值分离时，逐项写入方、目录消费者、加载顺序、运行身份、重启或服务初始化条件。不能把需延迟触发的点写成瞬时请求；无法确认时保持 candidate/open 并交 dynamic_prober。

### 4. 必答问题

1. decoder 的目标内类型、版本和运行实例；
2. input source 与写侧/网络控制链；
3. XML 能否选择目标内可反序列化类型；
4. 构造器、setter、method 是否在前序属性、后续属性或资源访问时触发；
5. allowlist 或 property filter 是否真实存在；
6. parse失败、类型转换失败或构造器失败是否回滚已触发副作用。

未全部回答时保持候选，不写 confirmed。

### 5. 排除

XML 无对象构造、强类型标量、file 无启动器或恢复任务消费、decoder 类型不存在或被 gate 阻断时，登记排除。排除必须引用 gate、类型源或生命周期代码，不能凭“仅配置”下否证。
