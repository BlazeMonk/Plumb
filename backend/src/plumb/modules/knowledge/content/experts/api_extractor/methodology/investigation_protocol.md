---
title: "全量网络接口清点与输出口径"
doc_class: "methodology"
owner: "api_extractor"
must_read: true
source: {kind: "manual", ref: "operator ruling 2026-11-28: extract product control-plane interfaces first; local-only non-HTTP/WS support transports are out-of-scope unless already evidenced", at: "2026-11-28"}
annex: ["investigation_protocol__source_excerpts.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S9"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
  neighbor_boundary: "extractor/code_restorer=代码输入 | arch_analyst=架构 | surface_mapper=面格与认证标注 | E 类=候选判定 | kernel=派单终态 | 禁止本档=发请求或门终判"
  prerequisites:
    - "extractor 已交完整业务代码与部署产物；code_restorer 已交 source_text 或可用的 bytecode_disassembly"
    - "源码、配置、反编译产物、启动装配可读"
    - "网关与反代入口清单可得"
  stop_conditions:
    - "metadata 或还原产物完全缺失 -> partial，不凑无源清单；JVM 单 class 字节码可支撑接口枚举，局部语义缺口仍需 open_items"
    - "操作及注册已证实但 bind 未知 -> 保留接口并登记属性缺口；注册关系未证实才保留候选"
    - "有产品 handler/action/topic 语义的非标协议无法识别协议族 -> custom，并给源入口证据"
    - "control-plane HTTP/WS 族入口只监听本地且无外层入口 -> 仍进资产表，并用 bind_scope/ingress_or_gateway 标注 local-only 前置"
    - "本地-only、非 HTTP/WS 的支撑 transport 无已读产品 handler/action/schema 语义且无外部映射 -> local_support_transport_out_of_scope，不进入接口分母，不创建 ledger，不发起额外分类命令，不阻塞基线"
    - "预算触顶 -> partial + stop_reason"
evidence_required:
  - "source_code_ref"
  - "routing_or_bind_ref"
  - "network_exposure_ref"
  - "protocol_family"
  - "out-{session_id}/network_interfaces.csv"
  - "out-{session_id}/analysis_report.md"
validity: {as_of: "2026-11-28", review_by: "2027-02-28", target_range: "已完成反编译的完整业务后端与配置输出"}
---

## 概述

清点对象是**产品控制接口**，不是后端所有函数，也不是宿主或运行时的全部 transport 支撑面。目标是把 HTTP、WSS、gRPC、消息队列、自定义二进制、RPC、REST 中有产品 handler/action/topic/schema 语义的入口收齐；control-plane 的本地-only、loopback、same-host、internal-only 或无网关映射入口也必须进入接口分母，只在 `bind_scope`、`ingress_or_gateway`、`auth_boundary`、`notes` 中标注真实前置条件，不因“只包内可达”而被删除。本地-only、非 HTTP/WS 且未在已读材料中证明产品语义/外部映射的支撑通道属于 `local_support_transport_out_of_scope`，不是本专家的主动分母。

## 下一跳

- [applicability_matrix.md](../techniques/applicability_matrix.md) —— 各协议族的提取手法。
- JVM 输入链：容器精确 `archive_extract` -> 单 class `javap` -> `bytecode_disassembly`；该输出不是 source_text。
- [known_misjudgments.md](../pitfalls/known_misjudgments.md) —— 交付前自查。

## 正文

`[K]` ＝ kernel/wrapper 才有权：派单与输入装配、门禁判定、rework 与终态、冲突台账标记。
`[本]` ＝ api_extractor：只读代码、配置、反编译产物与网关信息，不执行代码、不发请求。

框架优先：先从依赖、imports、配置、DI/server 装配识别所有可路由 framework/runtime，再收集其全部公开路由注册机制，最后按协议分族做三源交叉；本规则适用于所有任务。

### 1. 协议族与分母

必须逐族覆盖：

```text
http, https, ws, wss, grpc, graphql, soap, xmlrpc,
jsonrpc, mqtt, amqp, binary, custom
```

每一行必须选择一个协议族。非标协议不猜测型别，用 `custom` 或 `binary`，并给入口证据。

### 1.1 四源合一与执行环境只读取证边界

接口提取严禁只看反编译源码目录。开始提取前必须把四类来源统一纳入分母：

1. **执行环境只读真值（不发目标请求、不改服务）**：若目标已在授权实验机部署运行，优先用 2–3 分钟只读采集：① 真实运行的服务进程与启动命令行；② 监听端口与进程归属（建立“端口 → 进程”入口分母）；③ 运行容器或部署目录中**启动期渲染后的生效配置**（反代/网关路由、Web/RPC 服务配置、context path、端口与已激活模块/插件清单；严禁 dump 凭据或完整 Env）。
2. **部署包全量配置与契约**：一次性扫全原始部署包中的全部配置、路由描述符、网关规则与标准契约（XML/YAML/JSON/CONF/CFG/PROPERTIES/WSDL/OpenAPI/Proto/GraphQL/IDL）。
3. **已还原业务源码**：结合生效配置与挂载前缀，按机制批量展开全部操作。
4. **未还原一方载体的轻量接口元数据**：对存在于部署包/运行环境但未还原成完整源码的一方业务包/二进制，直接在私有 `work/` 只读读取其内嵌描述符、契约、编译注解/签名表或导出符号/路由表，不因缺少方法体源码而整块放弃或频繁发起单文件 `plumb_prerequisite_request`。

#### 1.2 control-plane 与本地 transport 分层

接口提取的主义务是 control-plane 基线。候选发现时必须先判断它是否承载产品 handler/action/topic 语义：

| 层次 | 判断 | 输出与收口策略 |
|---|---|---|
| control-plane | 有 HTTP/WS 族路由、RPC action、SOAP operation、消息 topic、GraphQL schema 或其他可指向产品业务/管理 handler 的注册证据 | 写入实验机 30 行分片 CSV（`out-{session_id}/interfaces/interfaces_0001.csv ...`）；未知 bind/TLS/auth 填 `unknown`，不删已证实操作 |
| local support transport | Unix socket、IPC、cluster/grid、内部 custom TCP/UDP、AMQP/MQTT listener 等支撑通道，且已读证据没有产品 action/topic/schema 语义或外部映射 | 直接 `local_support_transport_out_of_scope` 排除，不创建 ledger，不发起额外分类命令或协议逆向 |

本地支撑面执行零额外探索：只在普通路由与执行环境配置提取已经读到的证据上判定。若证据没有产品 action/topic/schema 语义且没有网关/service mesh 映射，就立即按 `local_support_transport_out_of_scope` 排除，不创建 ledger，不发起额外分类命令、解包逆向或 runtime prerequisite gap。

### 2. 输出目录（O(1) 单指针 + 30 行分片 CSV）

控制面唯一准出交付文件（inline JSON 提交，约 400 字节）：

```text
out-{session_id}/interface_location.json
```

具体接口存放在实验机 `out-{session_id}/interfaces/` 下，按每 30 条接口拆分为 `interfaces_0001.csv`、`interfaces_0002.csv`…（含可选本地速查 `index.csv`，不提交给 Lead），由 `scripts/shard_and_verify_interfaces.py` 生成并校验。`local_transport_ledger.csv` 不再是必需产物。

CSV 固定 10 列：

```csv
interface_id,product_component,protocol,listen_or_entry_path,bind_scope,ingress_or_gateway,auth_boundary,evidence_ref,source_path,notes
```

交付口径：**本轮提取与分片完成后，顶层 `Delivery.status` 必须写 `complete`**；`interface_location.json.coverage_state` 仅由控制面路由枚举完整性决定（纯 bind/TLS/auth 属性未知不标 `partial`）。（历史五件套 `network_interfaces.csv` / `route_registry.json` / `analysis_report.md` 仅作历史归档兼容。）

### 3. 绑定与可达性登记

这些都是**前置条件**，仍必须进资产表，只是在 `bind_scope`、`ingress_or_gateway`、`auth_boundary` 和 `notes` 中如实分类，不得从静态审计分母删除：

- 监听 `127.0.0.1`
- 监听 `::1`
- 监听 `localhost`
- 容器内部直连
- 只注明 `internal` 且无网关映射

这些如果承载 control-plane 接口，必须在接口分母中保留。以下情形在已读材料未显示产品语义或外部映射时默认 `out_of_scope`，不为它们建立台账或执行协议逆向：

- Unix domain socket 或进程内 IPC
- cluster / in-memory grid / 协调服务的内部传输端口
- AMQP/MQTT broker 或 listener
- 无产品 handler/action/topic 证据的本地 custom/binary 端口

如果这些服务被反代、网关、服务网格、edge proxy 映射到外部，则记录网关侧入口并保留内部 backing bind 关联，不能因共享 handler 丢失独立入口。

### 4. 报告结构

`analysis_report.md` 固定七节：

1. 产品与输入覆盖
2. 接口分母与三源交叉
3. 协议族分布
4. 绑定与可达性统计
5. 标准 / 非标接口清单摘要
6. 本地-only 前置与范围边界
7. 复核与交付

### 5. 证据与命令流防腐

- 协议族覆盖不等于全库 raw 字符串扫描。全集分母优先来自编译后的注册表、路由/配置清单、container/成员清单和 `code_restorer` 产物。
- 禁止 `tar -xOf`、`unzip -p`、`jar xf` 后直接连 `grep -a` 扫描未限定成员。安全顺序是：**列清单 -> 选择有限文本成员 -> 单成员提取 -> 定向 grep/ast/反编译证据 -> 只输出短证据**。
- 扫描输出可写成本地进度/候选文件，模型上下文只接收统计值、文件名、行号和短摘录；候选文件路径不能替代逐行 bind/入口证据。
- 遇到二进制命中、不可解码文件或无法限定分母时，登记 `open_items`，继续下一协议族，不得把原始命中内容继续推入上下文。
- 所有探索性 lab 命令必须遵守输出预算：预计超过 200 行或 8 KiB 的输出不得直接 stdout；先写入本会话 work/out 文件，再回传 `wc -l`、字节数、最多 20 行短样本和文件路径。禁止对整棵 `src/config` 直接流式 `find` 或无限定递归 `grep`。
- 需要建立候选分母时，先用受限谓词写文件（例如有限后缀、已知启动/装配目录或特定 manifest），再统计和抽样。候选文件不是接口证据，逐行接口必须回到源码/配置/运行态的短证据。
- Recursive search 的文件集、匹配状态和摘录上限必须在报告或命令里可见；若一次需输出超过 100 行，说明分母权限应继续拆分为 bundle、注册表、端口、协议族或配置组，不能把 IO 压力转给 runner 回执。

### 6. 覆盖与收口

- 输入必须来自完整业务代码，且已由 `extractor` / `code_restorer` 完成。
- 单个字符串命中不算行；操作存在与注册关系需证据支持。交叉检查后端、启动/配置、契约/网关的不同事实，不强制每条操作都获得三份重复材料。地址或认证未知是属性缺口，不抹除已证实的操作。
- 报告只做汇总，**不重复整张 CSV**。
- control-plane 路由或接口缺口未闭合即 `partial`。
- `local_support_transport_out_of_scope` 表示该支撑通道不进入本轮 control-plane 路由枚举分母；不得因其存在将基线置为 `partial`，不得写入 `runtime_prerequisite_gaps`，也不得自行派发深度协议验证。可选 legacy ledger 只是备注，不是验收必需件。
