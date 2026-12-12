---
title: "运行时攻击面梳理规程"
doc_class: "methodology"
owner: "surface_mapper"
must_read: true
source: {kind: "manual", ref: "运行时攻击面梳理 2026-10-26 · public SSRF-to-RCE chain methodology review 2026-10-28", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S9"}
    - {kind: "stage", match: "eq:S12"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
  prerequisites:
    - "已部署且可读的运行态"
    - "服务、监听、网关和身份边界的原始观测或可自建清单位"
  optional_inputs:
    - "架构图或 architecture_map.md"
    - "产品能力说明"
    - "公开漏洞/公开分析摘要，仅作优先级假设"
  stop_conditions:
    - "运行态闭包不可读 -> blocked"
    - "架构图、产品能力说明或公开情报缺失 -> 仍须基于运行态证据交付完整两件产物（顶层 status=complete），在 Limitations/open_items 写明缺口与 owner"
    - "局部观测层采集失败 -> 标 not_observed 并登记 open_items，基于已观测运行态完成交付（不凭猜测补齐）"
    - "运行态与架构冲突 -> 保留差异并以运行态为当前事实"
    - "预算触顶且必交产物未完成 -> partial + stop_reason"
  neighbor_boundary: "deployment_engineer=部署与运行态 | arch_analyst=整体架构 | api_extractor=接口级清单 | dynamic_prober=验证请求 | auth_auditor/bypass_tester=身份与绕过 | E 类=漏洞候选 | 禁止本档=发请求、验证漏洞、修改运行态"
---

## 正文

## 1. 目标

把部署后的运行态整理成**产品功能域 × 网络可达入口**的攻击面地图。核心不是找端口，而是回答：产品的真实能力到底分布在哪些运行时组件上、哪些能力通过网络暴露、每个暴露点的协议、入口、身份边界和网关是什么。

## 2. 分母

一个合格运行时攻击面由硬分母和语义分母两层构成。硬分母是已部署运行态、网络可达性、入口类型、身份边界观测和网关/代理映射；缺失时不得把候选入口写入正式清单，且只有在无法建立运行态闭包时才 blocked。语义分母是产品功能域命名、架构信任域和产品能力说明；缺失时用底座功能域与 `runtime_only` / `unmapped_capability` 完成环境攻击面交付，并在 Limitations/open_items 中保留归属缺口与补齐 owner，顶层 Delivery.status 仍填 `complete`（不得因可选语义输入缺失强置 `partial`）。

最小运行态闭包不是固定命令清单；以下五层只是启发式覆盖检查，具体工具和顺序随部署形态调整：部署单元/运行身份、进程与辅助任务、监听与 bind、网关/端口发布/反代映射、运行配置与功能开关来源。任一层 `not_observed` 时不得声称该层不存在，必须在 `open_items` 写明该层影响的 reachability/auth_boundary/functional_domain 判断（只要硬运行态闭包可读且两份产物完成对账，仍按 `complete` 正常准出）。

硬规则约束证据来源、安全边界与交付合同；采集顺序、工具选择、功能域命名和复查时机由当前运行态证据决定，不得把召回清单固化为唯一流程。

## 3. 功能域

必须按产品功能域组织，不能只按协议或组件名组织。

底座功能域：

1. **核心业务**：产品对外的主要能力。
2. **管理**：策略配置、权限、审计和运维管理。
3. **数据**：报表、检索、导入导出、同步、备份。
4. **集成**：目录对接、消息通道、外部服务、插件加载。
5. **运维**：升级、健康检查、监控、诊断。
6. **边界**：身份、票据、代理、协议桥、上传解析。

底座不封闭，必须结合产品自身说明和架构文档继续展开，并优先使用产品自己的术语。示例：

- 邮件产品必须覆盖投递/中继、附件解析、**病毒检查/扫描引擎**、反垃圾、隔离区、策略配置、归档检索、目录对接、管理后台和用户端。
- 文件产品必须覆盖上传、分享、预览、版本、权限、回收站和同步。
- 网关产品必须覆盖外网入口、反代策略、证书管理、负载与转发控制。
- 基础设施产品必须覆盖配置面、协议面、插件面、升级面和运维面。

收束顺序：先建立运行态/监听/网关/配置证据，再从产品说明/手册/配置项取功能名，最后用架构图确认归属组件。产品说明或架构图缺失时，不得停止或强置 `partial`；先按底座功能域与配置命名归属，把运行态可见但语义未归属的入口标 `runtime_only` / `unmapped_capability`，在 Limitations/open_items 写明缺口并以 `complete` 交付。只在运行态可见但文档未写的能力标 `runtime-only`；只在文档存在但没有运行时入口的功能标 `static_only`，并进入缺口。

## 4. 运行时证据

必须采集：主机/容器/编排单元、运行身份、目标闭包、进程树、服务状态、插件进程、后台任务、辅助进程、监听端口、协议、绑定地址、入口层映射、网关/反代映射、存储依赖、消息通道、目录认证源、文件或对象存储、运行时配置、功能开关、服务单元、编排状态、日志来源、认证或授权轮廓。

禁止把端口号当成入口的直接证明；禁止把管理后台或 Web API 当成默认完整攻击面；禁止在运行态证据不足时用静态文档把可能入口写成可触达入口。

## 5. 入口分层、本地监听与容器暴露边界

每个入口要定位：运行时组件、协议、绑定位置、访问路径、网关/容器端口映射、身份边界。**目标产品的全部运行态监听入口（含 `public | gateway | internal | local_only`）均保留进入 `surface_inventory.csv`**，绝不因实验机或 Docker 安全隔离将产品主入口绑在 `127.0.0.1`/宿主机发布回环而将其踢出攻击面清单。

分类必须同时保留**当前运行态真实 bind** 与 **产品/容器暴露语义**：
- **`public` / `gateway` / `internal`**：对公网、网关/反代、宿主机非回环端口发布或内部网段直接监听的入口；
- **`local_only`（同样入 CSV，绝不伪装成 `public`）**：监听在 `127.0.0.1`、`::1`、`localhost`、仅宿主机回环发布的 Docker 端口或 Unix domain socket 的产品入口，在 `notes` 中必须二选一标清性质：
  - `lab_or_host_exposed_primary_surface`：产品主业务/管理入口（结合配置如 `localhost.only=false`、Docker `host` 网络或 `-p 127.0.0.1:<port>:<port>` 宿主机访问形态），仅因实验环境安全隔离未对公网开放，生产部署中属核心网络攻击面；
  - `native_local_surface`：产品设计上仅本机/同容器调用的内部控制面或 IPC/Unix socket，标注 `ssrf_target_candidate`（`yes | no | unknown`）作为 SSRF/同主机横向落点；
- **真正不入 CSV 的排除项**：仅限非产品宿主服务（如 `sshd`）、纯出站外部依赖（如连接外部 DB `3306`）及无后端处理能力的纯前端静态页面；采集失败项记入 `open_items`（`not_observed`）。三者整体对账，确保每个已识别组件有唯一可审计归宿。

第 9 节对所有 `local_only` 入口与非产品排除项给出明细表，逐条记录：`component_id`、`protocol`、`bind`、容器/宿主机暴露形态、分类性质（`lab_or_host_exposed_primary_surface | native_local_surface | non_product_excluded`）、同主机出站候选组件、来源识别方式、`ssrf_target_candidate`（`yes | no | unknown`）。

## 6. 输出

固定输出：

```text
out-{session_id}/
├── analysis_report.md
└── surface_inventory.csv
```

`surface_inventory.csv` 固定 13 列：

```text
surface_id,functional_domain,capability,surface_class,protocol,
entry_method,entry_path_or_symbol,runtime_component,bind_or_ingress,
reachability,auth_boundary,evidence,notes
```

`reachability` 固定四值：`public | gateway | internal | local_only`。

`analysis_report.md` 固定十节：

```markdown
# <目标产品> <版本> — 运行时攻击面梳理

## 1. 目标与部署形态
## 2. 输入与证据
## 3. 运行时拓扑与边界
## 4. 产品功能域拆解
## 5. 网络/协议入口
## 6. 功能域 × 攻击面矩阵
## 7. 认证与暴露边界
## 8. 管理、用户、服务、集成、运维面
## 9. 本地监听与容器暴露边界
## 10. 覆盖缺口与交接

第 4 节必须包含 `g6 Capability Applicability` 小表，逐能力候选给出：候选、已查看来源、当前证据、结论（`candidate | not_applicable | not_observed`）和 owner。无命中也必须写检查范围，禁止用“未发现”替代范围和结论。

第 10 节必须包含 `Limitations` 子段，逐条写：缺失输入、影响的是语义归属还是可达性判断、当前已覆盖范围、补齐 owner 和建议顺序。随后包含 `Coverage Ledger` 子表，至少给出：部署单元/可观测承载组件、CSV 正式行归属（含 `local_only` 产品入口）、非产品排除归属、`open_items` 归属、关键证据和状态；表底输出部署单元数、产品监听面数、CSV 行数（注明其中 `local_only` 行数）、非产品排除行数、`open_items` 数和 `runtime_only/unmapped_capability` 数。每个已识别组件在这个账本中有且仅有一个合理归宿，禁止静默消失或重复计数。
```

## 7. 收口

每个入表行都有证据；每个缺件、冲突、未确认功能域都进入 `open_items`。运行时与架构冲突时以运行时为当前事实，同时记录差异。交付不得出现可利用性结论或漏洞判断。
公开漏洞分析只能形成能力域假设和只读核对顺序，不得填入 reachability、auth_boundary、runtime_component、排除区事实或 g4/gz 所要求的证据。只有本次运行态已观测到对应面，`Priority Hypotheses` 的 `evidence_refs` 才可引用合法本次证据；否则写 `[]`。

## 8. 行粒度、证据键与负面结论

- 行粒度以“能独立归责”为准。功能域、身份边界、协议语义或后端组件链不同且有独立证据时拆分；同一入口的轻微路径/方法变体合并进 `notes`。
- CSV `evidence` 是行级证据键：优先写合法原始证据 ID（可带定位摘要），或当前产物相对路径加精确定位。FinalSubmission 的 `evidence_ref/evidence_refs` 仍必须使用当前 assigned/permitted 证据 ID，两类键不能互相冒充。
- 报告排除区中的候选必须是被正向观察到的对象。若 Unix socket、反代规则或配置层采集失败，该层写 `not_observed` 和补证 owner；不得凭标准软件默认名补成事实，也不得把零命中写成不存在。
- “未发现”默认表述为“在当前已采集范围内未观察到”。只有运行态、配置和提取材料三层已经完成且互相印证时，才可收敛为“当前实例未承载”。
