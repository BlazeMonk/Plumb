---
title: "运行态攻击面高召回方法"
doc_class: "methodology"
owner: "surface_mapper"
must_read: true
source: {kind: "external", ref: "public runtime surface cases reviewed 2026-10-28; generalized methods only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S9"}
    - {kind: "stage", match: "eq:S12"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
  prerequisites:
    - "已部署运行态、监听清单和网关/代理配置可读"
  optional_inputs:
    - "产品能力说明"
    - "公开漏洞/公开分析摘要（非证据）"
    - "只读运行观测或已有 capture 可用"
  stop_conditions:
    - "运行态、监听或入口归属证据缺 -> partial"
    - "仅在公网或 lab 外发现地址 -> blocked"
    - "协议/服务归属不明 -> open_items 移交"
  neighbor_boundary: "arch_analyst=结构 | api_extractor=接口细节 | dynamic_prober=请求验证 | chain_analyst=组合 | 本档=功能域与可达入口映射"
evidence_required:
  - "process_component_binding"
  - "listener_or_ingress_binding"
  - "functional_domain_mapping"
  - "runtime_only_or_static_only_classification"
validity: {as_of: "2026-10-28", review_by: "2027-01-28", target_range: "授权 lab 的运行态；禁止继承厂商、产品或 CVE"}
---
## 正文

## 1. 运行态证据闭包（无固定采集顺序）

以下是覆盖层，不是必须按序执行的流水线；可以按部署形态、权限、环境稳定性和预算并行或重排。交付前必须逐层标记 `observed | not_observed`，并完成对账。

- 部署单元闭包：物理/VM、容器、服务单元、后台任务、插件进程和升级/维护进程。
- 运行归属：进程树、运行身份、环境变量、启动命令、服务单元、挂载、配置文件来源和当前功能开关。
- 监听与入口：bind、端口、协议、socket、网关映射、反代规则、证书和入口层。
- 调用面：主/管理/文件/数据/协议/调试/升级/集成功能分别到达哪个组件。
- 功能域 × 入口对账：产品说明或架构图缺失时，先用底座功能域和配置语义建立映射，把未归属项标 `runtime_only` / `unmapped_capability`，在 Limitations/open_items 写明缺口并以 `complete` 正常交付。冲突以当前运行态为准，静态说明写入差异。

## 2. 不可只看端口

同一端口可能承载登录、管理、调试、上传、导入、代理和协议桥；同一功能也会分布在多个协议上。还必须区分同入口多路复用、协议识别分支和 transport fallback：不能把安全入口等同为端口名，也不能把 UDP/TCP/TLS/代理形态默认成一服务一协议。每行写：

- 产品功能域和业务术语；
- 运行时组件与进程/服务；
- 外部入口、内部 bind 和身份边界；
- 协议与操作，例如 `connect`、`publish`、`upload`、`deploy`、`execute`；
- 入口层是否替换身份或转换协议。

## 3. 高风险功能域召回

| 功能域 | 必查入口 |
|---|---|
| 管理面 | 控制台、服务 API、策略/账号/证书/插件管理、只读管理身份 |
| 数据面 | 导入导出、备份/恢复、补丁包、报表、索引、检索、同步 |
| 文件面 | 上传、下载、预览、转换、压缩解包、隔离区、归档回放 |
| 协议面 | 网关、HTTP 代理、WSDL/服务合同、目录或身份协议、UDP/IKE/DTLS、telnet/SSH 类运维协议 |
| 调试运维 | diagnosis、metrics、health、job、scheduler、license、升级和回滚 |
| 集成面 | webhook、代理目标、消息队列、内部 RPC、数据库协议、回调和第三方连接 |

从产品能力文档取名，再由运行配置确认；文档没有但运行态存在的入口标 `runtime_only`。

文档里的“内部”不能直接当作不可达。以下字段必须落行：

- 包/服务单元中的 hidden updater、scheduler、anomaly、maintenance、backup/restore、plugin loader、diagnostic；
- bind 地址与监听面(`0.0.0.0`、回环、IPv6、容器、Unix socket、gateway/Proxy `pass`)；
- 是否由主控制台、反向代理、独立 agent 或 supervisor 引出；
- 进程身份、运行用户、init service、启动模板和 bootstrap script；
- 产品声明的 intended network location 与实际 bind/gateway 的差异。

若静态文档写 internal-only，但运行态 bind 或 gateway 让外部实验室可达，行级至少保留 `runtime_only` 和实际 bind/gateway 证据，不要降为内部私有面。



## 3A. 采集失败、条件启用与不存在

- 统一使用 `runtime_only`、`static_only`、`unmapped_capability`，不要混用连字符变体。
- 条件能力优先从只读来源召回：feature flag、profile、license、插件目录、sidecar/init、定时任务、健康检查触发的动作、环境变量开关和单模式监听配置。能证明当前未启用写排除；不能证明时进入 `open_items`。
若候选依赖延迟初始化、job/healthcheck 触发、license/profile 变化或 sidecar 就绪，且本次观察窗口未复核到该触发条件，应写成“观察窗口/触发条件未复核”，并进入 `open_items`；是否补采由当前授权窗口、环境稳定性和预算决定，不得固化为必须重跑流程。
- 观测失败、空输出或读取无权限时，只能写“当前采集层 not_observed”。零命中或未检索不是存在/不存在的事实，禁止用常见默认路径或软件常识填补。
- 前端资源、公开案例或配置默认值只能形成候选；进入报告或 CSV 前必须有本次原始观测映射。

## 4. 前后端边界

登录页、表单和前端脚本不是攻击面本体，但必须反向解析它触达的后端路由。`admin_console`、`user_portal` 或 `protocol_listener` 需绑定时，先记录前端揭示的入口和参数，再转交 `api_extractor`；本档不可发请求，也不可把纯 UI 资源写成后端能力。

## 5. 遗漏自查

- 上传后由转换器或插件处理的文件是否已有功能域？
- 内部服务是否有网关、反代、代理、协议桥或调试入口映射？
- 是否包含升级、恢复、导入导出、license、回调和后台任务？
- 特殊协议是否有独立进程和身份边界？
- 诊断或只读服务会不会暴露路径、任务名、配置或接口？
- 产品内嵌的标准服务是否只写组件名而缺少产品功能归属？
- 同一端口或外部地址是否有多协议复用、raw TCP、TLS ALPN、代理升级或 fallback？
- 同一协议状态机是否被多个入口共享；无证据时按独立入口登记并写差异。

只做面映射；能否触发、绕过或利用归后续专家。

## 6. 公开漏洞分析的合法用途

公开厂商通告、CVE 描述或漏洞分析只能抽象成能力域和优先级假设，例如管理 API、导入导出、服务端取回、协议桥、SSO 回调、插件/策略包上传、配置反序列化、诊断端点暴露。它们不得当作运行时事实：

- 只影响只读核对顺序，不用于创建正式 CSV 行。
- 不得复制触发细节、PoC、利用步骤或把版本映射成当前实例漏洞。
- 报告可选增加 `Priority Hypotheses (non-evidence)`：每项写 `hypothesis`、`derived_from`、`target_capability_domain`、`runtime_check_status`、`evidence_refs`、`owner`。若运行态尚未观测到对应入口，`evidence_refs` 写 `[]`。
`derived_from` 只记录来源类型或公开材料的版本/能力表述，不写成本次 evidence ID；版本或 CVE 映射只能提示核对优先级，不得推导当前实例存在该入口、配置或漏洞。
- 正式 CSV 行必须来自本次运行态/配置/网关证据；公开情报只能让高优先级功能域先被核对。
- 公开情报不可得时不能阻塞交付，也不得强置 `partial`，只在 Limitations/open_items 登记缺口并继续内部证据梳理。
