---
title: "完整硬编码凭据清单规程"
doc_class: "methodology"
owner: "cred_config_hunter"
must_read: true
source: {kind: "manual", ref: "本项目 expert_io_contracts.md §4.1/cred_config_hunter · expert_module_catalog.md §3.1/cred-config-hunter · common evidence_externalization §5 · 运营者 2026-10-22 完整凭据清单裁定 · 历史 annex", at: "2026-10-22"}
annex: ["investigation_protocol__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S8"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "stage", match: "eq:S11"}
  prerequisites:
    - "extractor 服务归属闭包与静态/runtime 提取件可读"
    - "目标产品自身的秘密按原值写入交付；我方 lab 凭据不得进入产物"
  stop_conditions:
    - "目标载体不可读 -> blocked + 缺件类型"
    - "某一凭据域未闭合 -> partial + open_items"
    - "值或来源无法判定 -> 保留未知行 + gap"
    - "需要 runtime 观测 -> 待运行实例证据 + 移交"
    - "预算触顶 -> partial + stop_reason 六值"
  neighbor_boundary: "extractor=解包提取 | code_restorer=混淆还原 | dynamic_prober=运行时证据 | auth_auditor=认证流程 | bypass_tester=控制绕过 | review_attack_validator=confirmed与重放 | review_severity_ranker=判级 | value_assessor=选品价值 | kernel=派单与终态 | 本档只登记目标凭据、身份材料与硬编码事实"
evidence_required:
  - "credential_identity：class、kind、name、subject 或 username"
  - "credential_value：目标原值或可逆编码材料"
  - "location：文件行、配置键、二进制偏移或包记录"
  - "origin_state 与 scope_state"
  - "consumer和创新/装配证据或缺口"
  - "coverage：分母、分子、未覆盖差集与阳性对照"
validity: {as_of: "2026-10-22", review_by: "2027-01-22", target_range: "目标产品的制品、提取快照、配置、包/镜像数据与已有 runtime 快照"}
---

## 概述

本规程要求先建立可复算分母，再交付目标产品硬编码凭据的完整清单。不能只报高危口令；用户名、默认账号、服务主体、token、私钥、证书、连接串、license 材料和残留都在范围内。

## 下一跳

- [适用性矩阵](../techniques/applicability_matrix.md)：载体取证与排除。
- [误判自查](../pitfalls/known_misjudgments.md)：漏项与误判自查。
- [书架地图](../overview.md)：本库结构。
- [证据外置纪律](../common/discipline/evidence_externalization.md)：目标/lab 处理边界。

## 正文

`[K]` ＝ kernel/wrapper：派单、输入装配、门禁判定、终态与冲突标记。
`[本]` ＝ cred_config_hunter：只读解析与登记；不执行目标、不解包、不联网、不写知识库、不自记终态。

### 1. 凭据分母六域

每域必给枚举对象、计数和来源；未覆盖域进 `open_items`。

1. **系统/基础设施域**：系统用户、root/admin/service account、用户名、口令、SNMP community、SSH key、数据库连接串、邮件/FTP/LDAP/代理凭据、云 access key 和运维 token。
2. **业务/默认账号域**：后台默认用户、租户账号、管理员账号、种子用户、安装器生成的管理员名、业务 token、绑定主体和首启口令。
3. **API/集成域**：API key、Webhook secret、第三方 access token、refresh token、JWT secret、session secret、CSRF secret、内网服务 token。
4. **安全材料域**：HMAC/AES/DES/Blowfish/RSA/ECDSA/Ed25519 key、IV/nonce/salt、私钥、证书、SP IdP/SP 签名材料、机器身份、CSR、公钥。
5. **证书与密钥库域**：PEM/DER 证书、私钥、keystore/truststore/PKCS12、keystore password、证书密码、证书主题和别名。
6. **安装与残留域**：installer 脚本常量、初始化 SQL、种子数据、Dockerfile/compose 自带值、license key、序列号、激活码、备份、日志、临时文件和环境注释模板。

覆盖含加密件、二进制串、密库、证书、种子、镜像层、unit、包内文档和空值；并反查连接、认证、签名/加密、代理、缓存、云 SDK、license、证书与包管理参数源；键名扫描未命中不算排除。

### 2. `out-{session_id}/hardcoded_credentials.csv`

固定 28 列表头；一个 `entry_id` 表示一个唯一凭据对象或账号组合：

```csv
entry_id,credential_class,credential_kind,credential_name,subject,username,credential_value,value_sha256,value_encoding,confidentiality,hardcoded_type,origin_state,product_scope,carrier,source_kind,location,config_key,artifact_type,file_hash,consumer,load_state,control_scope,scope_state,related_entry_id,occurrence_count,evidence_refs,state,notes
```

字段规则：

- `credential_class`：`system_infrastructure|business_application|default_account|api_integration|security_material|machine_identity|database_storage|cloud_infrastructure|license_activation|backup_residue|public_identity_material|other`。
- `credential_kind`：使用 `username|password|account_pair|service_account|database_connection|api_key|access_token|refresh_token|webhook_secret|jwt_secret|session_secret|csrf_secret|hmac_key|symmetric_key|private_key|public_key|certificate|keystore|truststore|keystore_password|ssh_key|cloud_credential|service_token|snmp_community|license_key|activation_code|serial_identity|cookie_secret|iv_nonce_salt|backup_residue|documentation_identity|other`。禁止只写 `secret`。
- `credential_name`、`subject`：分别记录配置键/字段名和用户、主机、域名、CN、组织、租户、服务或密钥用途。
- `username`：有用户名就必填；单 username 值也写入 `credential_value`，确保用户名本身不遗漏。
- `credential_value`：目标凭据和用户名按原值或可逆编码输出；密文也原样保留，不得脱敏。
- `value_sha256`：完整原始材料的 SHA-256；用于证明未截断，不能替值。
- `value_encoding`：`plaintext|base64|hex|encrypted|hash|pem|binary_base64|empty|unknown`。
- `confidentiality`：`secret|public|pair|mixed|non_secret`；产品自身内嵌的公钥/签名证书可保留（`public`），第三方公共根 CA 证书包（`cacert.pem`/`certifi`/JRE `cacerts`/系统 CA bundle）按排除项汇总计数，不逐条展开。
- `hardcoded_type`：`constant_literal|config_constant|installer_template|seed_or_migration|binary_embedding|runtime_generated|deployment_injected|research_created|undetermined`。
- `origin_state`：`factory_constant|per_instance_generated|first_boot_generated|template_placeholder|empty_or_unset|deployment_injected|research_created|host_unrelated|unknown`。
- `carrier/source_kind/location/config_key/artifact_type/file_hash`：记录载体、来源、行号/偏移/记录键、形态与哈希；多位置用 `;` 汇总且计数必填。
- `consumer/load_state`：写消费函数、中间件或 unit；装配沿 `declared|packaged|referenced|enabled`；未知写 `unknown:<reason>` 并进缺口。
- `control_scope`：`externally_controllable|local_only|undetermined`；静态结论只能到 undetermined，不得假设可登录。
- `scope_state`：`product_shipped|runtime_snapshot|deployment_injected|research_created|host_or_lab_unrelated|unknown`。
- `related_entry_id`：绑定账号口令对、私钥证书对、CSR 证书对、连接串用户名密码关系。
- `state`：`included|excluded|gap`。我方 lab/宿主/研究自建值不落原值，仅标 `excluded_lab_or_host_secret` 并写原因。

同一 secret 多路径可合并，但 `location` 与 `occurrence_count` 保留全部位置；同一用户名多密码或多键名不得合并。

### 3. `out-{session_id}/analysis_report.md`

固定七节：

```markdown
# <目标产品> <版本> 硬编码凭据清单

## 1. 摘要
## 2. 覆盖范围与分母
## 3. 系统/基础设施凭据
## 4. 业务/默认账号与用户名
## 5. Token、密钥、证书与密钥库
## 6. 硬编码类型与来源分析
## 7. 缺口与移交
```

`§2` 逐域给分母和差集；§3–§5 给计数与关键entry_id；`§6` 汇总类型与来源；`§7` 写缺口、责任方和移交。报告必须给阳性对照，不复制整张 CSV。

### 4. 状态选择（区分“报告覆盖状态”与“顶层 `Delivery.status`”）

| 情形 | 报告覆盖状态 | 顶层 `Delivery.status` | 必须写 |
|---|---|---|---|
| 核心载体完全不可得 | `blocked` | `blocked` | 缺件、可补齐角色、重启条件（产物/findings 留空） |
| 可读载体已清点，个别域/密文/消费链待补 | `partial` | `complete`（门禁 `met`） | 域、`entry_id`、缺口、`NEED_*` 移交与 `open_items` |
| 全分母闭合且无目标凭据（0 命中） | `complete` | `complete`（`g5=met`） | 六域分母、阳性对照、未覆盖差集与作用域 |
| 预算触顶未完成合同产物 | `partial` | `partial` | `stop_reason` 六值和剩余前沿 |

### 5. 扫描效率与资源独占硬约束

这条是执行纪律和停机规则，不是可选优化；目标是避免一个 `plumb_lab_run` 长时间占住唯一实验资源并阻塞 parallel experts。

#### 5.1 索引优先流程

1. **先读 accepted 材料身份**：解析 extractor 的 `extraction_manifest.csv`、`extraction_location.json`、`material-index-*` 和可用的 `source_path`，先把产品归属、载体类别、大小、路径和候选理由登记为 `work/scan_index.csv`。
2. **先过滤，后读取**：`scan_index.csv` 至少可回溯 `candidate_id,layer,scope,source_kind,source_path,object_type,member_count,bytes,reason,stage,stage_state,evidence_ref`。JRE、纯第三方基础库、无关宿主部署值和未被配置/消费链引用的大库默认不进入深扫。
3. **优先使用宿主已有解包件**：能用 `plumb_lab_material` 读已提取文件时，不重新抽取；需要归档成员时，先请求/产生成员级候选清单，只打开一次归档并精确提取选中的少量 member。
4. **每个 `plumb_lab_run` 是一个独立短阶段**：目标 `elapsed_s <= 300`。操作前给出本阶段对象数、总字节数、预计 IO/压缩成本和收口产物；预计超过 4 分钟即改分成更小分片，不得寄望长命令自行完成。
5. **必须留可验收进度**：阶段结束输出已处理对象数/字节数、命中、未处理差集、`elapsed_s` 和下一阶段计划；这些信息来自 `scan_index.csv` 或独立 JSON，不得只留在模型上下文。
6. **不能闭合即降级**：任一域或分片超时不可硬扫，交付 `partial` 与 `open_items`；明确需 extractor/code_restorer 补的材料，不得继续占用 `plumb_lab_run`。

#### 5.2 明确禁止的反模式

以下做法不影响完整性义务，但会破坏调度稳定性，因此禁止：

- 打开 1GB 级目标归档后，用：
  - 全量 `tarfile.getnames()`；
  - `for name in getnames(): tar.extractfile(name).read()`；
  - 对每个 candidate 关键词重复发起同包全读；
  - 一条没有阶段进度、没有时间预算、不能中断后续跑的“扫完整包”命令。
- 在没有 `work/scan_index.csv` 或等价候选清单时对新目录、隐藏文件或嵌套压缩资源做全量二进制扫描。
- 用多轮无需证据的重新解压替代一次索引化读取；同一 JAR/ZIP 只允许在一个阶段内读取一次，并使用合并正则同时覆盖所有 key/category/name/path 线索。
- 将完整归档、镜像或 JAR 内容回读进模型上下文。应外部落盘 index，只让专家读取摘要、命中行和少量精确定位材料。
