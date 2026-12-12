---
title: "框架优先的完整路由发现规程"
doc_class: "methodology"
owner: "api_extractor"
must_read: true
source: {kind: "manual", ref: "operator ruling 2026-11-14: framework-first complete route discovery", at: "2026-11-14"}
annex: []
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S9"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
  prerequisites:
    - "extractor/code_restorer 已交付完整代码、配置、部署制品或可用字节码"
    - "依赖、启动装配、container/server/proxy/ingress 材料可读"
    - "已知目标 bind、网关或运行态入口材料"
  stop_conditions:
    - "无法识别框架或运行时 -> 建立未识别框架缺口，禁止只按 REST 注解交付"
    - "无法恢复路由注册机制 -> unresolved_route，禁止字符串命中直接入表"
    - "操作及注册已证实但 bind/ingress 未知 -> 保留操作和属性缺口；未证实注册的线索保留候选"
    - "框架路由分母与交付 rows+exclusions+gaps 不平衡 -> partial"
  neighbor_boundary: "extractor/code_restorer=材料与还原 | intel_scout=公开框架文档或历史情报 | surface_mapper=可达面标注 | dynamic_prober=行为验证 | 本档=完整网络接口 METHOD/schema/bind 清单"
evidence_required:
  - "framework_identity_ref"
  - "route_definition_mechanism_ref"
  - "route_handler_registration_ref"
  - "bind_ingress_gateway_ref"
  - "route_universe_reconciliation_ref"
validity: {as_of: "2026-11-14", review_by: "2027-02-14", target_range: "任意语言、框架、自研 server、网关或协议桥构成的产品"}
---

## 正文

### 1. 强制顺序（四源合一 + 广度优先）

先用 2–3 分钟只读核查授权执行环境真值（运行进程、启动命令、监听端口、生效网关/服务配置与激活模块清单；不发目标请求、不 dump 凭据），再与原始部署包配置/契约、还原源码和未还原一方载体元数据对齐，立即启动广度优先的批量提取。禁止只扫反编译目录、禁止只从某个成功路径或单一框架推导全量、禁止耗时深挖个别接口的 TLS/Auth 属性而遗漏其他组件。流程如下：

```text
执行环境生效配置与端口真值 ∪ 部署包全量配置/契约 ∪ 还原源码 ∪ 未还原载体元数据
-> 激活一方组件进度台账 (work/component_progress.json)
-> 逐机制精读核心并自写定向批抽脚本（覆盖全部 13 协议族）
-> 四向防遗漏反查 -> 30 行分片 CSV 校验 -> 单次提交 O(1) interface_location.json
```

一个产品可同时存在多个前后端框架、多语言扩展、协议桥和自研 dispatcher；每发现一个激活组件或机制就加入 `work/component_progress.json` 分母。

### 2. 材料分母

先列出可能藏路由注册点的材料，再做定向检索；这不是全库 raw grep：

- 依赖清单与 lockfile：Java scope/provided/runtime、Node、Python、Go、PHP、Ruby、.NET、Rust、native 插件。
- 配置与启动装配：app/web/spring/xml/yaml/toml/json、web.xml、OSGi/blueprint、DI bean、server factory、service unit、CLI。
- container/server：Tomcat、Jetty、Undertow、Netty、Kestrel、uvicorn、Gunicorn、FPM、FastCGI、自研 loop。
- proxy/ingress：NGINX、Apache、HAProxy、Envoy、API gateway、service mesh、port-forward、k8s/compose/service unit。
- 路由来源：annotation/decorator、controller convention、route DSL、servlet/HttpHandler、RPC schema、dispatch table、message handler、generated code、前端调用表。
- 还原产物：source_text、bytecode_disassembly、symbol/string/xref、配置解析结果。

### 3. 框架识别

每个可路由 runtime 必须给出身份证据，不允许只写用途：

| 证据 | 结论 |
|---|---|
| dependency/import/bytecode | Web/RPC/消息框架与版本 |
| server/listener factory | 实际 HTTP/WS/协议容器 |
| DI/XML/OSGi bean | 注册对象与 path/URL mapper |
| proxy/ingress rewrite | 外部入口与内部 route 对应 |
| 入口目录约定 | MVC/RPC/GraphQL/WS/gRPC 位置 |
| 自研接口/常量表/反射注册 | 自定义 dispatcher 分母 |
| 构建产物 | annotation processor、codegen、插件路由 |

若两个证据冲突，分别登记；未知 runtime 不合并进 known framework，写 `unresolved_framework`。

### 4. 注册机制提取

跨语言通用工作单元是注册机制：声明式、命令式、目录/命名约定、配置 include、表驱动、反射、生成式、动态插件和代理映射。框架矩阵用于选适配器，不是封闭全集。每个组件都核对启动/import/load 与发现结果，零命中不能证明没有接口。

按机制批量展开：先精读 1–3 个核心装配/分派文件理解注册器如何选择类型/方法、组合 prefix、加载 schema（含 SOAP/WSDL、WS/WSS、gRPC、GraphQL、XML-RPC/JSON-RPC、MQTT/AMQP 控制面与自研协议），再在私有 `work/` 中编写针对性的确定性脚本批量提取全部成员并程序化生成五件套，而不是手工抄表或依赖固定正则。不得限定返回类型、固定注解空格或特定方法名。在十万级反编译文件场景下，先读取 `work/route_inventory_summary.json` 做组件分级（一方业务/配置/契约优先，副本去重并保留挂载路径，未引用三方库按组件证据批量排除），再针对剩余未匹配声明/handler 做反向差集对账。一个 router 多次挂载保留多组入口；继承、接口声明、别名、条件启用均保留关联。未知动态表达式写原表达式和缺口，不猜值。

按已识别框架定位所有公开 route-definition 机制（annotations、decorators、URLconf、bean、servlet mapping、router DSL、RPC method、schema、proxy location、message topic、custom action map）。每个机制至少回答：定义文件/符号、method/protocol、path/action/service/topic、handler、鉴权或过滤器位置、是否动态注册、是否被 proxy 改写。

不允许只提取成功一类（如 JAX-RS）后进入复核。凡启动期可注册、反射可注册、插件可注册、配置可启用的入口，都进入候选分母；无法解码时保留 `partial_parsing` 和符号位置。**严禁因为 `servlet_ref` / handler 引用暂未解析就大批丢弃 Servlet/Filter/OSGi/DI 注册记录**（须保留为 `unresolved_handler:<registrar_or_path>` 入表，或给出逐类抽样证明的合理排除）；**严禁把可执行服务端页面/脚本映射（如 `*.jsp`/`*.jspx`/`*.do`/`*.action`/`*.aspx`/`*.php`/`*.cfm` 等）按“静态资源”整批排除**——只有真正无服务端逻辑的纯静态资产（图片/CSS/字体/图标）才可排除。

### 5. 网络暴露收口

路由候选仍需 bind/ingress：control-plane 入口的本地 bind、loopback 或 same-host 即便无网关映射也必须进入接口分母，用 `bind_scope` 和 `ingress_or_gateway=none` 保留真实前置；网关映射时输出网关侧入口并保留 backing bind 关联。同一 method/action/topic 的认证分支不同则拆行；不能因非 REST、古老框架、自定义协议、无注解或无前端调用而丢弃。

本地-only、非 HTTP/WS 支撑 transport 的零额外探索边界：

- 只依据已经在框架/路由识别中读到的证据判定；禁止为了确认这类通道再调用依赖清单、listener 工厂、端口列表、进程归属或运行态工具。
- 已读材料明确显示产品 control-plane route/method/schema 或网关/service mesh 映射时，继续按本文件完整路由/方法/schema 流程闭合。
- 没有产品语义或外部映射时，直接 `local_support_transport_out_of_scope`；若它来自候选注册源，用 `excluded` + `closure_reason=local_support_transport_out_of_scope` 一次收口。不得创建 unresolved route、runtime gap，或执行 wire 命令、JAR 成员和 handler 表逆向。

### 6. 交付前路由宇宙对账

完成前计算每个 framework/runtime 的差集：

```text
framework route candidates
+ container/servlet/handler registrations
+ proxy/gateway routes
+ custom dispatch/action tables
+ RPC/WS/message schemas
+ observable runtime routes
- emitted csv rows
- justified exclusions
= unresolved routes
```

`analysis_report.md` 第 2 节必须给出 framework identity、route-source coverage、candidate/emitted/excluded/unresolved 数量；第 6 节保留 unresolved_framework / unresolved_route / partial_parsing。未识别的 runtime 或空 coverage 不得写成 complete；control-plane 的 local-only/loopback-only 路由同样进入 route_registry 与 interface 分母，仅在 bind/ingress 字段保留前置条件。Unix-only、IPC、cluster/grid、AMQP/MQTT 或未知内部 transport 未能由已读材料映射到产品 action/topic/schema 且无外部映射时，按 `local_support_transport_out_of_scope` 排除，不进入 route registry 的 unresolved route 分母。

### 7. 停止规则
### 7.1 补充候选参考与四向防遗漏反查

`scripts/route_source_inventory.py`（支持 `--extra-root` 同时融合源码树与生效配置目录）仅作为**补充提效参考图**（结果留在 `work/`，不作为准出件），**不是接口提取的主要逻辑，也不是完整路由分母**。模型必须独立主导四源发现与批量提取；对已发现的 Handler/Action/Servlet/SOAP/RPC 家族，即使暂缺外层挂载配置，也应先查运行环境/部署包配置或以 `unresolved_prefix:<handler_or_action>` 展开入表，严禁整块放弃。交付前须完成**四向无预设反查**：① 核对每个活跃监听端口、启动进程与反代/网关 `location`；② 核查所有零接口的已激活一方组件（含 `zero_hit_components_top50`）；③ 核对高信号协议/入口基类家族是否存在“大量源码命中但 CSV 为 0 行”的漏提差集；④ 抽样比对前端/SDK/测试/契约路径形态与 CSV 的差集。

### 8. 机器复核

交付前必须把路由宇宙落为 `route_registry.json`，并运行 `scripts/route_registry_check.py --strict --candidates route_source_candidates.json`。若操作 dispatcher 或动态注册没有展开成真实操作，必须保留 `unresolved`，禁止以 mount 数量替代操作数量。静态文件处理器保留匹配语义，不要求把无限/可变资源集合逐文件展开；业务操作与静态资源计数分开在既有报告中简述。机器内部一致性并非全量证明。



`work/component_progress.json` 必须记录逐组件扫描状态（`components: [{"name": "...", "active": true, "status": "scanned|pending|partial|excluded"}]` 或显式 `scanned_components` + `unscanned_components`），仅记录环境或目录元数据的文件不能证明覆盖完整。同时在 `work/exclusion_summary.json` 记录“原始注册数 -> 去重数 -> 产出数 -> 各类排除原因与数量”，防止未证明的大幅收缩。

没有组件/机制拓扑时只能 blocked/partial；某个注册机制未读、材料未处理或候选差集非零时，`summary.coverage_state` / `summary.final_state` 必须为 partial。阶段交付 complete 需完成本轮可执行枚举并登记实际阻塞，不能仅填写 gap 后停止。操作与注册闭合可支持静态枚举 complete；bind/ingress/auth 属性缺口单独保留，不虚构运行态。零接口也不是免检结论，必须解释每个组件的候选数量和排除证据。
