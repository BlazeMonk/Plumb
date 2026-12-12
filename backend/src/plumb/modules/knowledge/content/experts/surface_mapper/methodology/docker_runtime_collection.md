---
title: "Docker/宿主机跳板运行时面采集"
doc_class: "methodology"
owner: "surface_mapper"
must_read: true
source: {kind: "manual", ref: "Docker runtime attack-surface collection review with OpenCode 2026-11-07; generalized methods only", at: "2026-11-07"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S9"}
    - {kind: "stage", match: "eq:S12"}
  prerequisites:
    - "授权实验宿主机与 Docker 目标可读"
    - "部署/extractor 的容器身份和材料闭包可用"
  stop_conditions:
    - "运行态/监听/网关证据不可读 -> blocked"
    - "架构语义不明 -> 交付 runtime-only 面并登记 open_items（status=complete）"
    - "局部反代/配置不可读 -> 标 not_observed 并登记 open_items，不凭猜测补齐"
  neighbor_boundary: "deployment_engineer=运行态 | arch_analyst=语义架构 | api_extractor=接口 | dynamic_prober=请求验证 | 本档=功能域与可达入口映射"
evidence_required:
  - "process_component_binding"
  - "listener_or_ingress_binding"
  - "gateway_or_port_mapping"
  - "config_capability_source"
  - "functional_domain_or_runtime_only_mapping"
---

## 正文

## 1. 采集原则

- 只做只读观测，不修改容器、网络、配置或运行状态，不发送业务请求。
- 每个正式入表行必须能回到进程/监听/网关/端口映射/配置来源中的至少一条原始证据。
- 架构语义缺失不取消采集，只降低功能域命名精度并生成 `runtime_only` / `unmapped_capability`。
- 环境变量、配置、日志和静态资源中的敏感值只记录路径、键名、类型、指向和脱敏语义，不把明文凭据写入交付。
- 所有可达性都写明观察视角：本次授权访问点/TaskPack 到宿主、网关、容器网络或运行单元的路径。`public/gateway/internal` 不是地址族名称，而是“该视角下被证据建立的实际可达性”。
- 采集命令失败、空输出或无权限时如实登记失败层；零命中不是存在或不存在的证明。禁止用常见默认路径（如标准数据库 Unix socket 名称）补成运行态事实。

## 2. 容器与编排闭包

1. 采集容器清单和实例指纹：容器 ID、镜像 tag/digest、入口点、命令、运行用户、状态、重启策略、健康检查、日志驱动与标签。
2. 采集端口映射和网络：宿主映射、容器 bind、自定义 bridge/overlay、容器 IP、网关、别名、DNS、入站 ACL 或网关规则。
3. 采集挂载和配置来源：bind/volume 的宿主来源、只读写状态、配置目录、数据目录、日志/证书/插件/升级目录；区分产品材料与宿主材料。
4. 采集进程树和辅助单元：主应用、wrapper、agent、scheduler、升级任务、独立 helper、protocol listener 与运行身份。
5. 采集编排状态与服务单元：compose/systemd/supervisor 线索、启动模板、环境变量名、bootstrap 脚本、依赖容器和数据面组件。

## 3. 网络、入口和反代

1. 从宿主监听与容器端口映射建立 entry table，区分 `public`、`gateway`、`internal` 与 `local_only`（**四者均入 `surface_inventory.csv`**）。每个候选记录 `observed_from`、实际 bind、Docker 网络模式与端口发布（`PublishedPorts` / `host` 网络）、监听进程和证明来源。
可达性必须由“观察视角 + 实际 bind/publish/路由证据”归一，而不是由地址族或容器网名称推导。同一服务在多视角可达时，以本次授权范围内已证实的最外层入口为主行，其他视角写入 `notes` 和 `observed_from`；禁止仅凭 `0.0.0.0`、容器 IP、IPv6 地址或网段名称进入清单。
2. 读取反代/LB/ingress 配置：server_name、listen、TLS 终止、路径转发、上游选择、header 注入/移除、协议升级、重写规则、超时、认证 offload；`bind_or_ingress` 优先写实际外部暴露点，`notes` 保留 `upstream_bind`。
3. 同一服务存在多个 bind 或 publish 时，以被证实的最外层授权入口为主，归并重复面；内部 bind 在报告中保留，不重复计入正式表。
4. `internal` 必须有容器网络/服务网格/授权跳板与当前 bind 的正向拓扑证据；若只有地址或端口而没有路由源/监听/ACL 证据，写入候选缺口而不是正式可达行。
5. 若入口由 Docker publish 提供（含 `-p 127.0.0.1:<port>:<port>` 或 `--network host` 绑定回环使宿主机可访问），必须保留进入 `surface_inventory.csv` 并核对产品配置（如 `localhost.only` / bind 配置），在 `notes` 与第 9 节说明该端口是**实验/容器隔离下的产品主入口**（`lab_or_host_exposed_primary_surface`）还是**产品原生本地面**（`native_local_surface`）；Unix socket 只有在只读观测中真实命中时才以 `local_only` 入表。
`local_only` 管理、调试、编排或升级控制面还应记录可实证的调用方形态（宿主机访问、同容器进程、同机 agent、sidecar、job/healthcheck 触发）与观测来源；无法证明时保留 `ssrf_target_candidate=unknown` 并进入 `open_items`，不得推断公网可达。
6. 读取证书元数据只到域名、签发者、有效期与声明关系，不导出私钥或会话敏感值。

## 4. 配置和产品能力闭包

- 优先使用已部署 `env_state`、extractor 的 `extraction_location.json` 和已提取材料，不重复解压大型归档。
- 在配置树中寻找：HTTP/Web 上下文、管理控制台、门户、API 网关、策略/插件目录、导入导出、备份恢复、任务调度、消息/目录/LDAP/OAuth/SSO、数据库/缓存/存储连接、诊断/健康/指标、升级/许可证。
- 把配置能力与进程和监听对齐；仅在配置中出现但无当前进程/监听承载的功能标 `static_only` 或缺口，不写成可达面。
- 检查条件启用和延迟暴露线索：feature flag、profile、license、环境变量、插件目录、sidecar/init、定时任务、健康检查触发的管理动作、仅特定模式监听的端口。能证明当前未启用/未监听才写排除；不能证实时进入 `open_items`。
- 静态前端资源可作入口线索，但必须回溯到后端路由/服务配置或运行组件，不能把纯 UI 资源写成能力入口。
- 能力命名按置信度收束：产品/配置明确术语优先；运行配置键、路由或服务名可直接映射时可用其中性名称；其余使用底座功能域加 `runtime_only` 或 `unmapped_capability`，不得凭端口号、组件名或公开案例猜产品能力。
- 对服务端取回、协议桥、HTML/JS/URL 重写和内容转换输出最小适用性表：候选能力、已查看来源、当前证据、`candidate/not_applicable/not_observed` 结论、owner。不得把“未命中”写成“产品不存在该能力”。

## 5. 高优先级功能域核对

对 API/网关/策略平台类产品，优先按以下能力域核对，本清单只是召回顺序，不是漏洞结论：

1. 管理控制台、策略/契约/证书/插件管理 API。
2. API 网关或代理面：路由、上游选择、协议桥、Header/身份转换、服务端取回。
3. 用户/开发者门户、文档、API 发布与订阅能力。
4. 数据导入导出、备份恢复、配置包、策略包、升级和回滚。
5. 身份集成：LDAP/SSO/SAML/OAuth/token/回调/目录绑定。
6. 运维诊断：health、metrics、job、license、日志与调试端点。
7. 消息、数据库、缓存、文件/对象存储等数据面连接与暴露路径。

每一个候选必须先获取当前实例的进程/监听/网关/配置证据，再进入正式清单或排除区。

## 6. 交付收口

- 输出 13 列 `surface_inventory.csv`，完整收录目标产品全部运行态入口面（`public | gateway | internal | local_only`）；第 9 节说明本地监听、容器端口发布边界与非产品排除项。
- 表体行粒度：功能域、身份边界、协议语义或后端组件链任一关键维度不同且有独立证据时可拆行；仅展示层或路径轻微变体可合并，并在 `notes` 写 representative paths/methods/capabilities。
- `evidence` 列最少写：合法 evidence ID（可加定位摘要）或当前产物相对路径加定位。不要写“docker ps / nginx.conf”这类没有定位的泛化描述。
- 报告第 10 节写 Limitations：缺失输入、影响的判断类别、已覆盖范围、补齐 owner 和顺序。采集失败层用 `not_observed` 表达，不用负面存在结论。
- 公开情报可写入 `Priority Hypotheses (non-evidence)`，但其 `evidence_refs` 只在本次运行态已观测到对应面时非空，否则为 `[]`。
