---
title: "响应序列化 Getter 往返副作用"
doc_class: "methodology"
owner: "vuln_deserialization"
must_read: true
source: {kind: "external", ref: "public object bridge, serializer, and datasource analyses reviewed 2026-10-28; generalized root-cause patterns only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
    - {kind: "artifact_signal", match: "eq:bridge_or_marshaller_serializes_returned_attacker_object"}
  not_applies:
    - {kind: "artifact_signal", match: "eq:deserializer_returns_typed_primitive_without_return_serialization"}
  prerequisites:
    - "请求对象物化、调用点、返回值处理和响应序列化器可回溯"
    - "目标依赖树和工厂类路径可枚举"
  stop_conditions:
    - "返回值不经过 getter/自定义序列化/lazy loading -> 记排除证据"
    - "依赖树无可写属性或副作用对象不存在 -> 覆盖矩阵登记 0 命中"
    - "资源连接需外部不可得凭据且本地信任不存在 -> 只写材料缺口，不判可利用"
  neighbor_boundary: "vuln_server_injection=SQL/连接语法次级利用 | vuln_ssrf=外部连接 | vuln_file_access=文件副作用 | dynamic_prober=行为实测 | 本档=物化对象与序列化往返的根因"
evidence_required:
  - "request_materialization_ref"
  - "setter_and_property_control_evidence"
  - "method_invocation_ref"
  - "return_marshaller_ref"
  - "getter_or_custom_serializer_ref"
  - "classpath_and_factory_evidence"
  - "resource_side_effect_and_identity_ref"
  - "verification_spec"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "RPC/JSON/XML 对象桥、动态代理、ORM/连接对象和响应序列化路径"}
---

## 正文

### 1. 往返分母

每个对象桥/RPC 桥要画完整往返，而不是止步于方法调用：

```text
外部请求选择类型/方法/参数
│ 反序列化器实例化对象并置属性
│ 目标方法推进对象作为参数或返回值
└ 响应序列化器读取 getter、custom serializer、lazy 属性或子对象
```

四段都须登记代码位置：实例化器、可写属性、目标调用点、返回编组点。若桥会缓存、代理或包装返回对象，标出第二次触发机会。

### 2. 序列化行为

确认响应编组器的真实行为：是否读 getter、是否递归对象图、是否重排参数、是否调用自定义转换器、是否触发 ORM lazy loading、是否校验 getter 异常后仍输出，以及 getter 是否在请求异常路径也会执行。公开方法签名不能替代目标运行时实现。

### 3. 次级副作用对象

在依赖树中筛选四类候选：

1. 连接/数源对象：驱动类、URL/DSN、用户身份、口令文件、信任策略、验证 SQL；
2. 远程资源对象：协议、endpoint、代理、TLS、文件流或远程对象工厂；
3. 文件/缓存/配置对象：路径、输入输出流、模板、压缩器或序列化器包装；
4. 组合对象：一个属性驱动另一个对象延迟创建，或 getter 调用工厂、连接池、服务查找。

每个候选列：构造可能性、可写属性、副作用方法、触发时机、执行身份和外部可观察结果。对于数据源对象，本地回环、操作系统账号、空口令/无口令配置、连接池预热或验证查询必须单独登记。

### 4. 排除与收口

只有 setter/构造副作用而无编组触发时，不并入本专项；只有外部连接而无本地资源消费时，不判为完整链。候选必须保持反序列化根因，并把实际 SQL、远端访问、文件操作标成次级材料；真实触发交 `dynamic_prober`，组合利用交 `chain_analyst`。无命中时列出序列化路径排除证据与依赖树筛过的对象族。
