---
title: "完整部署 Profile 与一次性官方 Bootstrap"
doc_class: "methodology"
owner: "deployment_engineer"
must_read: false
source: {kind: "incident", ref: "partial-profile rerun waste and schema-ledger divergence", at: "2026-11-22"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:deployment_engineer"}
  prerequisites:
    - "TaskPack/材料中包含多个官方安装 profile，或官方 launcher/config schema 可提供组件、schema 与初始化语义"
  stop_conditions:
    - "官方完整 profile 所需材料、凭据或依赖输入缺失 -> blocked"
    - "同一完整 bootstrap 在输入闭合后失败，且无新证据 -> blocked/partial"
evidence_required:
  - "profile_selection_evidence"
  - "bootstrap_contract_evidence"
  - "profile_clean_state_evidence"
  - "bootstrap_completion_evidence"
  - "schema_profile_coherence_evidence"
  - "required_entry_access_evidence"
validity: {as_of: "2026-11-22", review_by: "2027-05-01"}
---

# 完整部署 Profile 与一次性官方 Bootstrap

## 原则

对复杂产品，**新部署默认选择官方材料声明为完整产品形态的 profile**。该 profile 应一次性包含目标产品运行所需的官方组件、feature/schema、初始数据和首启配置，并交给产品自带的 bootstrap 一次性完成。

这不是安装所有可选项的同义词。完整 profile 的边界必须来自官方材料：完整产品包、one-box/all-in-one/complete profile、任务绑定的 target deployment profile 或 launcher 的必选组件集合。

## 执行规则

1. 启动前做 profile selection，并记录：
   - 候选 profile 名称与来源；
   - 官方组件/feature/schema 差异；
   - target deployment profile 的 required 组件分母；
   - 为什么选择该 profile 支撑当前研究目标。
2. 存在与目标制品配套的完整 profile 时，新部署必须选择它。不得为了“看起来更快”默认使用 minimal/partial/core profile；该类 profile 只允许作为受控诊断手段。
3. minimal/partial profile 可以作为诊断结果输出，但不得直接交付 `runtime_status=ready`，除非官方文档和 target profile 证明被省略模块对本目标确实 optional/not_applicable。
4. 完整 profile 的数据库、缓存、初始化、迁移、租户、admin 和种子数据必须交由同一个官方 bootstrap 执行。禁止先跑 partial bootstrap，再手工补建缺失 schema、provider 或数据来冒充完整 bootstrap。
5. 已出现 partial 状态污染时，不得把 schema ledger 当作唯一事实。若 ledger 标记 schema 已安装而运行时仍查询缺失表，或 required feature 对应 schema/provider 不存在，先判定 profile coherence 失败。
6. profile coherence 失败的修复路径是**干净重建完整状态**：停止唯一旧 runtime，清理本次隔离栈中的产品数据库/实例状态，使用完整 profile 和官方 one-shot bootstrap 复跑，然后验证 required 入口。不要在污染状态上继续等待、重启或手工修补。
7. 官方 bootstrap 执行前必须闭合 prerequisite inputs。`create/recreate/migrate/provision` 等动作会改变身份角色；installer/bootstrap identity、产品初始 admin、依赖 admin 和 runtime identity 不能互相冒充。输入缺失时登记 blocked，不进入反复重启循环。
8. 官方 bootstrap 的常规依赖（如数据库、缓存、目录、身份、配置模板）属于完整部署栈的一部分，不是默认的“外部输入”。若目标制品要求一个数据库/缓存等独立服务，而任务契约没有明确提供外部实例，专家必须在同一隔离栈内选择官方文档或制品 metadata 声明兼容的独立依赖实例，纳入同一部署栈，并把本实例的连接参数写回产品官方配置，再执行完整 bootstrap。只有以下情形才登记为外部输入：制品材料要求使用客户或 SaaS 专属数据库、universe secret 不可本地生成、或 task 明确禁止在本栈内启动依赖服务。
9. 一次性 bootstrap 的生命周期必须由官方 launcher 拥有。宿主只做有界探针和证据采集；探针超时不等于 bootstrap 失败，产品 `--timeout` 不替代宿主调用预算。
10. 成功回执必须同时包含：
   - 当前实例/当前启动版本的 bootstrap/initializer 正常退出、官方完成回执、或进入官方 ready 状态；重启后的端口可用性不能替代该完成信号；
   - schema/profile 台账与运行时 required 对象一致；
   - 无当前初始化 fatal；
   - required 入口和真实访问验收通过。
11. profile 选择与 `profile_mode=complete|partial_diagnostic|not_applicable` 保存在部署过程记录中；partial profile 不得让 `deployment_result.json.installation_completed=true`。

## 误判防范

- 容器已监听一个管理入口，不能证明完整 profile 已完成；登录成功也只能证明入口 contract，不能证明 bootstrap completion。
- 登录、依赖健康、bootstrap 输出等过程证据不进入部署交付文件；最终只提交 `deployment_result.json`，并保持 `artifact_refs.length=1`。
- 数据库有一部分表，不能证明目标 schema 都已安装。
- “没有随包提供外部数据库”不是 blocked 理由；若能在本隔离栈启动一个官方兼容 instance，就必须先纳入栈内并用完整 bootstrap 闭合。
- schema ledger 有版本记录，不能覆盖运行时缺失表的事实。
- 手写 CREATE TABLE/INSERT 成功，不能证明 provider/schema 初始化完成。
- 复用一个旧 partial 环境再补依赖，通常比一次完整 bootstrap 更慢且更易漂移；不得把这种返工作为默认效率优化。

## 收口

新部署验收前必须回答两个问题：

1. 本次是否选择了官方完整 profile，并由官方 bootstrap 一次性初始化？
2. 当前 profile 分母中的 every required component/entry/schema/dependency 是否一致且可用？

任一问题无法证明时，`runtime_status` 只能是 partial/blocked，不得 ready。
