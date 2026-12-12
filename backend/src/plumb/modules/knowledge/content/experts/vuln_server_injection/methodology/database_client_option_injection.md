---
title: "数据库客户端连接元数据注入审计"
doc_class: "methodology"
owner: "vuln_server_injection"
must_read: true
source: {kind: "external", ref: "public technical reports reviewed 2026-10-28; generalized root-cause patterns only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
    - {kind: "artifact_signal", match: "eq:database_client_or_sidecar_wrapper"}
  not_applies:
    - {kind: "artifact_signal", match: "eq:application_sql_query_only"}
  prerequisites:
    - "产品内存在网络可达包装层、作业、连通性检测、备份/恢复接口或管理服务"
    - "用户值能进入连接串、DSN、URI、CLI 参数、服务定义或客户端配置"
  stop_conditions:
    - "值只作为回显文本，不进入连接客户端、文件名或配置 -> 记排除证据"
    - "客户端、包装层或参数向量不可还原 -> NEED_RESTORATION/partial"
    - "只能证明连接失败或资源耗尽 -> 不升级为文件写/执行"
  neighbor_boundary: "vuln_sqli=查询语义 | auth_auditor=认证包装 | api_extractor=接口 | cred_config_hunter=凭据材料 | vuln_file_access=文件路径与写落点 | vuln_code_exec=执行钩子 | chain_analyst=两阶段组合 | 本档=连接元数据与客户端配置语法"
evidence_required:
  - "wrapper_or_cli_ref"
  - "controlled_value_to_parameter_ref"
  - "client_grammar_and_precedence"
  - "option_family_effect"
  - "backup_restore_two_stage_evidence"
  - "secondary_object_execution_evidence"
  - "verification_spec"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "服务端会把外部字符串传给本地数据库客户端或备份/恢复工具的目标"}
---

## 正文

### 1. 清点点

从服务拓扑和接口出发生成数据库客户端包装层分母：

1. 备份、恢复、导入、校验、统计、连通性、清洗和迁移接口；
2. 管理面直接调用的本地 CLI、脚本 wrapper 或内部 sidecar API；
3. 服务器代码内构造连接串、DSN、URI、服务清单或客户端配置的路径；
4. 备份文件、数据库名、用户名、主机、端口、schema、作业名和时间戳等外部可控字段；
5. 同一包装层在容器、主机、主服务和本地健康进程中的执行身份。

### 2. 语法和优先级

对每个字段写出进入客户端前的最终形态，再查语法分界与覆盖顺序：

- 空格、等号、逗号、分号、引号、percent、query 参数、服务文件声明和 URI 结构；
- 字段是否作为主机名、数据库对象名、connection option、文件名或单一实参传递；
- CLI 实参与配置文件、URI、DSN、环境变量和客户端默认配置之间的优先级；
- retry、backup、restore、test 和版本迁移是否复用同一构造函数；
- 包装层是否只做参数拼接，没有协议级校验。

不要用解码器名称或文档中的默认配置替代当前版本源码证据。

### 3. 选项效果

根据目标客户端文档登记实际 option 语义和版本边界：

| 类别 | 需查效果 |
|---|---|
| 远端地址与协议 | 连接目标、代理/隧道、等待地点、协议选择 |
| 认证与凭据文件 | 凭据来源、必需性、授权模式、用户映射、证书验证、密码文件缺失 |
| 输入输出路径 | 源/输出文件、目录覆盖、日志、临时文件、挂载点 |
| 客户端配置 | 服务定义、加载库、执行器、interpreter、编码、压缩、协议 packet 大小 |
| 服务端对象 | 恢复时的 trigger/procedure/view/extension/owner 和执行身份 |
| TLS/网络 | CA、SNI、证书校验、重定向、回连与本地 socket |

每个候选项只归因它能改变的客户端行为，不能把所有配置项统一当 RCE。

### 4. 两阶段恢复

若接口同时提供备份和恢复：

1. 先利用受控源头或远程主机驱动数据源，把受控对象写入稳定文件；
2. 独立证明恢复阶段会加载同一文件并解析对象定义、扩展或存储过程；
3. 记录恢复目标、授权检查和特权/owner；
4. 说明这些对象定义是在哪一步执行的可观察行为；
5. 将受控文件写、代理连接、凭据文件使用和恢复对象执行各建独立 map，交给对应专家或 chain analysis。

缺任一阶段只写 material/candidate，不合并成 RCE 结论。
