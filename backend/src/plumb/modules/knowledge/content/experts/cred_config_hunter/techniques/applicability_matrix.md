---
title: "硬编码凭据取证矩阵"
doc_class: "technique"
owner: "cred_config_hunter"
must_read: true
source: {kind: "manual", ref: "本项目 expert_io_contracts.md §4.1/cred_config_hunter · 历史 annex · 运营者 2026-10-22 完整凭据裁定", at: "2026-10-22"}
annex: ["applicability_matrix__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S8"}
  prerequisites:
    - "extractor 服务闭包或静态/runtime 提取件可读"
    - "目标凭据允许入交付；我方 lab、宿主与研究自建凭据必须过滤"
  falsify_by: "候选不可追溯到目标制品、安装模板、初始化数据、包/镜像层或已有 runtime 快照；或证据只来自外部博客而制品未复核"
  failure_modes:
    - "只扫 password/secret 关键词，漏账号名、证书、密钥库和二进制"
    - "把注释模板、空值或部署自建值误当出厂凭据"
    - "只记口令不记用户名、consumer、类型或来源"
    - "把不可读层当作零命中"
evidence_required:
  - "载体枚举证据与分母"
  - "目标原值、编码与 SHA-256"
  - "位置、config_key 或二进制偏移"
  - "来源、类型与排除依据"
  - "0 命中的作用域与阳性对照"
validity: {as_of: "2026-10-22", review_by: "2027-01-22", target_range: "只读制品、提取件、包/镜像数据和已有 runtime 快照；禁止执行目标或发请求"}
---

## 概述

本篇规定从八类载体中找全目标产品相关凭据、用户名、token、密钥与证书，并说明怎样判定类型、来源、装配状态和排除项。

## 下一跳

- [清单规程](../methodology/investigation_protocol.md)：分母、CSV 表头与报告结构。
- [误判自查](../pitfalls/known_misjudgments.md)：交付前检查漏项、占位符、部署自建和越权结论。
- [书架地图](../overview.md)：本库结构。
- [证据外置纪律](../common/discipline/evidence_externalization.md)：目标秘密与 lab 秘密处理边界。

## 正文

`[K]` ＝ kernel/wrapper：派单、输入装配、门禁判定、终态与冲突标记。
`[本]` ＝ cred_config_hunter：只读解析与登记；不执行目标、不解包、不联网、不写知识库、不自记终态。

### 1. 八类载体

| 载体 | 必查内容 | 只读手法 | 停止与移交 |
|---|---|---|---|
| R1 源码/脚本 | 账号、口令、token、key、URL 参数、安装脚本、启动脚本、业务常量 | AST/grep、常量赋值解析、字符串交叉引用、脚本路径核对 | 掩码、硬编码 HMAC、动态拼接继续追调用；无源码转 R2 |
| R2 二进制 | 内嵌字符串、符号、版本资源、资源段、license key、私钥、账号名 | `strings`、`objdump/readelf/otool`、hash、资源与偏移记录，可逆编码还原 | `strings` 阴性不可判零；加密/壳登记 `NEED_EXTRACTION`/`NEED_RESTORATION` |
| R3 配置模板 | config/env/yaml/properties/JSON 与 `.local`/模板实例差异、DB 连接串、API key、邮件/代理账号、证书路径 | 逐键解析、模板与实例对账、URI/user/password 拆列、安装脚本替换点追踪 | 出厂被复制且不重写，视为 factory 常量；占位并登记为 excluded 候选 |
| R4 env/systemd/compose | service unit、Dockerfile/compose 随包值、环境注入、证书路径、云/网关 token | unit/env/compose 只读解析，记录 owner/mode；镜像层与启动绑定对账 | 研究或部署自建值标 `research_created`/`deployment_injected` 且不给原值 |
| R5 初始化/存储数据 | migration、seed SQL、默认用户、账号哈希、license/激活记录、嵌入式数据库与包 DB | SQL 解析、包记录读取、默认行与 schema/default 交叉，表行/主键定位 | 密文或 hash 原样保留；无法解密写 `encrypted/hash` 并登记类型 |
| R6 已有 runtime 快照 | 进程环境、服务文件、已加载配置、运行目录中 product-owned 凭据、证书和密钥库路径 | 只读解析静态/runtime 快照，与 R1-R5 交叉对账；不可自跑/自请求 | 需新观测登记“待运行实例证据” -> `dynamic_prober`/`deployment_engineer` |
| R7 证书/密钥库 | PEM/DER、私钥、公钥、CSR、keystore/truststore/PKCS12、别名、证书密码、CN/主题/SAN | 证书元数据与 PEM/DER 解析、base64/十六进制解码、可靠只读库元数据工具 | 私钥/证书/密码各自成行并用 `related_entry_id` 绑定；密库不可解析登记缺口 |
| R8 残留/文档/注释 | 备份、日志、临时文件、示例、README、注释模板、license 键名和默认账号名 | 归属过滤、时间戳对齐、产品/宿主文件对账 | 只排除与目标无关的宿主/lab 材料；目标产品注释中的真实默认值不可漏 |

### 2. 类型与来源判断

- **反向枚举**：从连接、认证、签名/加密、代理、队列、缓存、云 SDK、license 校验、证书装载、包管理调用出发，回溯全部常量/外联参数到赋值点或配置键；未回溯到赋值点写 `gap`。
- **factory constant**：同一制品/模板原样存在，安装脚本不替换或多实例同值；给文件行、模板拷贝行或多实例比对。
- **第一启/每实例**：安装脚本、unit 或初始化 SQL 生成，或多个实例原值不同；记录生成点。
- **模板占位符/空值**：值含 `${...}`、`########`、空串或安装期替换键；仍入候选但 `state=excluded`，notes 写排除证据。
- **deployment/research**：docker-compose 或包外部署文件注入、我方实验新增、动态库自动生成；不入产品常量，取名和位置可留作过滤审计，原值不落盘。
- **加密材料**：原样登记密文/hash，不自行解密；能判定算法/encoding 就写值_encoding，消费方未证则记 `undetermined`。
- **公共材料**：产品自身内嵌的公钥、签名证书或 license 公共校验常量可留作 `confidentiality=public`；第三方公共根 CA 证书包（`cacert.pem`/`certifi`/JRE `cacerts`）在覆盖排除说明中汇总，不逐条展开。
- **消费者/装配**：赋值不算使用；必须有 `file:line`、配置 key、unit 启动或调用点才可在 `load_state` 里升级。用户名单独出现也必须登记。
- **多位置**：同值合并时保留 `location` 和 `occurrence_count`；账号口令对不拆，证书和私钥成对记录。
- **不可读材料**：HSM、TPM、key vault、外部 SSO 与产品内仅存的引用先登记引用事实和 `gap`，不要补值，也不要凭文档写常量。前端 bundle、包管理器、构建缓存与多载体重复值只做服务归属过滤，不因不是常规配置而丢弃。
- **0 命中**：XML/JSON/YAML、二进制数据段、包 DB、unit 和配置样例分别报告枚举数并提供同域或同类阳性对照；无对照不得下无凭据结论。

### 3. 索引优先执行契约

- 先使用 accepted extractor/material index，把候选按 `R1-R8` 载体和产品归属登记到 `work/scan_index.csv`；没有该索引前不做深扫。
- 对 `.tar.gz/.zip/.jar/.war` 只允许按成员级候选做一次索引化读取。禁止 `getnames()` 后遍历全部成员且 `extractfile(...).read()`；需要成员时，先输出选中清单再精确提取。
- 每次 `plumb_lab_run` 选择一个可独立收口的分片，目标 `elapsed_s <= 300`；阶段必须落 `stage_state`、已处理字节、命中和差集。预计超过 4 分钟即继续缩小粒度。
- JRE、纯第三方基础库和未被产品配置/消费链引用的大库不进入深扫；把这一过滤保留在 scan_index 的 reason 列中，不直接丢掉分母。
- 若发现材料粒度不足，使用 `plumb_lab_material` 或 `plumb_prerequisite_request` 请求 targeted material，而不是把整包扫描当作查漏手段。

### 4. Gate 检查

- CSV 28 列固定；每行有可见位置、原值或明确 excluded 行；`credential_kind` 禁止只写 `secret`。
- 每条 `hardcoded_type` 和 `origin_state` 必须有证据或 `unknown:<reason>`，不影响定位和值。
- 每条至少一个 `evidence_refs` 并能映射到 `location` 或 `config_key`。
- 我方 lab/宿主/研究凭据过滤；不写入原值，也不把他们误当目标凭据。
- 未覆盖载体、密库/证书或不可读层进入 `open_items`，同步 `state=gap` 和 `NEED_*`。
