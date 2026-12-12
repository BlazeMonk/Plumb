---
title: "api_extractor（全量接口收集专家）书架地图"
struct: true
---

## 概述

本库支撑全量接口收集专家从完整、已反编译的代码面清点所有产品控制的接口资产；先识别框架/运行时，再按公开路由注册机制提取，覆盖 HTTP、WS、gRPC、消息队列与自定义协议中具备产品 action/topic/schema 语义的接口。control-plane 的本地-only、loopback、same-host、internal-only 或无网关映射入口也必须进入接口分母，并在 `bind_scope`、`ingress_or_gateway`、`auth_boundary`、`notes` 中保留真实前置条件；产物为 CSV 与分析报告。

本地-only、非 HTTP/WS 的支撑 transport（Unix socket、IPC、cluster/grid、AMQP/MQTT、未知内部二进制端口）不属于本专家的主动清点分母。只有支配该通道的已读路由/注册材料明确给出产品 handler/action/topic/schema 语义，或已有网关/service mesh 映射时，才进入接口分母；否则直接按 `local_support_transport_out_of_scope` 排除。不得为了发现、分类或登记这类通道发起额外端口扫描、协议解析、归档成员枚举或 runtime prerequisite gap。后续安全问题确实需要该通道时，再由对应 owner 下发窄范围任务。
JVM 代码缺失 source_text 时，可先用单 class `bytecode_disassembly` 完成入口、注解、路由与方法签名枚举；方法体局部逻辑缺口保留为未闭环项。

## 下一跳

1. [methodology/framework_first_route_discovery.md](methodology/framework_first_route_discovery.md) ——框架识别、注册机制提取与路由宇宙对账。
2. [techniques/framework_route_inventory.md](techniques/framework_route_inventory.md) ——跨语言框架族路由注册机制种子矩阵。
3. [methodology/route_registry_contract.md](methodology/route_registry_contract.md) ——通用 path/注册点图、机器统计和 route_registry_check。
4. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) ——协议族、10 列输出、暴露筛选与报告结构。
5. [methodology/body_encoding_and_parsing_stack.md](methodology/body_encoding_and_parsing_stack.md) ——请求体解码与 body parser 栈。
6. [methodology/network_surface_recall.md](methodology/network_surface_recall.md) ——容易遗漏的接口族。
7. [methodology/service_contract_recall.md](methodology/service_contract_recall.md) ——服务合同、集成连接器与部署注册接口。
8. [methodology/embedded_web_dispatch_audit.md](methodology/embedded_web_dispatch_audit.md) ——自研 server、单二进制多 mode 与 path/action 分发表。
9. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) ——协议与来源取证矩阵。
10. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) ——交付前误判自查。

`annex/` 保存原件：`investigation_protocol__source_excerpts.md`、`known_misjudgments__case_law.md`，默认不读。

## 邻档

- [common/discipline/reading_protocol.md](common/discipline/reading_protocol.md) —— 读库纪律。
- `extractor` / `code_restorer` —— 完整代码来源与重新反编译。
- `surface_mapper` —— 功能域与可达面。
