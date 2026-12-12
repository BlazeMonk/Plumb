---
title: "服务端取回与内容重写攻击面"
doc_class: "methodology"
owner: "surface_mapper"
must_read: true
source: {kind: "external", ref: "public runtime surface and clientless relay analyses reviewed 2026-10-29; generalized surface-recall rules only", at: "2026-10-29"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S9"}
    - {kind: "stage", match: "eq:S12"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "expert_class", match: "eq:B"}
  prerequisites:
    - "已部署运行态、监听与网关配置可读"
    - "产品存在服务端取回、HTTP/文件/远程桌面代理、HTML/JS/URL 重写、协议桥或内容转换证据"
  stop_conditions:
    - "功能没有可回溯的运行组件或入口 -> open_items，不得凭产品介绍入表"
    - "协议或重写配置在制品内但运行实例未启用 -> 保留 static_only 并写差异"
    - "仅前端脚本操作、没有后端服务消费 -> 排除并写原因"
  neighbor_boundary: "arch_analyst=组件与进程归属 | api_extractor=具体 method/schema | dynamic_prober=请求验证 | auth_auditor=身份控制 | vuln_ssrf=出站可控性 | 本档=功能域与网络可达入口映射"
evidence_required:
  - "capability_and_runtime_component_ref"
  - "external_entry_ref"
  - "source_or_url_selector_ref"
  - "transport_protocol_and_policy_ref"
  - "content_transform_ref"
  - "auth_and_identity_boundary_ref"
validity: {as_of: "2026-10-29", review_by: "2027-04-29", target_range: "任意含服务端取回、重写、协议桥或内容转换能力的授权运行态"}
---

## 正文

### 1. 为什么要单独召回

服务端代理类功能常把内部浏览器、文件系统、身份服务、远程协议和 HTML/JS 改写逻辑放进同一个产品。它不是普通 Web API，也不是简单上传输入。这类映射缺失时，后续专家容易漏掉内存解析、认证边界和协议转换面。

### 2. 分母

产品出现以下能力时必须补齐分母：

- 用户提交远程资源地址后由服务端 GET、POST、file、SMB、FTP 或专用协议客户端取回；
- 网关式访问远程桌面、文件共享、内部应用、数据库或消息系统；
- server-side HTML、CSS、JS、JSON、书签、表单、URL、编码或语言资源重写；
- 文档、图片、压缩包、流媒体或预览转换；
- 内部认证代理、一次性 ticket、session、cookie 注入与 token relay；
- 连接器注册、远程导入、书签/资源管理；
- 内部诊断、健康检查、日志下载或策略探测；
- 静态资源、错误页、语言包或模板中的动态内容拼接。

### 3. 每条入口记录七件事

1. **能力名**：使用产品文档或用户界面术语，不用组件名替代业务功能。
2. **入口层**：外部路径、动作、协议、网关、反代或页面揭示的入口。
3. **运行组件**：真正取回、解析和重写的进程/worker，不以浏览器组件名代替。
4. **来源选择**：URL、route、connector、bookmark、请求体、header、账号字段、租户配置、上传文件或数据库二阶值。
5. **传输策略**：协议、端口、DNS、代理、TLS、TLS 校验策略、重定向链、源 IP 选择、超时、分块、缓存和并发上限。
6. **内容转换**：编码、解析器、重写器、sandbox、数据 URI、内联标签或转义的运行时归属与启用开关。
7. **身份边界**：入站用户、服务身份、内部目标认证、代理注入的凭据、一次性 token 或目标信任边界。

### 4. 遗漏自查

- 说明书是否列出远程资源访问、文件/命令别名、应用发布、书签、内网应用或连接器？
- 网关是否把同一 backend 同时给 admin console、用户 portal 和 diagnostics？
- HTML/JS/URL/cookie 改写是否发生在独立 worker 或插件？
- 内部 bridge 是否用 loopback、agent、message queue 或专用 socket？
- 历史路由、语言包、错误页、登录页或维护页变量是否会进入重写器？
- 目标是本地文件路径还是远程协议？是否支持配置常量、模板变量或导入包？
- 是否有ализиров version 分支、浏览器兼容 rewrite 或旧格式保留功能。
- 内部 DNS、认证、证书、license 或配置服务是否会成为服务端取回目标。

### 4A. 适用性表

为避免 g6 被一句“未发现”糊弄，该表固定落在 `analysis_report.md` 第 4 节 `g6 Capability Applicability`，五列结构如下：

| 能力候选 | 已查看来源 | 当前证据 | 结论 | owner |
|---|---|---|---|---|
| 服务端取回 | 进程/监听/网关/配置/提取配置树 | 命中或 not_observed | `candidate/not_applicable/not_observed` | owner |
| 协议桥 | 网关/监听/入口配置 | 命中或 not_observed | 同上 | owner |
| HTML/JS/URL 重写 | 配置、模板、前后端路由 | 命中或 not_observed | 同上 | owner |
| 内容转换 | 配置、任务、插件、服务名 | 命中或 not_observed | 同上 | owner |
| 条件启用/内部诊断入口 | feature/profile/license/job/健康检查/网关路由 | 命中、未复核或 not_observed | 同上 | owner |

“不适用”必须来自明确的正向证据；只是未检索到时，结论只能是 `not_observed`。表底写本次已检查来源范围和未读/不可读层。

### 5. 输出

逐条落入现有 13 列；`surface_class` 可用 `gateway_proxy`、`protocol_listener`、`file_processing`、`integration_connector` 或既有 12 类中最准确者，不新增值域。本地监听的产品入口以 `reachability=local_only` 保留入表并在第 9 节注明边界；同主机出站候选归 `arch_analyst`，出站控制归 `auth_auditor` / `vuln_ssrf` / `chain_analyst`。本档不判漏洞。
