---
title: "运行时攻击面梳理误判库"
doc_class: "pitfall"
owner: "surface_mapper"
must_read: true
source: {kind: "manual", ref: "surface_mapper 运行时梳理 2026-10-26", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S9"}
    - {kind: "stage", match: "eq:S12"}
  contrast_ref: "experts/surface_mapper/techniques/applicability_matrix"
  misjudge_signals:
    - "只有端口/URI，没有运行时组件"
    - "把本地监听直接当外部攻击面"
    - "把网关、反代、内部服务混成同一行"
    - "把产品功能仅写成技术组件名"
    - "把 127.0.0.1 的服务直接丢弃而不解释暴露路径"
    - "只保留Web，漏掉消息队列、文件处理、插件、升级或管理协议"
    - "把产品运行的“内部服务”直接排除而不标注 internal"
    - "只登记前端页面，却没有任何后端能力归属"
    - "把产品能力写成了漏洞或风险"
---

## 正文

## 目标

这组误判不是用来筛选漏洞，而是用来阻止聚合成的攻击面报告从**功能面**漂移成**端口清单**或**静态组件清单**。

## 1. 常见误判

| 误判 | 信号 | 正确做法 |
|---|---|---|
| 只列端口，不归功能 | 报告只有 `port`、`protocol`、`bind` | 每条都补功能域、所属运行时组件、身份边界和网关映射 |
| 把 `127.0.0.1` 产品主入口踢出清单 | 见到回环监听或 Docker 宿主机回环映射就排除出 `surface_inventory.csv` | 目标产品的 `127.0.0.1`/Unix socket 入口必须保留入 CSV（`reachability=local_only`），并在 `notes` 与第 9 节区分“实验/容器隔离主面”与“原生本地面” |
| 把 `127.0.0.1` 一律当公网外部 | 只看端口存活就把回环标成 `public` | 如实写 `bind_or_ingress` 与 `reachability=local_only`，说明容器/宿主机暴露形态与产品原生配置（如 `localhost.only=false`），不得伪装成公网入口 |
| 只画内部网络 | 服务标记 `internal` 却被删掉 | 标为 `internal`，并保留在 `surface_inventory.csv` 中，不与非产品排除项混写 |
| 只按组件名聚合 | 例如只写「服务」「网关」「中间件」 | 必须落到产品自身业务术语，例如邮件病毒检查、文件解析、策略下发等 |
| 只关心管理后台 | 把管理后台即当作攻击面 | 也必须覆盖核心业务、用户交互、数据流转、协议面、插件面 |
| 忽略网关映射 | 外部访问路径与内部服务被写成一行 | 外部入口、网关、后端服务分开记录，再映射关系 |
| 忽略身份边界 | 只写开放端口或监听，不写是否需要登录 | 补充 `auth_boundary`,并区分公开、登录、服务通信、管理通信 |
| 忽略数据面 | 只列进程，不列 DB/缓存/消息/存储/上传链路 | 把网络可达的数据面纳入，若不可达才进入排除区 |
| 忽略非 Web 入口 | 只有 HTTP/HTTPS | 补 gRPC、WebSocket、MQTT、自定义二进制协议、CLI、插件、升级接口 |
| 排除纯前端就等于丢掉整个前后端链路 | 前端与后端被一刀切 | 前端未触达后端能力时标 纯前端-only；一旦有后端功能，必须归入对应功能域 |
| 把产品能力写成漏洞 | 例如把附件病毒检查写成漏洞 | 保留功能能力本身，不要下漏洞结论 |
| 只看静态文档 | 报告里缺少运行时证据 | 每个入表行需要运行时组件/进程/监听/网关证据 |
| 缺架构就整体 blocked 或强置 partial | `architecture_map.md` 未验收时拒绝准出或把顶层状态写成 `partial` 触发内核打回 | 运行态闭包可读时必须交付完整两件产物并报 `complete`；架构缺失只在 Limitations/open_items 记为语义归属缺口 |
| 把公开漏洞当证据 | 用 CVE/公开分析直接填可达性或身份边界 | 公开材料只进 Priority Hypotheses；入表行必须引用本次运行态证据 |
| 公开假设满足证据 gate | 把公开 CVE/版本映射成当前实例入口、配置或排除事实 | 公开材料只能形成 Priority Hypotheses，不满足 g4/gz；`evidence_refs` 仅放本次已观测到的合法证据，否则为空 |
| material dependency 伪造证据 | `evidence_refs` 填未 assigned 的观察或猜测文本 | 没有合法原始观察时写 `[]`；有则只填 assigned/permitted 原始 ID |
| 混用 goal/exit gate 字段 | `goal_coverage` 写 `evidence_refs` 或 `exit_gate_coverage` 写 `evidence_ref` | goal 固定 `evidence_ref`；exit/material 固定 `evidence_refs` |
| 审核人改用自定义 schema | 独立准出审查返回 `verification`、`exit_gates_passed`、`notes` 等字段，导致实质合格交付被 format blocked | 审核也必须返回统一 FinalSubmission；逐 criterion/gate 使用 `goal_coverage` 和 `exit_gate_coverage` |
| 手写证据 ID 造成 typo | 把 `host-observation` 写成相近但不存在的字符串，触发无谓 format repair | 引用 ID 必须从输入索引/回执复制，提交前逐项校验存在且已 assigned |
| 把采集失败当零命中或成功 | `ss/find/netstat` 报错、无权限或被拒绝后仍写“已观察/已排除” | 原样登记采集失败；相关候选写 `not_observed` + open_item，不虚构存在或不存在 |
| 把常见默认路径当运行态事实 | 用标准软件常识或默认配置猜 Unix socket、插件路径、配置文件名 | 只有正向原始观测命中才可写入；否则只作补证候选 |
| 引用历史/未 assigned 证据 | 报告沿用旧会话观察 ID 或其他任务产物 | 只引用当前 assigned/permitted 输入；历史材料需先形成合法输入或列为 non-evidence |
| 把未命中写成不存在 | 只搜过部分配置就断言无代理/协议桥/重写能力 | 写“在已采集范围内未观察到”，或给 g6 适用性表；未闭合范围进入 open_items |
| 混用行级证据与 FinalSubmission 证据 | CSV `evidence` 写泛化命令名，FinalSubmission 又用产物路径冒充 evidence ID | CSV 用行级定位键；FinalSubmission 只用合法证据 ID，两者不互换字段语义 |

## 2. 容易漂移的地方

- **功能域与漏洞**：本专家只负责“入口暴露在哪里”，不负责“是否可利用”。可利用性归后续专家。
- **架构图与攻击面**：架构图描述结构，本报告描述结构上**可被网络触达的入口**。两者不要混成一个字段。
- **接口与攻击面**：接口清单是入口素材，但攻击面必须补功能域、身份边界和运行时归属。
- **`local_only` 与 `internal`**：目标产品的 `local_only` 与 `internal` 入口**全部保留进入 `surface_inventory.csv`**，仅在 `reachability`、`notes` 与第 9 节清晰区分当前绑定与产品暴露性质；只有非产品宿主服务、纯出站依赖和纯前端静态面才排除出 CSV。
- **技术栈与产品能力**：技术栈是证据，不是攻击面名称。

## 3. 交付前自查

- 每个 `surface_id` 是否都能回到一个真实功能域；
- 是否存在只有端口没有能力的行；
- 是否存在只在本地运行却未解释的入口；
- 是否存在只在架构图里出现却未被运行时验证的面；
- 是否存在运行时可见却未进入清单入口；
- 每个 `local_only` 产品入口是否已保留在 `surface_inventory.csv` 并在第 9 节区分实验隔离主面与原生本地面；
- 每个缺失或冲突是否进入 `open_items`。

## 4. Pipeline 稳定性自查

- 架构缺失不是流程阻塞；运行态可读时必须先产出环境攻击面。
- intel/公开情报缺失也不是流程阻塞；只降低优先级假设质量。
- 需要等待上游时，`material_dependencies` 中的证据必须可引用，否则写 `[]`。
- `goal_coverage` 用 `evidence_ref`；`exit_gate_coverage`、`material_dependencies`、artifacts 用 `evidence_refs`。
- 交付的 `analysis_report.md` 与 `surface_inventory.csv` 不得因等待语义文档而缺席；语义缺口保留在 `open_items`。
- 交付前做一次原文对账：报告中每个“已观察/已排除”结论必须能在 assigned 原始观测中找到对应结果；采集失败项不得改写为确定存在或不存在。
- 检查报告中的 ID、端口号、数字与路径是否有明显笔误；`host-observation`、`surface_inventory.csv`、required path 等固定字符串逐字校验。


## 5. 攻击面完整性交付 QC（启发式）

以下清单只用于交付前对账，不要求固定命令、固定顺序或将召回候选逐项转成必须存在的入口。

1. 闭包层：部署单元/身份、进程与辅助任务、监听 bind、网关/端口发布/反代、配置/功能开关来源逐层标记 `observed | not_observed`；不得有 silent gap。
2. 分母归宿：每个已识别部署单元或产品监听组件均已进入 `surface_inventory.csv`（含 `local_only`）；仅非产品宿主服务、纯出站依赖、纯前端面归第 9 节非产品排除，采集失败项归 `open_items`。
3. 可达性证据：每个 CSV 行在本会话观察视角下有 bind/ingress/容器映射、组件归属和合法行级证据；无“仅端口、仅组件名、仅公开材料”入表。
4. 本地监听与容器边界真实性：第 9 节每条记录都有正向观测，且清晰区分实验隔离主入口、原生本地面与非产品排除项；Unix socket、内部桥、反代配置采集失败保持 `not_observed`。
5. 代理/转换适用性：g6 五类候选至少有来源、当前证据、`candidate | not_applicable | not_observed` 结论和 owner。
6. 功能域对齐：第 6 节矩阵、CSV `functional_domain`、第 4/8 节能力和 `runtime_only/unmapped_capability` 标记一致。
7. 公开情报隔离：Priority Hypotheses 不产生 CSV 行；未观测到对应面时 `evidence_refs=[]`。
8. 观察窗口：条件启用、延迟监听或 job/sidecar 触发未复核时进入 `open_items`，不得写成“不存在”或强制阻塞。
9. 合同与机械一致性：`goal_coverage.evidence_ref` 单数、exit/material `evidence_refs` 复数、CSV 13 列、evidence ID 均来自当前索引/回执。
10. 报告事实回溯：每个“已观察/已排除”结论可回到 assigned 原始观测；每个“未观察”写明采集范围。
