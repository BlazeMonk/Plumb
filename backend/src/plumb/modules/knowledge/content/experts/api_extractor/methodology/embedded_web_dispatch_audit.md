---
title: "内嵌 Web 分发表接口还原"
doc_class: "methodology"
owner: "api_extractor"
must_read: true
source: {kind: "external", ref: "public monolithic web service interface-recovery analyses reviewed 2026-10-29; generalized dispatch table rules only", at: "2026-10-29"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S9"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "expert_class", match: "eq:B"}
  prerequisites:
    - "完整代码、反编译产物、制品字符串、配置、网关或运行监听中至少三源可交叉"
    - "存在自研 server、内嵌/魔改 server、path 分派数组或类似 Web 框架注册形态"
  stop_conditions:
    - "函数名、表项或 xref 无法恢复 -> 登记 partial_parsing 并交 code_restorer"
    - "只有字符串候选而无 bind/ingress/auth 证据 -> 报告缺口，不入 CSV"
    - "镜像包存在但未启用且无运行入口候选 -> dormant source entry，不入正式资产"
  neighbor_boundary: "arch_analyst=组件归属与入口链 | surface_mapper=功能域 | code_restorer=二进制反编译 | dynamic_prober=真实请求观测 | cred_config_hunter=内嵌凭据 | 本档=恢复网络可达接口/method/schema"
evidence_required:
  - "dispatch_entry_ref"
  - "handler_or_symbol_ref"
  - "path_method_action_ref"
  - "gateway_or_bind_ref"
  - "auth_filter_or_route_scope_ref"
  - "source_code_or_decompile_ref"
validity: {as_of: "2026-10-29", review_by: "2027-04-29", target_range: "任意把 HTTP path、action 或 protocol command 注册进静态表、二进制表或自研分派器的目标"}
---

## 正文

### 1. 适用判据

以下信号说明不能按常见框架路由扫描直接停止：

- URL/action 字符串集中在二进制 error、log 或 handler 函数附近；
- 数组/常量表包含 path、method、callback、功能号、页 ID、flag 组合；
- 多个用户态命令等于同一二进制，服务角色由参数决定；
- Web server 是厂商 fork，并内置模块、hook、handler registry 或 rewrite map；
- 管理面、用户面和维护面共用一个核心二进制但由不同 path 分派；
- 协议 server 将文本 action 映射到 binary command handler。

### 2. 分发表还原

1. **固定分派原语**：静态数组、注册宏、module handler、path map、action table 或 jump table；写出字段含义和求值顺序。
2. **恢复表项**：path、method、action、command、handler 指针、handler object、scope、feature gate、调用身份和参数 schema。stripped 二进制可由字符串交叉引用、常量结构宽度、相邻错误函数和反编译控制流重建，但必须标注证据等级。
3. **分离前后端语义**：前端 URL、表单 action、JS call table、静态资源重写和后端 handler 各自登记，再由网关映射合并；不要把 UI 文件当作后端接口，也不要把后端命令泄漏进 UI 缺口。
4. **分离入口域**：user portal、admin console、maintenance loop、remote access proxy、diagnostics、API legacy adapter 分属不同 scope；同一 path 放在多个入口域时拆成独立行。
5. **服务端 rewrite**：Gate/alias/rewrite/module hook 可能改变 path、action、method 或身份；源码表只能作为接口候选，不能替代 bind、ingress 或映射证据。
6. **控制流回溯**：每个网友点至少回溯到 handler 入口；handler 内容会动态决定 protocol command 或 action 时，把 dynamic action parser 单独登记。
7. **网络暴露兜底**：源或二进制命中后，仍需反向核对网关、bind、监听和 ingress。control-plane HTTP/WS 或已读分发表明确映射到产品 handler/action/schema 的入口，即使 local-only、loopback 或 same-host，也进入 `network_interfaces.csv`；若 front server 或网关映射了它，则同时登记网关侧入口和内部 backing bind。local-only、非 HTTP/WS 且无已读产品语义/外部映射的支撑面按 `local_support_transport_out_of_scope` 排除，不做额外探索。

### 3. 一致性检查

交付前核对四个差集：

```text
二进制字符串 ∪ 反编译表 ∪ 模块表 ∪ 配置 include
- 已输出接口
- 未覆盖表项/无法解析符号
```

同时核对 front/back path 是否等价、method/action 是否被网关替换、模板或语言包是否复用同一 handler、以及 dormant route 的启用条件。同一接口下不同 HTTP method 的认证分支不同时，必须独立输出。

### 4. 交付

仍写入 `network_interfaces.csv` 10 列。`listen_or_entry_path` 写真实 URL、URI 模板、action、message type 或 command；`product_component`、`ingress_or_gateway`、`bind_scope` 分别登记功能组件、外部入口映射和 bind 归属。表名、module hook、handler symbol、path 阶段和证据等级写入 `notes`。反编译恢复出的参数结构写入报告或解释材料，不新增 CSV 列。
