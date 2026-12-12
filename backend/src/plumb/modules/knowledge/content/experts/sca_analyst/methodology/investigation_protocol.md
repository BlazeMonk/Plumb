---
title: "完整供应链清点与组件漏洞映射规程"
doc_class: "methodology"
owner: "sca_analyst"
must_read: true
source: {kind: "manual", ref: "本项目 expert_io_contracts.md §4.1/sca_analyst · expert_module_catalog.md §3.1/sca-analyst · 运营者 2026-10-22 供给链全覆盖裁定 · 历史 annex", at: "2026-10-22"}
annex: ["investigation_protocol__version_evidence_forms.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S7"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
  prerequisites:
    - "extractor 制品、提取清单或 `<snapshot_ref>/<source_path>` 可读"
    - "包数据库、镜像层元数据、lockfile 或二进制证据至少一层可用"
    - "漏洞映射优先使用 intel_scout 或 kernel 提供的结构化输入"
  stop_conditions:
    - "核心输入不可得 -> blocked + 缺件类型"
    - "任一供应链层无法闭合 -> 报告覆盖状态标 partial 并登记 open_items，三份合同产物齐全时顶层 Delivery.status 填 complete"
    - "二进制或包组件版本无法判定 -> 保留 unknown 版本行 + gap"
    - "漏洞输入缺失 -> 保留清单并登记缺口，禁止编造 advisory，顶层 Delivery.status 仍填 complete"
    - "预算触顶且必交产物未完成 -> partial + 覆盖缺口"
  neighbor_boundary: "extractor=解包提取 | code_restorer=混淆还原 | intel_scout=漏洞情报与来源核验 | dynamic_prober=运行期版本与加载观测 | arch_analyst=组件结构角色 | E 类各档=可利用性与可达性 | value_assessor=选品价值 | review_severity_ranker=判级 | kernel=派单与终态 | 本档只做组件清点、版本取证与组件级漏洞映射"
evidence_required:
  - "layer_coverage：五层分母的枚举对象、计数与来源"
  - "component_row：coordinate/source_path/version/version_evidence"
  - "runtime_row 或 static_row 至少一项"
  - "vulnerability_mapping：affected_version_assertion 与 vulnerability_source"
  - "gap：无法覆盖的层、版本或漏洞源"
validity: {as_of: "2026-10-22", review_by: "2027-01-22", target_range: "目标产品交付制品、提取快照、运行时快照、rootfs/镜像元数据"}
---

## 概述

本规程用于形成可复算的完整供应链清单；任何未覆盖项进入 `open_items`，不得省略。

## 下一跳

- [组件版本取证矩阵](../techniques/applicability_matrix.md)：选择只读取证手法。
- [误判自查](../pitfalls/known_misjudgments.md)：交付前自查。
- [书架地图](../overview.md)：本库结构。
- [基座阅读协议](../common/discipline/reading_protocol.md)：阅读、引用与申报纪律。

## 正文

`[K]` ＝ kernel/wrapper：派单、输入装配、门禁判定、终态与冲突标记。
`[本]` ＝ sca_analyst：只读解析制品与元数据，并通过本地只读 SCA 扫描器、权威公开只读漏洞库 API（如 OSV `api.osv.dev`）或上游结构化输入完成第三方组件已知漏洞映射；不执行目标二进制、不向目标业务发请求、不解包、不写知识库、不自记终态。

### 0. 输入合同与索引优先

1. **合同优先级**：本单 `goal`、`acceptance`、`artifact_contract.csv_columns` 是输出列的最高合同。若本单给出固定列，两个 CSV 必须逐字使用该列；本库默认列只作为取证字段语义，不得新增、删除或替换本单合同列。
2. **先读元数据**：先读 `inputs/_index.json`、`manifest.json`、`location.json` 和 reconciliation metadata，建立输入角色与大小清单。任何 supplied input 大于 1 MiB 时，先将其归类为 dense ledger/index，而不是默认全文。
3. **禁止整读大台账**：`source_map`、`symbols`、`class_instance_coverage`、`source_tree_manifest`、`nested_archive_member_manifest` 及其分片，用来定位候选或复算抽样，不得无 query、无 offset 或无 limit 地读入模型上下文。行数、字节数和哈希优先引用 manifest/索引文件中的事实。
4. **流式聚合优先**：需要全树计数、分类候选或版本证据时，优先在 canonical source root / restored artifacts 上运行宿主允许的有界只读命令，让 `awk`/`find`/`unzip`/`python` 在实验节点上流式处理。单个操作的模型可见 stdout 目标不超过 32 KiB；超过时先把完整统计、候选清单或异常样本写入 `PLUMB_SESSION_OUT`，stdout 只返回行数、文件路径、TopN 或压缩摘要，再按小页消费。
5. **中间产物先验合同**：多个 `PLUMB_SESSION_WORK` / `PLUMB_SESSION_OUT` CSV 合并前，先读取 `DictReader.fieldnames` 并显式校验 join key 与所有引用字段；字段缺失时输出 `schema_mismatch`、缺失列和来源文件，或重新生成该来源记录。中间行可用 `.get` 做安全降级，但 join key 必须显式检查。
6. **不复制前置产物**：不重新提取、不解包、不反编译、不复制源码树，也不生成第二份全量清单。已有 `code_restorer` 台账可先提供统计、分片范围和若干候选；仅在候选组件上读取精确 metadata。
7. **安全降级**：某一 dense ledger 或层无法在安全资源内读取时，登记该层/对象的缺件类型并将报告覆盖状态标为 `partial`（三份合同产物齐全时顶层 `Delivery.status` 仍填 `complete`）。这比无界读入更可取；缺口不否定已取得组件行，也不应把整个研究停死。

### 1. 五层分母

分母先于条目：每层给出枚举对象、计数和来源，scanner 不能替代分母。

1. **应用层**：直接依赖、lock/manifest 声明、传递依赖、vendor 源码、脚本、前后端包、服务端插件。
2. **运行时层**：bundled JVM/Python/Node/PHP/.NET、解释器扩展、运行时库、服务二进制、服务启动脚本。
3. **native 二进制层**：`.so/.dylib/.dll`、`.a/.lib`、ELF/PE/Mach-O 可执行文件、静态链接特征、native 插件、固件或资源 blob。
4. **OS/容器层**：rootfs 与镜像层、base image 自带包、厂商层新增包、deb/rpm/apk/opkg 状态库、系统运行库与工具。
5. **随产品工具**：安装器、agent、诊断 CLI、驱动和固件工具；实验自建文件不入产品分母。

完整性要求：

- 从 `extractor` 的服务归属闭包出发，逐目录复核服务文件、依赖目录、native 目录、包数据库和镜像层；未覆盖对象进缺口。
- 多路径、多架构、多版本分别保留；软链接按真实目标登记。
- scanner 输出必须与实物、包 DB、runtime 观测对账；漏报用本地只读枚举补齐。
- 否定结论限定作用域并给阳性对照；缺运行环境时静态清单仍交付，但运行时缺口必显式登记。

### 1.1 资源安全解析

完整覆盖不以无界内存为代价：

1. **先结构化后解析**：优先读取 lockfile、manifest、image metadata、包管理器索引或 extractor 产出的结构化清单；不要为少量版本字段自定义解析整套 Berkeley DB/RPMDB。
2. **有界读取**：大于小样阈值或格式复杂的包数据库，先取得文件大小、格式线索和头部样本；通过索引、块读取、逐 record 流式提取，每处理一条立即写出或汇总。
3. **禁止累积**：不得执行 `read()`、`readlines()`、`splitlines()` 后保留整个数据库镜像、所有记录对象或所有字符串；不得为中转生成超大内存表。
4. **工具优先**：宿主允许的只读包管理器/数据库客户端/镜像元数据命令优先；目标产品自身二进制仍不得执行。
5. **失败诚实收口**：标准工具不可用、格式不确定或初步解析无法在合理资源内完成时，登记 `os_package_db_parse_gap` 或相应缺口，报告覆盖状态标 `partial` 并交付已覆盖对象（三份产物齐全时顶层 `Delivery.status` 填 `complete`）；禁止把无解析等同无组件。
6. **可复核**：实际解析命令、文件大小、记录数估算和失败原因进入报告；不做无证据的“已完整清点”。

这些规则不限制取证手法选择。专家可根据宿主能力改为标准工具、流式脚本、分页清单或移交 extractor；但实验节点资源安全和可回滚收口优先于一次性覆盖率。

### 2. `out-{session_id}/supply_chain.csv`

默认表头；若本单 `goal` 或 `artifact_contract.csv_columns` 给出固定列，则本单合同优先。一行通常代表一个组件，同 identity/version/scope 可用 `source_path` 汇总多路径：

```csv
entry_id,component_id,component_name,component_kind,ecosystem,scope,direct_dependency,assembly_state,evidence_kind,source_ref,source_path,artifact_type,coordinate,file_hash,version,version_evidence,runtime_evidence,static_evidence,related_vulnerability_refs,evidence_refs,state,notes
```

字段规则：

- `component_kind`：`app_package|runtime|native_shared_library|static_library|native_executable|interpreter|plugin|os_package|container_package|bundled_cli|firmware_blob|framework|tool|other`。`scope`：`service_backend|app_dependency|runtime|native|os_container|base_image|tooling|plugin`。
- `ecosystem` 使用 Maven、npm、PyPI、Composer、Go、Cargo、NuGet、RubyGems、Debian、RPM、Alpine、opkg、native、system、vendor；无法归属写 `unknown`。
- `direct_dependency` 仅可取 `true|false|unknown`，传递依赖不得写成直接依赖。
- `assembly_state` 沿用 `declared|packaged|referenced|enabled` 并逐级证明；仅文件在场只到 `packaged`，`enabled` 必须另有加载或配置证据。
- `source_ref/source_path/evidence_kind/file_hash` 支撑复算：多路径用 `;`；逻辑包写 `package_record`，具体文件优先 `sha256:`。
- `coordinate` 写 canonical 坐标；裸二进制用归一名加哈希构造。`component_id` 用 `{ecosystem}:{coordinate}` 或 `native:{normalized_name}@{sha256_prefix}`；多架构、多变体保留独立行。
- `version` 只取锁定值或实测值，无法取证必须写 `unknown`，并进入缺口；`version_evidence` 写证据类型和位置。
- `runtime_evidence` 与 `static_evidence` 至少一项非空，另一项写 `none:<reason>`；每行必须有稳定 `entry_id` 和 `>=1` 个 `evidence_refs`。
- `related_vulnerability_refs` 写 `mapping_id`，无命中写 `none`，漏洞源不可得写 `missing:<gap>`。`state` 仅可 `included|excluded|gap`，清单主体至少覆盖 `included` 和 `gap`。

### 2.1 artifact_submit 合同

三份产物逐份调用 `plumb_artifact_submit`。顶层参数只能是 `relative_path`、`media_type`、`evidence_refs`、`source`；file-backed `kind/path/source_ref/expected_bytes/expected_sha256` 全部嵌套在 `source`。出现 missing/extra fields 校验错误时必须修正结构后重发，不得只更换 call ID 重复原参数。

### 3. `out-{session_id}/component_vulnerabilities.csv`

默认表头；若本单给出固定列，则本单合同优先：

```csv
mapping_id,entry_id,component_id,component_version,vulnerability_ref,identifier_type,vulnerability_source,affected_version_assertion,fixed_version,applicability,assembly_state,impact_scope,evidence_refs,state,notes
```

规则：

- 有 CVE 展示 CVE；无 CVE 使用 GHSA、OSV、vendor advisory 或 source doc 身份。`identifier_type` 使用 `CVE|GHSA|OSV|vendor_advisory|source_doc|scanner`。
- `vulnerability_source` 必须指向真实权威查询回执——如 `https://api.osv.dev/v1/vulns/<id>`、本地只读扫描器回执、`intel_scout` 行或 advisory 摘要；严禁凭记忆编造编号，也不得在未尝试公开只读漏洞库 API 时直接交空表。
- `affected_version_assertion` 必须保留版本范围原文或结构化表达式；不能只写“存在 CVE”。
- `applicability` 仅可 `affected|not_affected|version_unknown|inconclusive`；`version_unknown` 和 `inconclusive` 同步入缺口。
- `fixed_version` 未知写 `unknown`，不得根据版本号猜修复线。
- `impact_scope` 恒为 `component`；是否影响产品功能、是否可达、是否可利用均不由本档判定。
- 只有 `affected` 或 `version_unknown` 生成 `findings.kind=component-risk`；scanner 命中无法与坐标和版本对账时写 `inconclusive`。

### 4. `out-{session_id}/supply_chain_report.md`

固定七节：

```markdown
# <目标产品> <版本> 供应链分析

## 1. 摘要
## 2. 覆盖范围与分母
## 3. 供应链分层清单
## 4. native 二进制与运行时覆盖
## 5. 组件漏洞映射
## 6. 证据与复算
## 7. 缺口与移交
```

硬要求：`§2` 交五层枚举、已覆盖与未覆盖；`§3/§4` 交分层组件、版本和路径；`§5` 交漏洞映射统计与来源限制；`§6` 交 CSV 行数、哈希和 scanner 对账；`§7` 交缺口、责任方与移交方向。

### 5. 报告状态与 Delivery.status

必须区分两个状态，不得混用：

- **报告/coverage status** 描述供应链证据覆盖。缺层、版本 unknown、漏洞源缺失时，报告写 `partial`，并把具体缺口、已检范围、未检对象写入 `open_items`。
- **Delivery.status** 描述本单指定工作是否完成。只要本单要求的清单、映射和报告已真实产出、staging 成功、每个缺口都已登记，就用 `complete`。产物缺失或合同要求未执行时才用 `partial`/`blocked`；kernel 不接受用 `Delivery.status=partial` 重复表达 coverage gap。

| 情形 | 报告/coverage | Delivery.status | 必须写 |
|---|---|---|---|
| 核心输入不可得且无法产出本单清点 | `blocked` | `blocked` | 缺件、可补齐角色、重启条件 |
| 某供应链层或 native 闭包未闭合 | `partial` | `complete`（若三件产物完整） | 缺口、已检范围、未检对象 |
| 版本或身份无法判定 | `partial` | `complete`（若 unknown 已逐行登记） | `entry_id`、查空证据、建议专家 |
| 漏洞源缺失或不可核验 | `partial` | `complete`（若当前组件事实完整交付） | 清单仍完整交付；漏洞缺口移交 |
| 公网情报缺失或 `intel_scout` 未交完整清单 | `partial` | `complete`（若已取证组件清单完整交付） | 未映射项用 `missing:<gap>` / `inconclusive` 收口，禁止等待情报 |
| 全分母闭合且无组件漏洞 | 可写“本合同范围内闭合” | `complete` | 分母、阳性对照、作用域；不得自封 `achieved` |

### 6. 非阻塞缺口

`intel_scout` advisory、结构化漏洞输入、OS/package DB、容器/镜像层或 interpreter 元数据缺失只能进入 `open_items`、`findings` 与 `version=unknown` / `missing:<reason>`。已完成的组件/制品/配置清点必须先以报告覆盖 `partial` 交付，供 lead 继续编排静态审计；若三份本单产物完整，顶层 `Delivery.status` 必须写 `complete`。最终 Delivery 的 `external_input_requests` 与 `runtime_prerequisite_gaps` 均保持空 `[]`，也不得输出 `self_report` 等非法顶层键。

状态口径不能自我美化：只要报告或清单显式存在未闭合层、unknown、gap、open item、package/DB gap、native gap 或 vulnerability-source gap，报告覆盖状态就是 `partial`，不得写“无缺口”或自封 `achieved`。`partial` 是合法研究产出；Lead 可以消费已交付组件事实并把缺口移交给对应角色。Delivery.status 只反映本单工作完成度；不要用它替代报告覆盖状态。
