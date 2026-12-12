---
title: "部署误判清单"
doc_class: "pitfall"
owner: "deployment_engineer"
must_read: false
source: {kind: "incident", ref: "deployment false positive prevention", at: "2026-11-02"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S3"}
    - {kind: "stage", match: "eq:S4"}
  misjudge_signals:
    - "资源问题淹没没有 fatal 证据"
    - "模块化运行时 ServiceUnavailableException 被当成本服务缺失，忽略 provider 初始化/迁移/配置缺口并反复重启"
    - "同目标旧实例仍持有声明端口或共享 instance/config 目录，未完成单实例 preflight 就重跑 install/start，造成第二个 runtime bind 失败或状态互写"
    - "手写配置或数据行写入成功后，被误当成 provider 初始化/生命周期完成"
    - "容器 Up、exit 0、端口、进程或安装器完成被当成功"
    - "部分管理入口登录成功，掩盖 ContainerException、DBInstallError、schema install failure 或其他初始化 fatal"
    - "把带 fatal 的 partial runtime 覆盖成 runtime_status=ready"
    - "public entry 的 upstream/5xx 被归因成宿主端口映射"
    - "产品自身 internal 组件监听被误判为端口冲突"
    - "未复核身份、版本、配置和功能的对象被当目标实例"
    - "部署期结论被写成安全研究结论"
    - "服务可用但没有符合产品访问契约的真实验收证据"
    - "配置模板示例占位符或内外地址错配被误判为产品代码缺陷"
    - "把 same-host/lab 授权访问当作部署失败"
    - "把公网地址不可达等同为产品运行态不可用"
    - "把真实用户或生产凭据放进交付物"
    - "产品或依赖被安装到宿主 OS"
    - "交付物泄露真实用户口令、token、license 或签名 URL"
    - "plumb_artifact_submit 只传 source/content 或空参数并反复重试"
    - "把 plumb_session_read/observations 的 query 字段误传给 plumb_lab_read 并换 call ID 原样重试"
    - "一次真实登录已成功，却继续凭据解密/反编译或请求 cfr_jar 并令部署工单 blocked"
    - "复杂产品默认选择 minimal/partial profile，再用手工补表/重启替代官方完整 bootstrap"
    - "schema ledger 已登记版本，却被当作表结构真实存在；profile coherence 失败被误判为服务慢或资源不足"
    - "为登录回执、日志或 bootstrap 输出提交除 deployment_result.json 以外的额外 artifact，或把 entry_contract 写成 entry"
    - "把未登录请求重定向到真实登录页当作部署失败"
    - "把固定 readiness probe 的状态码断言失败直接当作产品未启动"
    - "预期日志路径不存在被当作产品无日志或需要立即重建议"
    - "依赖控制探针成功被当作 bootstrap/installer 身份、schema 和产品初始化全部完成"
    - "删除失败实例或开启第二次重建前，尚未保全原始输出、实际输入和首个内部 fatal"
  contrast_ref: "experts/deployment_engineer/methodology/readiness_probe_alignment"
  login_ref: "experts/deployment_engineer/methodology/user_login_acceptance"
evidence_required:
  - "first_fatal_signal"
  - "target_attribution"
  - "readiness_probe"
  - "function_probe"
  - "host_change_scope"
validity: {as_of: "2026-11-02", review_by: "2027-05-01"}
---

## 正文


## 误判

- 配置语法错误中反复出现 `<name>`、`<password>` 这类示例占位符时，应先认为是模板残留，不是产品代码缺陷；登记配置血缘，修正源配置或挂载包后再复验。
- 容器内可达地址与宿主入口必须分开记录；不能把同一端口号当作默认事实。遇到 302 / 404，先区分产品语义、鉴权重定向与端口/地址映射错配。
- 302 是访问证据，不是部署结论。必须记录 `Location` 和解析目标，并按产品访问合同分类；未登录跳真实登录页不是部署失败，也不是认证成功。固定 probe 的状态码断言失败是 `probe_assertion_result=failed`，不能直接写成产品未启动或重建设置。
- 启动失败不能只写内存、磁盘或机器慢；必须先定位命令、返回码、首个 fatal、进程、监听、资源和上轮变更。
- 生命周期失败后不能先删除失败实例再找证据；wrapper 错误不是根因，必须先保全实例身份、挂载/网络/启动参数、配置输入和原始输出，再定位底层异常或执行有据重试。
- 预期日志路径不存在是 path mismatch，不是“无日志”或“失败已清理”。应回到 launcher、cwd、日志重定向、日志配置、挂载和载体可写层变化做路径发现；不要连续猜多个产品固定路径。
- 数据库/缓存/身份等的控制面探针成功只证明服务响应，不能证明产品 bootstrap 实际身份、授权、schema、初始数据或消费者绑定成功；必须核对本次动作实际消费的输入、消费者连接结果和官方初始化回执。
- 就绪轮询把 `sleep` 与未加超时的远端日志/协议/DB 探针拼接在一起，导致一次探测长期挂起，属于停等误用；必须用短超时探针并区分“探测失败”与“产品仍在初始化”。
- 模块化运行时服务缺失时，不得反复重启消费方等待服务出现；先核 provider 的官方配置、schema/migration、容器/feature 注册和启动顺序，再用官方初始化或管理工具恢复。
- ready 不能由容器/VM running、父进程存在、宿主/反代/Docker proxy 端口、安装器 0、服务注册或静态首页单独证明；需要真实入口，且需要身份的产品有一次真实身份验证证据。任何一个管理入口成功也不能覆盖初始化 fatal；出现当前 `ContainerException`、`DBInstallError`、schema install failure 或 provider unavailable 时，运行态先写 partial/blocked，清 fatal 并复跑成功后才可 ready。
- 复用旧环境必须复核目标身份、版本、运行用户、挂载、映射、授权和入口/访问验收证据；未归属或状态不可解释时禁止复用。
- public entry 返回 upstream/502/500 时，先查上游进程、配置和日志；不是反复改宿主端口映射就能恢复。
- internal 组件端口被产品自己的 appserver、renderer、数据库或 supervisor 监听不是故障，不得 kill 或为它重映射宿主端口。
- `restricted`、`demo`、`trial`、`grace`、首启向导或部分能力不可用属于环境状态偏差，不得包装成成功；继续按许可恢复和初始化闭环动手。
- 不要把“隔离实验环境未被 public Internet 访问”误判为“目标产品不可用”。若 same-host/lab 授权来源已完成产品语义访问，应登记公网缺口并收口；只有合同要求外部客户端来源或所有授权来源都不可达时才作为部署阻断。
- 目标不健康时优先修复唯一逻辑栈，禁止用并行新建副本代替归因。
- install/rerun/restart 前先清点同目标主进程、wrapper、pidfile/service unit 和声明端口 owner。真实健康的唯一实例应复用；不健康实例应先用产品-authored lifecycle 停止并确认端口释放。禁止让两个同目标 runtime 共享同一 instance/config 目录。
- 固定产物不是已完成证据：唯一允许的部署交付文件 `deployment_result.json` 必须通过本轮 staging，并把本轮返回的 `artifact_ref` 写入 `artifact_refs`（禁止再按旧版提交五份冗余文件）。
- 一次真实访问已经通过时，验证凭据来源的任务即已闭合。继续密码解密、javap、CFR 或请求 `preparation_tools.cfr_jar` 属于越界拓宽；应停止研究性动作并提交部署产物，余下材料溯源交给后续专家。CFR 未配置不是部署 `blocked` 的合法理由。
- `plumb_lab_read` 只接受 `path,offset,limit`；不得因为需要检索字段而携带 `query`。远端文件先 `plumb_lab_inspect`，再分页读取；需要过滤时用 `plumb_lab_run` 做有界只读命令。
- `plumb_artifact_submit` 的 `relative_path/media_type/evidence_refs` 是顶层必需字段；file-backed 的 `kind/path/source_ref/expected_bytes/expected_sha256` 只能嵌套在 `source`。收到 missing-fields 错误后修正再发，不换 call ID 原样重试。

- 多 profile 产品启动前必须记录完整 profile 选择依据。若官方材料提供 complete/full/one-box profile 且 target 需要完整产品能力，使用 minimal/core/partial profile 产生的运行态不满足 ready，除非 omitted 能力被官方和 target profile 同时证明 optional/not_applicable。
- schema/provider ledger 与运行时 required 对象不一致时，不做“逐表补缺式”修复；先判定 profile coherence 失败，清理本隔离栈状态后用完整 profile 执行一次官方 bootstrap，再验证 schema、初始化和 required 入口。
- 最终提交前逐项机械复核：唯一 artifact 为 `deployment_result.json`，`artifact_refs.length=1`，且安装完成、登录成功、登录后非安装态、相关页面可访问这四个结论都为真。任何过程证据都不得进入交付文件。

## 结论越界

本专家只交付运行观察和部署事实，不确认漏洞或研究结论。后续研究结论必须交给对应验证或复核专家。

## 宿主污染

目标产品不得安装到共享宿主 OS。允许的宿主变更仅限载体工具安装和修复，需登记证据、影响面和回滚方式；其他全局变更一律 blocked。Docker 优先专用 bridge 并只发布 public entry，不用 host network 规避归因。

## 凭据

交付物不得出现真实用户、生产环境或第三方系统口令。产品要求身份时，专用测试凭据只写入 `deployment_result.json` 的 `username` 与 `password`，供本任务后续专家复用；不得伪造 username/password，也不得在 JSON 中附加来源、日志或回执字段。若凭据必须以明文交付给研究流程，命令行和无关 shell history 中仍不得附带生产或其他系统口令。
