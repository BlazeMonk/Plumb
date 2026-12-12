---
title: "动态类、方法与构造器派发审计"
doc_class: "methodology"
owner: "vuln_object_injection"
must_read: true
source: {kind: "external", ref: "public unsafe-reflection and runtime-dispatch reports reviewed 2026-10-28", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:vuln_object_injection"}
    - {kind: "dispatch_shape", match: "eq:external_token_selects_class_method_or_property"}
  not_applies:
    - {kind: "dispatch_shape", match: "eq:static_method_call_from_constant_code"}
    - {kind: "serialization_grammar", match: "eq:opaque_wire_payload_only"}
  prerequisites:
    - "入口到 token 的解析层、resolver、实例化/调用点和副作用类型可定位"
    - "候选类、方法或构造器在目标制品/运行时中可确认"
  stop_conditions:
    - "仅发现通用反射 API，但无外部 token、目标绑定或副作用 -> 非候选"
    - "resolver 只接受固定白名单且无白名单绕过 -> 记否定证据"
    - "类型/方法不可从制品或运行时解析 -> open_items，交 extractor/code_restorer"
  neighbor_boundary: "vuln_code_exec=完整代码/命令执行 | vuln_file_access=本地 include/写盘 | vuln_deserialization=线格式反序列化 | vuln_sandbox_runtime=运行时策略 | dynamic_prober=真实调用证明 | 本档=外部 token 到运行时类/方法/构造器侧的派发语义"
evidence_required:
  - "external_token_source_ref"
  - "token_representation_ref"
  - "resolver_binding_ref"
  - "invocation_and_signature_ref"
  - "receiver_or_loader_ref"
  - "reachable_side_effect_ref"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "把请求、XML、JSON、模板或协议 token 解析为运行时类、方法、构造器或处理器的目标"}
---

## 正文

### 1. 分母

外部 token 可以来自路径、表单、JSON、XML、模板、SOAP、协议字段、配置或生命周期状态。目标 selector 不限于 `class`：

- type/class/module/opcode;
- method/function/event/operation/service;
- property/field/argument name;
- page/form/component/controller/action;
- parser/serializer/binding/handler/builder;
- plugin、schema、contract、serializer 或 resolver 名。

### 2. 派发链

对每个入口建立五段链：

```text
外部 token
│ 解析、变形、归一化、schema 选择或脚本拼接
├ resolver
│ 查找、加载、构造、代理或方法绑定
├ invocation
│ 实例化、方法调用、属性赋值或事件注册
└ side effect
  本地文件、子进程、缓存、会话、状态迁移、资源加载或远端调用
```

必须登记 resolver 真实语义，不能只按函数名定案。常见族：`Type.GetType`、`Class.forName`、`ReflectionClass`、`class_exists`、`spl_autoload_register`、`Assembly.Load*`、`getDeclaredMethod`、泛用 `ReflectionUtil`、语言自带 `getattr`、框架 `getBean`、行为派发或路由表。类加载器、`AppDomain` resolver、静态初始化、构造器、finalizer、事件注册和加载后的代理同样属于 receiver，不可因“无参数”静默排除。

### 3. 核心判别

1. token 是否真的外部可控，还是仅从常量或固定表生成；
2. resolver 是否把 token 变成任意加载目标，或仅接受固定白名单；
3. 目标是否在当前制品、运行时、平台库或容器中真实存在;
4. 签名、参数个数、类型、调用上下文是否匹配;
5. dispatch 是发生在鉴权前、通过内层路由进入、受生命周期门保护, 还是需要已定身份;
6. 类/方法/构造器是否有 public、protected、内部 private、静态初始化或 finalizer 中的副作用;
7. 副作用是否可回到本地 file access、code exec、session state、缓存或远端 call。
8. 是否存在反射 resolver/autoloader/类加载回调，token 只是让 resolver 触发另一个更弱的目标。

同一 token 可能同时触发 resolver 和内部加载器。只要缺一个具体可达副作用, 只能保留为 `candidate/open`; 不复述同位置的 deserialization 或 code exec，除非原子间存在双档。

### 4. 输出

按共享契约六件套单独拆点，`point_id` 固定为 `dispatch_family × entry × token × target × side_effect`。`request.burp` 保留真实参数、内容类型和 token 原文; `trigger.md` 写清加载所需类、方法签名、运行时路径、版本和身份前提。若需要构造帧或私有调用，登记 `not_request_triggerable` 并转交运行侧专家。0 命中须给 resolver 清单、入口数、排除理由和补齐路径。
