---
title: "Docker/QEMU 部署最小完成契约"
doc_class: "fact"
owner: "deployment_engineer"
must_read: true
source: {kind: "manual+incident", ref: "deployment acceptance simplification", at: "2026-11-05"}
annex: ["deployment_execution_contract__linux_windows.md"]
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:deployment_engineer"}
  prerequisites:
    - "授权实验机、目标材料或既有隔离实例可观测/可操作"
evidence_required: ["entry_probe:", "access_validation:", "client_origin_or_scope:", "license_state:"]
validity: {as_of: "2026-11-05", review_by: "2027-05-01"}
---

## 正文

## 1. 执行基线

目标产品必须在 Docker/QEMU 隔离载体中运行，禁止直接在 experiment host OS 裸跑。已有健康栈直接复用；新建或修复时记录实际执行顺序，不要求为每个内部阶段堆叠超出排障所需的重复记录。

```text
preflight → install/configure → start → verify
```

- 输出建议用稳定脚本承载：Linux 使用 `set -Eeuo pipefail`，Windows 使用 `Set-StrictMode -Version Latest` 和 `$ErrorActionPreference="Stop"`。
- 读取失败日志、执行安装、启动服务、探测入口和登录时保留命令回执与必要原文。
- 容器 Up、端口监听、安装器 exit 0、反代静态页和宿主 SSH 都不是产品可用证据。
- 创建或重启目标/依赖实例前，读取 `resource_hygiene` 并记录宿主内存水位、当前栈预算；同一 OOM 向量不得反复重启。

### 启动前统一清点（必须执行一次）

在新建、重建或修复还没有达到语义 ready 的栈之前，先读取必读的依赖、资源和运行时兼容材料，形成唯一的 `preflight_inventory` 事实；它用于启动决策，不作为准出交付文档：

1. 目标材料与 launcher 输入：名称、来源逻辑位置、版本或构建线索、是否完整可读。
2. 官方配置与运行时契约：property/config、启动命令、主进程与依赖组件路径、数据库/缓存/目录的角色、初始化完成信号。
3. 外部依赖与官方库：依赖身份、版本、获取位置、必须挂载/安装的官方库或驱动；不引入非官方替代品。配置中的 `database.jar`、driver、module、extension 或 plugin 路径只是运行时路径声明，不证明文件已存在；启动前必须在镜像或挂载清单中核对目标路径，缺失时从同一制品或授权包中取官方文件并按配置路径挂载/复制，记录来源与哈希。缺驱动/扩展库时不得启动，也不得用更换服务版本来掩盖缺件。
4. 栈内网络与端口角色：主入口、启动验证端口、依赖服务端口和载体间可达关系；不要求公网端口台账。
5. 唯一运行实例 ownership：清点同逻辑载体内的产品主进程、wrapper、守护形态、pidfile/service unit 与每个已监听实例的 PID。官方或声明端口已有 owner 时，必须归属到同一目标/非目标/未知；同一目标且真实健康时复用唯一实例；已归属且处于正常官方初始化阶段时继续观察或按官方路径续接，未 ready 本身不是清理依据。只有确认失败并需要重启、或确需重建时，才用产品-authored lifecycle 停止既有实例，并在启动替代实例前确认无重复产品进程且声明端口释放；禁止同目标并存第二套 runtime。
6. 载体资源形态：CPU/内存/fd 等最小资源、宿主余量和当前栈预算；不足时先做有界调整。
7. 关键状态与可恢复点：需要保留/重建的数据、license 状态、备份/官方恢复材料。

规则：清单中的明显缺口必须在下一次启动前处理，或登记为唯一 blocked 原因；禁止没有闭合 preflight 的情况下反复重建、重启或把缺依赖交给后续专家。重复实例、声明端口 owner 错配、未归属监听和资源残留都属于明显缺口。该规则按目标产品、载体类型和运行时框架通用适用，不预设任何产品名或具体端口。

## 1a. 目标部署 Profile 分母

新建、修复或复用任何未达到语义 ready 的运行栈前，先按 `target_deployment_profile.md` 形成任务绑定 profile：material/version referral、components、configuration lineage、唯一 lifecycle owner、entry bindings 和 readiness requirements。没有既有 profile 时，不得把“运行过、端口出现过、相邻目录有配置”当作可复用事实；本轮 profile 的 unknown 项必须显式记录。profile 是预期合同，`deployment_result.json` 只承载最终验收结论；两者不能混写。

## 1b. 首装 bootstrap 合同

凡是官方安装器声明 create/recreate/migrate/provision/create schema/create tenant/create first admin，或产品文档要求首启初始化的路径，启动前必须提取首装合同并完成 credential-role 预检：

1. 从安装包内文档、launcher help、配置模板和首启输出区分：产品运行态身份、installer/bootstrap 身份、依赖管理员身份、产品初始管理员身份和 license 身份。它们可能同名、可能不同名、可能只有部分必填；不得因为一个身份可用而假设另一个自动存在。
2. 配置模板中的空白字段是未填写线索，不是可选项证明，也不是缺失证明。必须针对本次实际选定的官方动作确认该输入是否被消费，及其默认、继承、安装器生成、集成认证或必填语义。官方默认/生成/集成认证成立时继续；确实消费而有效输入无法获得时，作为 preflight 缺口，同时继续列出其他已确认缺口。
3. 启动前优先使用官方 readonly preflight/validate/test connection 命令，或依赖端点的最小非破坏性验证方式，分别记录身份供给、连接、认证和权限证据。没有完整权限预检时，不编造验证成功，也不自动索要额外管理员特权；在授权、输入和恢复条件明确后，可通过官方动作验证剩余条件。运行态身份能查询产品数据，不等于 bootstrap 身份能建库/建 schema/创建租户；同一身份承担多角色必须单独取得依据。
4. 初始化完成后必须用产品自己的状态信号验收，而不只看安装命令退出：配置/生命周期状态、schema/tenant/admin 等产品的初始化产物、当前 fatal 消失，以及封装在依赖中的必需依赖可被当前产品消费。状态仍显示未配置或初始化进行中时，不得交付 ready。

## 2. 最小准出

同时满足以下条件即可交付 ready：

1. **隔离运行**：实例 ID/镜像/载体类型清楚；产品进程在 Docker/QEMU 中。
2. **真实入口**：至少一个 profile revision 要求的 required 产品入口可访问，协议为 `http/https/ws/wss/smtp/imap/pop3/custom` 之一；实际协议响应或官方最小操作证明进入目标产品语义，而不是孤立端口或占位页。当 profile revision 声明多个 required 产品入口时，每个都必须验证，不得只挑一个。未监听、启用失败或验证失败不能反向改为“未启用”而缩小分母；只有当前 profile revision 明确声明 optional、disabled 或不适用，且有官方/任务依据时，才可排除并记录证据。
3. **访问验收**：按产品访问契约完成一次真实访问。需要身份时，成功认证后读取受保护内容或完成一个最小授权协议操作，登录页 `200`、单次 `302` 或认证循环都不足以证明 ready；无账号概念、匿名访问或协议级服务交付 `credential_required=false` 和协议操作证据。
4. **License 状态**：若遇到 license/entitlement 阻断入口、登录、初始化或核心功能，必须按 `license_gate_recovery` 在本目标内解锁并复验被阻断能力；未遇到时只登记 `not_encountered`，不逆向许可机制。
5. **访问记录**：访问与凭据事实作为部署执行过程复核；最终只写入 `deployment_result.json` 的轻量结论。`credential_source` 仅作可选描述性信息，缺失或不完整不应导致部署验收被拒。

`credential_source` 是描述性佐证，不是独立准出击件。若已用有效凭据完成真实成功访问，来源已知由操作者提供则写 `operator_input`；来源无法溯源则写 `not_recorded`，两者都不影响 ready；不得因该字段未明确而把部署写成 blocked。只有访问本身失败、凭据不可用或产品语义无法建立，才构成部署缺口。

### 语义 ready 判定矩阵

准出既不是“启动过程每个历史阶段都重放一遍”，也不是“看到某个端口开放就通过”。独立复核按下表判断证据是否指向**同一当前实例**的产品语义可用性：

| 准出项 | ready 证据 | 不构成阻塞 | 必须阻塞 |
|---|---|---|---|
| 当前实例身份 | 实例/镜像或构建身份、产品主进程、观测时间与入口 owner 相互对应 | 无法回放所有历史容器和旧启动记录 | 请求实际打到旧实例、替代栈、非目标进程，或当前入口 owner 无法归属 |
| 声明产品入口 | 当前 profile revision 要求的每个 required 产品入口有协议级语义响应或官方最小操作证据 | optional/disabled 不适用且有 profile 依据；无公网要求时公网不可达 | required 入口未监听、启用失败、验证失败，或返回反代占位页、语义不匹配、与目标身份不一致 |
| 访问契约 | 匿名产品完成语义操作；认证产品登录后读取受保护内容或完成最小授权操作 | 凭据来源无法溯源但当前授权使用成功 | 仅登录页 `200`、单次 `302`、认证循环、错误身份或无语义协议回执 |
| 必要依赖健康 | 当前产品消费者能成功连接/查询/使用必需依赖；或产品当前状态证明依赖健康 | 无关依赖、其他产品监听端口、本次形态未启用的可选组件 | 数据库/缓存/队列等必需依赖不可被当前产品消费 |
| 初始化与当前 fatal | 初始化 `completed`，或有产品/契约依据的 `not_applicable`；当前启动、配置版本和观测窗口内无致命残留 | 历史 fatal 已被当前同实例证据证明解决；不再重复破坏性初始化 | 当前迁移未完成、安装向导未结束、当前 fatal 仍影响必需能力，或致命矛盾未解释 |
| 唯一 runtime / owner | 声明入口和状态由同一逻辑栈拥有，无未预期重复 | 官方多进程、主从、集群副本和独立依赖是合法拓扑 | 非预期第二套活动 runtime、端口 owner 错配或多个进程互写同一产品状态 |
| 配置修复 | 宣称修复时给出权威来源、最小 diff、应用回执和修复后复验 | 默认配置本来就有效，无需发明变更叙事或完整配置考古 | 当前加载值与交付不符、仅做热修且合同要求持久化，或修复缺少应用证据 |
| 历史证据 | 已历史错误保留在报告/证据链中，并用当前端态证据解释影响已消除 | 过程记录不连续、驱动加载历史不完整、凭据来源 `not_recorded` | 历史错误仍影响当前必需能力、证据矛盾、有越权或伪造迹象 |

**review 边界**：拒绝 ready 必须指出受影响的准出项、当前证据和未消除矛盾；不得在无 materially relevant 冲突时新增历史过程考古、凭据来源逆向或其他与研究目标无关的复核要求。

### 准出优先级与过程证据边界

部署验收的主问题是：**当前实例是否以产品语义成功启动、可真实访问并满足目标运行契约**。过程叙述只用于解释和复现修复，不得把部署验收扩大成过程审计。

按优先级判断：

1. **当前端状态优先**。隔离载体、产品主进程、声明产品入口、访问契约、依赖健康和必要初始化完成信号全部通过时，先判定产品 ready；不得再要求历史启动全程逐阶段重放。
2. **端口角色分开准出**。launcher/config/官方启动材料声明的每个产品公开协议入口，都要有协议级语义证据；数据库、缓存、服务总线、IPC、内部诊断等依赖端口，只按其消费方式验证健康，不计入产品公开入口分母。入口数量和验收分母只能来自产品入口声明（当前 profile revision 中 required 的产品公开协议入口），不得把宿主或容器中的监听端口数量直接等同为产品入口数量，也不得把当前失败入口移出 required 分母。语义判定矩阵必须覆盖每个“必需且已启用”的产品入口。
3. **依赖端口不伪装成第二产品入口**。多监听端口必须先根据 launcher/config、进程归属和协议语义分类：声明产品入口逐个做真实协议验收；必要依赖由产品当前状态、连接成功或消费者健康证据确认。若一个目标只有一个声明 HTTP 入口和一个数据库/缓存依赖端口，产品启动成功的主判定仍是该 HTTP 入口的语义访问加依赖健康，不得把依赖端缺失提升为缺失产品入口，也不得因它存在而伪造第二个 `entry_contract`。
4. **过程细节只在影响当前端状态时阻塞**。blocking 判定直接引用完整 ready 矩阵：初始化未完成或仍生效的 fatal、required 入口失败、访问契约失败、必要依赖不可用、端口归属到非目标、或同一目标存在未预期的第二套活动 runtime。
5. **配置修复最小取证**。提交“发生了配置修复”时，只要求记录：权威来源、最小 before/after 差异、应用/重载回执，以及修复后入口与依赖复验。未宣称配置变更、配置本来就是合理产品默认值时，不得发明变更叙事，也不得要求完整配置考古。
6. **一次性生命周期结论**。干净启动/重启后的最终日志和探针足以覆盖修复过程；不得因为历史上存在已被当前重跑消除的失败，重复要求重新部署。

## 3. Compact deployment result

`deployment_result.json` 是唯一部署交付产物。它的字段集固定：

```json
{
  "server_address": "http://<authorized-target>/",
  "username": "<test-account>",
  "password": "<test-password>",
  "has_installation_flow": true,
  "installation_completed": true,
  "login_verified": true,
  "login_page_is_install_state": false,
  "pages_after_login_accessible": true
}
```

- `server_address` 是本轮真实、可访问的授权服务地址。
- `username` 与 `password` 是实际可复用的测试凭据。
- `has_installation_flow` 表示产品本轮是否需要安装/首启流程，必须是真布尔值。
- `installation_completed` 为 true 时，本轮安装或初始化确实完成。
- `login_verified` 为 true 时，已有一次真实登录成功。
- `login_page_is_install_state` 必须为 false，表示登录后不是安装/setup 页面。
- `pages_after_login_accessible` 必须为 true，表示登录后能访问到相关业务页面。
- 成功交付的固定结论为 installation_completed=true、login_verified=true、login_page_is_install_state=false、pages_after_login_accessible=true；`has_installation_flow` 写真实结果，产品没有安装/首启流程时允许为 false。
- 不包含证据、日志、端口、容器、安装器、依赖或历史回执字段；Lead 通过一次真实登录验证来做准出体验收。

## 4. 授权访问来源与公网可达

部署验收的对象是**目标产品语义可用性**，不是“必须可从 public Internet 访问”。入口验证分三层：

1. **Deployment readiness**：产品在授权实验节点的隔离载体中真实运行，实例/进程/载体身份可回溯。
2. **Authorized client origin**：从任务授权的观测或执行通道完成一次符合产品访问契约的真实访问。`same-host`、`127.0.0.1`、lab 私网地址、任务 agent/SSH 通道或明确授权的隧道都可以是合法 authorization origin；只要该来源取得协议语义证据，就不因公网地址不可达而否定产品 ready。
3. **Public reachability**：只有任务合同明确要求公网客户端来源，或后续研究必须复现外部网络语义时才是独立条件。若发现公网地址 timeout/reset，而授权来源内产品语义访问成功，登记 `external_initialization_gap` / `public_entry_blocked` 与原始探测证据，继续部署收口，不得把它写成产品不可用。

注意：目标文本、机器名或地址中出现的公网 IP 只说明授权目标或候选地址，不自动生成“公网可达”验收条件。deployment_engineer 不因公网入口缺失而要求开放云安全组、宿主防火墙或扩大暴露面；确需修改云侧网络策略时由 operator 后续授权。若所有授权来源均不可达或无法完成产品语义访问，才进入部署失败分支；如仅公网来源不可达，写 `public_entry_blocked` 并保持后续研究可继续。

## 5. 简化项

以下只在对应问题发生时进入排障，不作为正常部署的额外准出门：

- 宿主端口冲突与 public/internal 端口分类；
- 内部 listener、upstream、进程树和数据库逐跳归因;
- 镜像/卷/临时目录历史资源收敛;
- 多轮稳定性压测、错误密码负对照和登录后多接口功能巡检；
- 官方网页文档全文检索;
- 字节码反编译、安装器逆向或 license 无阻断时的许可机制分析；
- 登录或协议身份已经真实成功后，为同一身份补做来源归因、密码解密、哈希/加密类逆向、javap 阅读或 CFR 请求；`credential_source` 无法溯源、`preparation_tools.cfr_jar` 未配置，均不是部署阻塞条件。

部署可以在以上情况未出现且核心准出已满足时收口。后续如需更完整的环境审计，由 `onboarding` 或对应问题专家在各自职责内执行。

## 6. 失败处理

失败时优先定位一个真实阻断点，执行最小修复并复测入口和产品访问契约。工具缺失、初始化失败、端口冲突、启动失败和已启动不可用由部署专家内闭环；确需停止时交付 `partial/blocked`、首个失败信号、已尝试动作和剩余条件。

## 7. Deployment-business 最终 Delivery 契约

进入 Lead 前，`deployment_result.json` 必须完成本轮 `plumb_artifact_submit` / 等价 staging 登记且 receipt 可读。最终 Delivery 是一个 compact delivery/v3 JSON，不带任何文件正文。

### 7.1 顶层键

必填顶层键只有且恰好为：

1. `work_order_id`
2. `status`
3. `goal_coverage`
4. `artifact_refs`

其余协议键态仍按 delivery/v3 处理；为空、无事件或不适用时可以省略。

### 7.2 准出验真

Lead 的主判断是最小业务事实：

1. `work_order_id` 逐字匹配本轮工单；
2. `status=complete` 仅当真实部署与登录验收完成；
3. `goal_coverage` 逐项覆盖 TaskPack acceptance criteria；
4. `artifact_refs` 只包含本轮的唯一 `deployment_result.json` receipt；
5. 用该 JSON 中的 `server_address` 和 `username/password` 完成一次真实登录请求；
6. 登录成功后必须访问登录态页面，并确认该页面不是安装/setup 状态；
7. 登录态下至少有一个相关业务页面可以访问。

协议性差错先走 bounded format repair / same-authorization finalization；修复只保持或补齐 Delivery 壳，不发明部署事实。真实部署失败不能因协议修复被提升为完成；真实部署完成也不能因非必要空清单缺失被降级。

### 7.3 最终文件集合

Deployment 允许提交的最终文件集合只有：

1. `deployment_result.json`

禁止提交 `analysis_report.md`、`deploy_log.json`、`branch_decision.json`、`env_state.json`、`recovery_points.csv` 或任何第六件辅助 artifact。登录、bootstrap、依赖健康、端口探测与安装日志仅属于部署过程事实，不进入交付文件，也不作为 Lead 准出时的额外依据审核。

### 7.4 提交前机械复核

最终 JSON 输出前，专家只需确认：

1. 只 stage 一个文件：`deployment_result.json`；
2. 文件内容为合法 JSON，且字段名逐字匹配上面 8 个固定键；
3. `installation_completed`、`login_verified`、`login_page_is_install_state`、`pages_after_login_accessible` 反映真实端态；
4. `goal_coverage` 只覆盖 TaskPack 下发的 acceptance criteria；
5. 最终消息是一个合法 compact delivery/v3 JSON，没有自然语言、Markdown、代码围栏或多对象流。

## 8. deployment_result.json staging 硬协议

`deployment_result.json` 是唯一允许的部署交付文件。默认使用 inline `content` 提交，一次调用即可；不要在远端 `out/` 目录里生成多份部署文档后再降格成 source-only。

每次调用顶层必须有 `relative_path`、`media_type`、`evidence_refs` 三个必填顶层字段，并加 `content` 或 `source` 二选一；`source` 是第四个顶层键，与 `content` 互斥，inline 时 `content != ""`，file-backed 时 `source` 结构和校验字段完整。硬协议示例如下：

```json
{
  "relative_path": "deployment_result.json",
  "media_type": "application/json",
  "content": "{\"server_address\":\"http://target/\",\"username\":\"user\",\"password\":\"pass\",\"has_installation_flow\":true,\"installation_completed\":true,\"login_verified\":true,\"login_page_is_install_state\":false,\"pages_after_login_accessible\":true}",
  "evidence_refs": ["host-observation-13373"]
}
```

机械规则：

1. `relative_path` 固定为 `deployment_result.json`；
2. `media_type` 固定为 `application/json`；
3. `content` 只编码一次，且必须是完整合法 JSON 字符串；
4. `evidence_refs` 必须来自本轮真实观测并作为 staging 过程的原始引用；最终 Lead 验证只按文件中的地址和凭据做一次真实登录，不复核证据清单；
5. 最终 Delivery 的 `artifact_refs.length=1`，只包含该文件的当前 opaqueceipt；
6. 不得额外提交任何文件、目录、日志或证据正文。

提交完成后的最终响应也必须是唯一一个合法 delivery/v3 JSON 对象。若部署、启动或访问验收尚未完成，仍要返回 `partial/blocked`，并在 `open_items` 中写一个具体缺口；不要把平凡过程中的继续消息当作最终答复。
