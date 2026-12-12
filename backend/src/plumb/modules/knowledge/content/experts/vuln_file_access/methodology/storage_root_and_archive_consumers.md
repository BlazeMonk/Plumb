---
title: "存储根与归档消费者审计"
doc_class: "methodology"
owner: "vuln_file_access"
must_read: true
source: {kind: "external", ref: "public file transfer, archive, and runtime-loader analyses reviewed 2026-10-28; generalized root-cause patterns only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
    - {kind: "artifact_signal", match: "eq:configurable_storage_root_or_archive_extraction"}
  not_applies:
    - {kind: "artifact_signal", match: "eq:fixed_factory_root_without_upload_or_extraction_consumer"}
  prerequisites:
    - "存储根配置入口、写入/解包点、文件名变换和运行时加载/消费点可回溯"
    - "至少能区分普通上传、别名/分享、归档导入和恢复/部署导入"
  stop_conditions:
    - "根路径固定且外部不可改，归档名称被规范化且消费者不可执行 -> 写排除证据"
    - "无法定位最终消费者 -> partial，禁止只报可写目录"
    - "存储根由管理配置控制但入口本身已受强权限边界保护 -> 保留位置，转 auth_auditor/bypass_tester"
  neighbor_boundary: "auth_auditor=配置入口绕过方案 | vuln_code_exec=可执行/可加载消费者 | vuln_ssrf=远端取源 | dynamic_prober=行为实测 | 本档=写入与解包后的文件语义候选"
evidence_required:
  - "storage_root_inventory"
  - "root_configuration_ref"
  - "root_validation_semantics_ref"
  - "upload_or_archive_entry_ref"
  - "filename_transform_evidence"
  - "final_consumer_and_load_condition_ref"
  - "verification_spec"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "存在文件存储、上传、导入、备份恢复、归档解包或运行时可加载目录的目标"}
---

## 正文

### 1. 存储根分母

列出所有可写入的目标侧目录来源：本地磁盘、网络共享、对象存储挂载、临时目录、归档目录、备份目录、插件目录、日志根、作业输出和恢复目录。每个根标记来源：

- 出厂固定常量；
- 管理配置字段；
- 安装/初始化向导；
- 外部请求经绕过后可写；
- 运行时派生；
- 相对应用安装目录；
- 集群或署名配置同步。

根路径检查若只证明“能创建、写入和删除测试文件”，登记为功能可达性检查，不得当作安全边界。

### 2. 写入与命名

对每条上传/导入路径分别回答：

1. 外部可控字段是原始名、UUID、键、键映射、目录、归档条目还是解包开关；
2. 普通上传是否改写文件名、去除扩展名或建立数据库映射；
3. 归档解包是否保留条目名、扩展名、大小写、路径段、软链接、硬链接或重复条目；
4. 解包前是否校验条目路径、目标根、链接目标、压缩封装和文件类型；
5. 上传校验值写入的是哪个目录，最终消费者读取的是同一件文件还是临时副本；
6. 作业、恢复、迁移或部署流程是否会二次复制、改名并降低扩展名约束。

普通上传已混合命名，不等于其他导入面混合命名。

### 3. 根到消费者

把最终落点与全部消费者求交：

- 静态文件 handler、脚本处理器、模板、宏脚本；
- native 插件、模块加载器、JIT/PDI、解释器或脚本运行时；
- 注册表/服务单元/调度器/守护进程的启动或重载路径；
- 导入器、反序列化器、备份恢复器、配置解析器；
- 权限文件、路由映射、缓存或模板索引。

候选必须同时给出：根可控或经前置绕过可写、名称/扩展名能保留、最终路径进入消费者、加载/触发条件。缺一跳写入 `partial` 或转交缺口；不得把孤立可写目录升级为代码执行。

### 4. 排除与收口

无命中时分别登记：无可控根、根不可达、名称被规范化或映射、解包拒绝路径/链接、最终路径不由消费者加载。归档条目与普通上传作为不同 `point_id` 输出，互不合并；行为验证仍交 `dynamic_prober`，配置入口绕过交 `auth_auditor`/`bypass_tester`。
