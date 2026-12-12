---
title: "服务合同与运行入口召回"
doc_class: "methodology"
owner: "api_extractor"
must_read: true
source: {kind: "external", ref: "public interface recall cases reviewed 2026-10-28 · public SSRF-to-RCE chain methodology review 2026-10-28; generalized interface families only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S9"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
  prerequisites:
    - "路由、配置、部署清单、反编译源码和运行监听证据可交叉"
    - "服务合同、代理配置或安装/升级包可解析"
  stop_conditions:
    - "服务合同无法解码 -> 保留 partial_parsing 并移交"
    - "入口无 bind/ingress/auth 证据 -> 报告缺口"
    - "运行入口与源码注册不一致 -> 双侧登记并移交架构/部署"
  neighbor_boundary: "surface_mapper=功能域面 | arch_analyst=拓扑 | dynamic_prober=协议验证 | cred_config_hunter/auth_auditor=材料与身份消费边界 | 本档=接口/method/schema/bind"
evidence_required:
  - "service_contract_ref"
  - "method_schema_and_binding_ref"
  - "ingress_or_gateway_evidence"
  - "auth_binding_evidence"
  - "route_to_runtime_binding"
validity: {as_of: "2026-10-28", review_by: "2027-01-28", target_range: "产品内网络映射的接口；纯本地且无网关映射协议不适用"}
---
## 正文

## 1. 目标

补齐容易被普通 Web 路由扫描漏掉的接口：服务合同、代理入口、部署脚本注册、平台服务注册和内部协议网关。

## 2. 必查来源

| 来源 | 召回对象 |
|---|---|
| WSDL/XSD/服务合同 | operation、message、part、SOAP action、namespace、endpoint binding |
| HTTP proxy/client 工厂 | 目标 URL、method/header 编码、认证方式、代理 host、路径改写 |
| 集成连接器 | listening connector、target connector 或 handler class；connector/operation 选择器；目标 URL、method、header、body、content-type、认证配置；入站参数到出站请求的映射行 |
| 远程导入契约 / 代理生成器 | import URL、operation 选择、namespace、transport endpoint、生成类/程序集、加载点、invoke site、外部参数 |
| 服务注册/依赖注入 | service name、implementation class、method、bind、认证 |
| 反射/动态派发契约 | 外部 token、resolver、class/type/method/constructor/event、模块/控制器/action、schema key 与调用元数据 |
| 管理和诊断页面源码 | 隐藏 operation、job、import/export、backup、license、debug 入口 |
| 反向代理/ingress | route、rewrite、backend、auth filter、协议转换、别名路径 |
| 安装/升级/部署包 | service unit、脚本、manifest、作业模板、端口映射、插件加载入口 |
| 前后端资产 | 表单、JS 调用、action、API 文档、错误页和示例请求揭示的后端路由 |
| 协议状态机 / 扩展合同 | 握手阶段、payload 类型、operation、vendor/feature/capability 字段、认证模式、transport fallback 和状态绑定 |

## 3. 输出约束

每个候选仍按 `network_interfaces.csv` 10 列登记；可解析 schema 时在 `listen_or_entry_path` 中写 operation/method/service，并在 `notes` 说明是 WSDL、代理、注册表或部署来源。

1. 服务合同里的每个网络 operation 单独一行；不合并成“SOAP 服务”一行。
2. 代理入口与后端目标分开记录，并附外部入口到内部 bind 的映射证据。
3. 平台注册的 RPC/管理方法和 HTTP facade 要去重，不因同名合并认证差异。
4. 集成连接器登记一条 listening 入口行，并把 connector 选择器、目标 URL、method、header、body 和出站前校验写入 `notes` 与解释材料；local-only、loopback、same-host 或 Unix socket target bind 仍进入接口表，并用 `bind_scope`、`ingress_or_gateway` 保留其真实前置。
5. 安装包或升级包中的 dormant route 可登记为源码候选；无 bind/ingress 证据时进入报告缺口。
6. 特殊协议接口只记录可恢复的协议、服务 ID、方法和绑定。无法解析的协议保留 `custom`、真实路径/符号和 `partial_parsing` 状态，禁止静默删除。协议合同必须尽力拆出阶段、payload 类型、远端可选字段和服务端状态写入/消费符号；无法恢复的字段写明缺口并移交 `code_restorer`/`vuln_protocol_auth`。同入口的多协议、fallback 或协议识别分支按独立接口变体登记。
7. 远程契约导入必须登记成一个“导入入口行 + 生成器/调用元数据”：外部网络入口是允许导入契约的产品接口；远端 schema 中的 operation、namespace 与 endpoint 是该入口的解析材料，除非产品另有调用/暴露点，不得直接计入已暴露接口。生成器类、加载点、invoke site 和外部参数控制转交 `vuln_deserialization`。
8. 反射 token 按操作语义登记：有限白名单/action 表中能选择不同产品操作的项需展开；无界类型/方法表达式保留一个派发规则及选择器，不虚构无穷操作。动态类/方法/构造器安全语义移交 `vuln_object_injection`。

## 4. 对账

交付前检查五个差集：服务合同 operation 是否全部入表；代理 route 与源码注册是否互相对上；平台注册是否暴露网关或协议桥；部署/升级脚本端口与运行监听是否一致；前端调用的后端路由是否在源码或配置中可解析。
