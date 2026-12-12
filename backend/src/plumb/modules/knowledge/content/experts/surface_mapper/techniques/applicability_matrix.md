---
title: "运行时攻击面梳理技法"
doc_class: "technique"
owner: "surface_mapper"
must_read: true
source: {kind: "manual", ref: "surface_mapper 运行时攻击面梳理 2026-10-26", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S9"}
    - {kind: "stage", match: "eq:S12"}
  prerequisites:
    - "已部署且可观测的运行时环境"
    - "可访问服务、进程、网关和入口清单"
    - "产品架构说明与产品功能说明"
  evidence_required:
    - "runtime_component/source_ev:ar:env:"
    - "bind_or_ingress/source_ev:ar:env:"
    - "auth_boundary/source_ev:ar:env:"
    - "surface_inventory/csv"
  falsify_by: "入口有 bind/ingress/网关证据即可；运行态闭包缺失 -> blocked；缺少可选产品/架构说明时按底座功能域交付并登记 open_items"
  failure_modes:
    - "端口号当可达"
    - "本地-only 当外部"
    - "产品功能名写成组件名"
    - "只列Web，漏消息队列、插件、升级、运维面"
  neighbor_boundary: "deployment_engineer=部署与运行态 | arch_analyst=整体结构 | code_restorer=代码制品恢复/接口交接 | api_extractor=接口级搜索 | auth_auditor/bypass_tester=身份与绕过验证 | dynamic_prober=行为验证 | 禁止本档=发请求，做漏洞判断"
---

## 正文

## 1. 进程与运行单元归因

把每个入口落到一个明确的运行时组件，而不是只给一个入口编号。

| 项目 | 需要回答 |
|---|---|
| 进程/服务/容器 | 是什么，运行在哪里，权限是什么 |
| 组件类型 | 是自研、标准件、代理、插件还是辅助进程 |
| 入户能力/协议/身份 | 表明它是服务面还是管理面，属于哪个功能域 |
| 依赖关系 | 是否挂载在固定组件、服务网格或网关之后 |

证据来源：进程表、服务状态、编排单元、systemd、Docker inspect、K8s manifest、应用程序配置、启动脚本、架构文档。

## 2. 功能域反向映射

从产品能力反推网络入口，形成**功能域 → 运行时攻击面**的映射。

| 功能域 | 必查内容 |
|---|---|
| 核心业务 | 对外入口、关键处理路径、文件/消息/数据转换功能 |
| 管理能力 | 管理后台、策略配置、账户/权限管理、审计和日志 |
| 数据能力 | 导入导出、报表、备份、检索、归档、同步 |
| 集成能力 | 目录服务、通知通道、webhook、插件加载、第三方回调 |
| 运维能力 | 升级、健康检查、监控、诊断、更多管理协议 |
| 边界能力 | 身份、票据、协议桥、反向代理、文件解析 |

- 名称优先取产品自己的业务术语，不要只用「管理后台」「API」这类通用词。
- 邮件产品等专属功能必须显式展开，例如投递、附件、病毒扫描、隔离区、反垃圾、目录对接。
- 能力映射完成后，每个功能域至少要给出一个入口，或说明该功能只在本地网络可用。

## 3. 网络入口清单

只要入口来自外部、网关、服务网格或代理，且涉及产品功能处理，就应当进入攻击面清单。入口可以是：

- HTTP/HTTPS API 或页面
- WebSocket/WSS
- gRPC / GraphQL
- TCP/UDP 自定义协议
- 消息队列订阅/发布
- 文件上传/下载/预览/转换
- 插件或本机控制面
- 升级、卸载或管理工具
- 监控、诊断或调试入口
- 反向代理或边缘层映射

如果某个入口只承载前端逻辑且无后端处理能力，它不进入正式攻击面；但只要能触发后端能力，就必须归入对应功能域，不得因“看起来像前端”而整体排除。

## 4. 网关与代理识别

按下述顺序判断入口归属：

1. 外部入口地址是什么；
2. 内部服务绑定是什么；
3. 是否经过反向代理、服务网格、ingress、边缘节点或协议桥；
4. 代理是否做了协议转换、身份替换或路由拆分；
5. 内部服务是否只属于本地-only。

如果外部入口经过网关映射到本地后端，则主清单登记**外部网关入口**，同时把内部真实 bind 写进报告里用于理解，不建议作为独立攻击面并行重复登记。主攻击面以**外部真实入口**为准。

## 5. 身份与网络边界

攻击面清单必须区分：

- 端到端外部公开可达；
- 只通过网关或代理暴露；
- 只内部网络可达；
- 只本地或容器内可达。

网络边界和身份边界**不必等同**。同一个入口可能在内网、公网、VPN、服务网格、容器宿主机发布或代理层被分别配置不同权限。攻击面清单 `reachability` 固定四值：**`public | gateway | internal | local_only`**，并要求每值同时给出：观察视角 `observed_from`、bind/ingress/容器端口映射证据和监听进程/服务单元归属。`internal` 不是“看起来像容器网”，必须有当前拓扑、源到目标的路由或授权跳板证据；`local_only` **同样保留在 `surface_inventory.csv` 中**（不踢出清单），并在 `notes` 与报告第 9 节说明是实验/容器隔离主入口还是产品原生本地面。

## 6. 本地监听与容器暴露边界判别

以下情况在当前运行态下 `reachability` 标为 `local_only`（**仍入 `surface_inventory.csv`，不得伪装成 `public`**）：

- 绑定 `127.0.0.1`、`::1` 或 `localhost`；
- 只存在 Unix domain socket；
- 通过 Docker `-p 127.0.0.1:<port>:<port>` 或 `--network host` 回环绑定仅向宿主机暴露；
- 仅在单机或容器内网通信，且没有外部网关映射。

正确处理方式：

- 在 `surface_inventory.csv` 中保留该产品入口（`reachability=local_only`），在 `notes` 标明 `lab_or_host_exposed_primary_surface`（实验/容器隔离下的产品主入口）或 `native_local_surface`（原生本地通信面）；
- 在报告第 9 节补充容器/宿主机暴露说明、调用方与 `ssrf_target_candidate`；
- 如后续发现网关映射，则把网关侧入口升为 `gateway`；
- 真正排除出 CSV 的仅限非产品宿主服务、纯出站依赖与纯前端静态页面；
- 不要把内部网段可达的服务误标为 `local_only`，也不要把回环绑定伪装成 `public`；
- 不要把主进程与辅助进程之间的进程内调用重复计为攻击面。

## 7. 攻击面行式

每行锁定一个**运行时可达入口**，粒度以“能独立归责到入口层”为准：

- 一个运行时组件可以有多行；
- 同一个外部入口由多个内部 bind 支撑时，只登记一个网关入口，不重复列内部 bind；
- 一个功能域可以建立多个入口行；
- 同一入口支撑多个功能时，以入口为主，登记其最显著的业务面，并在能力列表中补充其他功能。
- 同一入口支撑多个功能时，先判断功能域、身份边界、协议语义或后端组件链是否有独立证据；关键维度不同则拆行，轻微路径/方法变体合并进 `notes` 的 representative paths/methods/capabilities。
- `evidence` 列填合法证据 ID加定位摘要，或当前产物相对路径加精确位置；不得写“docker inspect”“nginx.conf”这类无定位泛称。CSV 行级证据键不能填入 FinalSubmission 的 `evidence_ref/evidence_refs`；后者只接受当前 assigned/permitted 证据 ID。
- `code_restorer` 恢复的源码/反编译结果只能给 `api_extractor` 或静态分析作接口线索。本档不得把其中的路由、监听、socket 路径、配置默认值当成当前实例事实；入表仍需本次运行态、网关或配置观测。

固定行式：

```text
surface_id | functional_domain | capability | surface_class | protocol |
entry_method | entry_path_or_symbol | runtime_component |
bind_or_ingress | reachability | auth_boundary | evidence | notes
```

## 8. 覆盖性检查

交付前用以下问题自查：

- 是否每个部署单元都被归入了产品功能域？
- 是否每个网络可达入口都映射到了产品能力？
- 是否存在没有入口但功能说明中存在的功能，且没有被解释为 local_only？
- 是否存在入口典型但无业务归属？
- 是否存在只有架构图而未在运行时验证的面？
- 是否存在功能说明里未提到、但运行时可见且网络可达的面？

只有问题全部闭合，或者剩余差集进入 `open_items`，才可以收敛为 `achieved`。
