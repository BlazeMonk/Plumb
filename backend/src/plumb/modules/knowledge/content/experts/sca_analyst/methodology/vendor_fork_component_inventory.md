---
title: "厂商分叉组件识别与版本归一"
doc_class: "methodology"
owner: "sca_analyst"
must_read: true
source: {kind: "external", ref: "public vendor-fork component and embedded library analyses reviewed 2026-10-29; generalized inventory rules only", at: "2026-10-29"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S7"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "expert_class", match: "eq:B"}
  prerequisites:
    - "制品、提取快照、运行时文件或包数据库中存在嵌入库、静态库、server fork、协议库或重复依赖证据"
  stop_conditions:
    - "嵌入符号/字符串不足以识别组件 -> identity=unknown，保留证据并交 intel_scout"
    - "只能证明上游候选但无法证明版本或补丁状态 -> identity=fork，version=unknown"
    - "当前制品不在手，仅有厂商名或版本档案 -> 报告覆盖标 partial 并登记 artifact_source_gap"
  neighbor_boundary: "extractor=制品提取 | code_restorer=剥离符号或静态代码还原 | intel_scout=来源情报与 advisory | arch_analyst=组件角色 | 本档=厂商分叉的身份、版本与漏洞映射"
evidence_required:
  - "artifact_ref"
  - "vendor_fork_evidence_ref"
  - "upstream_candidate_ref"
  - "version_or_patch_status_ref"
  - "divergence_or_fingerprint_ref"
  - "vulnerability_mapping_confidence"
validity: {as_of: "2026-10-29", review_by: "2027-04-29", target_range: "产品内嵌、静态链接、魔改或重命名的第三方组件"}
---

## 正文

### 1. 分叉识别

产品自带 Web server、TLS、ASN.1、compression、codec、数据库驱动或协议解析库时，不能默认其等于上游发行版。以下信号说明需要按厂商分叉处理：

- 组件字符串显示厂商私有路径、旧版权年份，或版本号被移除；
- 同一大二进制中包含多个组件的符号、日志文本和结构特征；
- 配置、help 文本、错误消息或 URI 形态与上游不一致；
- 符号被剥离、改前缀、重排，或组件副本被静态合入；
- 产品私有模块与上游模块注册表混合；
- changelog、copyright、构建脚本或补丁文件显示基于上游基线的本地修改；
- 安装包内没有动态库，但运行日志或行为暴露出上游组件特征。

### 2. 证据分层

每个候选组件登记四层证据。

1. **制品证据**：文件哈希、归属进程、符号可见性、静态合入位置、包数据库或安装清单记录、是否被多个进程共享。
2. **身份证据**：产品侧组件名、厂商内部名、制品名、上游候选项目名；仍无法确认时登记 `fork` 或 `unknown_fork`。来源包括字符串、格式字段的 magic、日志样式、导出符号、调用图结构、文件格式和运行时行为。
3. **分歧证据**：版本号、版权年份、格式字段、上游能力差异、本地 patch/hook/feature gate、私有接口、版本头、构建时间和补丁线索。纯二进制时要写取证方法、查空位置和置信度。
4. **漏洞映射证据**：版本和补丁状态确认后才能映射组件已知漏洞；只能识别上游候选时登记 `upstream_candidate`；无法判断厂商是否已修复时登记 `patch_status=unknown`。

### 3. 归一输出

仍写入 `supply_chain.csv`，不新增输出结构：

- `identity` 同时保留产品侧名称和上游候选名；
- `version` 只使用直接证据；无证据时写 `unknown`，并把候选范围写入证据说明；
- `patch_status` 记录 `unknown`、`upstream_candidate`、`fork_only` 或有证据的补丁状态；
- 同一上游组件在多个制品、进程或不同补丁状态下拆成多行；
- `impact_scope=component` 保持不变；
- 可达性缺口指向真实消费者、入口或运行加载证据。

- 分叉候选先建立全局分母，再逐行标注；不得只按某一厂商前缀、包名集合或历史命中清单筛选。分类依据是制品证据本身：repack/shade/relocate 标记、版本漂移、非标准 coordinate、私有 header/版权、artifact manifest 与上游元数据不一致、包内重复依赖或 vendor build marker。
- 发现新增候选后重新对账总分母，并在报告里展示“候选总数 / 已标注数 / 无法确认数”；不能只说剩余数量或省略新增证据行。

`component_vulnerabilities.csv` 中，上游候选未被确认时不得直接引用上游 CVE 范围作为该产品组件已受影响；只能登记为待核验映射缺口。

### 4. 误判

- 只凭品牌名或一个版本 header 就判定为上游库；
- 将公开上游 CVE 范围自动适用于厂商分叉；
- 忽略厂商就地修复、回滚或行为级补丁；
- 将大二进制中的多个嵌入组件合并为一行；
- 只扫描动态依赖，漏掉静态合入、fixture、plugin 或安装器中的副本；
- 无法判定时不登记 `unknown`，让版本栏空白。

### 5. 交接

上游候选无法追溯时交 `intel_scout`；符号或格式无法解析时交 `code_restorer`；组件被运行时加载并属于产品结构时交 `arch_analyst` 补组件角色。本档不判产品可利用性。
