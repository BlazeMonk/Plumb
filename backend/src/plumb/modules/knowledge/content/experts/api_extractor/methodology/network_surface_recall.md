---
title: "容易遗漏的暴露接口召回规则"
doc_class: "methodology"
owner: "api_extractor"
must_read: true
source: {kind: "external", ref: "https://horizon3.ai/attack-research/ 200 articles (2026-10-28) · public SSRF-to-RCE chain methodology review 2026-10-28; generalized rules only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S9"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
  prerequisites:
    - "完整业务代码、路由、绑定配置和部署清单可读"
    - "源码、配置、反编译产物和运行时证据可交叉"
  stop_conditions:
    - "无 bind/ingress/auth 证据 -> gap，不做静默排除；control-plane local-only 或 same-host 仍进接口分母"
    - "有产品 action/topic/schema 语义的协议格式不可解 -> 未覆盖 entry 并移交"
    - "本地-only、非 HTTP/WS transport 在已读材料中无产品语义/外部映射 -> local_support_transport_out_of_scope；不执行额外分类，不继续 wire 协议逆向"
    - "多认证/协议分支 -> 先拆分再合并证据"
  neighbor_boundary: "surface_mapper=运行暴露面 | arch_analyst=拓扑 | dynamic_prober=行为 | auth_auditor=身份控制 | 本档仅记网络接口"
evidence_required:
  - "路由或协议注册证据"
  - "binding/ingress 证据"
  - "endpoint 认证边界证据"
  - "协议与方法定义证据"
validity: {as_of: "2026-11-28", review_by: "2027-04-28", target_range: "产品控制接口与外部映射入口；local-only 非 HTTP/WS 支撑通道仅在已读证据显示产品语义/外部映射时适用"}
---

## 正文

## 使用规则

本规则只提高召回率，不继承产品、CVE 或 payload。先按能力名、注册表和进程代码召回，再以目标 bind/ingress/auth 证据筛选；入表仍满足 10 列。

## 必查接口族

| 接口族 | 召回信号 | 必补证据 |
|---|---|---|
| 自定义 admin/JSON API | execute、manage、handler、operation 注册表 | operation 名、解析方式、认证 |
| 集成连接器 | listening/target connector、connector registry、handler class、operation selector、forwarder factory | 外部 listening bind、connector 选择器、目标 URL/method/body、认证和校验位置 |
| gRPC/Thrift/RPC | server start、service register、proto/RPC method、bind | 定义、service ID、请求格式、bind、auth |
| JMX/bean 管理 | Jolokia、MBean server、management port | bind、bean 名、可调用方法 |
| control-plane/协调服务 | cluster manager、agent controller、scheduler、queue console | 服务路径、控制方法、身份或集群地址 |
| 导入导出/维护 | import/export、backup/restore、job、debug | module/service、方法路径、调用身份 |
| 文件处理转换 | upload、preview/archive、文档转换 | 外侧路由、处理路径、内部服务 |
| 数据库/sidecar | embedded db port、连接串、调试 API | bind、网关映射、请求 schema |
| 调试/监控度量 | health、metrics、debug、pprof、console | bind、网关映射、认证 |
| 插件/扩展加载 | plugin loader、script engine、addon | 加载路径、入口、启用条件 |

## 排除与拆分

control-plane 的 loopback-only、same-host 或无网关映射接口仍进入 `network_interfaces.csv`，用 `bind_scope` 和 `ingress_or_gateway=none` 保留真实可达性；将这些入口归入报告排除区只属于 `surface_mapper` 的外部暴露判定口径，不是接口分母的删除条件。若服务 bind `0.0.0.0`、`[::]`、内网地址，或 gateway、反代、gRPC gateway、service mesh、cluster API、port-forward、容器网络可达该 handler，则同时保持在资产表并记录映射或网关侧入口。服务名含 `internal` 不是排除条件。

本地-only、非 HTTP/WS 支撑 transport 不设置主动召回义务；不要为了“发现并登记”它们扩展扫描面：

1. 只有在普通路由提取已经读到的证据中明确看到产品 action/topic/schema 或网关/service mesh 映射时，才升入 control-plane 接口。
2. 否则直接按 `local_support_transport_out_of_scope` 排除；如来自候选注册源，用 `excluded` + `closure_reason=local_support_transport_out_of_scope` 一次收口。
3. 禁止继续列归档成员、查协议 command class、恢复 codec 表、要求运行态探测或补写台账来闭合该通道。

同一服务多方法、协议或认证分支时按方法或协议族拆分。协议或 schema 无法解出时保留协议名、符号位置和 `partial_parsing`，移交 `code_restorer`/`arch_analyst`；禁止默默丢弃。
