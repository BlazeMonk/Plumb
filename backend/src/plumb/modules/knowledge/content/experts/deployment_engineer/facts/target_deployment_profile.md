---
title: "任务绑定的目标部署 Profile"
doc_class: "fact"
owner: "deployment_engineer"
must_read: false
source: {kind: "manual", ref: "product-neutral target deployment contract", at: "2026-11-21"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:deployment_engineer"}
  prerequisites:
    - "TaskPack、MaterialPack、profile 或既有 accepted delivery 提供目标事实与证据引用"
evidence_required: ["profile_ref:", "entry_binding_observation:", "lifecycle_owner_observation:"]
validity: {as_of: "2026-11-21", review_by: "2027-05-01"}
---

# 任务绑定的目标部署 Profile

`target_deployment_profile/v1` 是**本目标的机器可读部署合同**，不是通用专家知识库的一部分。所有产品名、路径、端口、凭据引用、launcher 组件与入口地址都必须来自 TaskPack/MaterialPack/既有 accepted delivery/current host observations。部署专家不得把单个产品的经验写入自己的 KB。

## 1. 输入优先级

1. 如果 TaskPack / accepted dependency delivery 提供了 `target_deployment_profile/v1`，以该 profile 为部署与验收分母；缺失字段记为 `unknown`，不得凭经验补齐。
2. 没有可用 profile 时，部署专家必须在启动前从 launcher、官方配置、安装文档与授权材料中产生**本轮** schema-valid profile 草案，并保存在当前会话工作记录中供执行与复核；不得生成额外部署交付文件：
   - 组件与角色；
   - 配置血缘；
   - lifecycle owner 与官方 action；
   - entry bindings；
   - readiness requirements。

   credential-role 预检不是 profile 顶层字段。它在当前会话过程记录中按实际选定官方动作登记：身份角色、适用性 `required|optional|not_applicable|unknown`、官方字段名/配置引用、已有凭据引用或官方默认/生成机制、消费时点、校验来源和当前状态。
3. 官方部署合同提取顺序是通用的：先读安装包内 README/install guide/launcher help/配置模板/首启输出；这些来源无法回答必需事实时，再用产品标识、版本和官方文档入口做最小公开检索。第三方博客、历史部署记忆或相邻产品材料不能替官方来源。模板为空本身既不证明 optional，也不证明缺失；必须结合本次实际选定的官方动作确认它的默认、继承、生成、集成认证或必填语义。该动作确实消费而有效输入无法获得时，才作为 preflight 缺口；官方会生成、继承或使用 workload identity/certificate/socket 等认证方式时，不得强行模板化成静态账号密码。
4. profile 只能覆盖当前授权目标与当前材料。发现 adjacent material 更完整时，不得混用；先把它声明为来源缺口并请求 host/Lead 处理，除非 TaskPack 已显式授权该来源并且在 profile 的 `artifact_refs` 中绑定。
5. profile 不存放明文凭据。任务明确授权、供当前隔离目标及后续研究复用的目标测试凭据，在真实登录成功后只交付到 `deployment_result.json` 的 `username` 与 `password`；不要申请当前不存在的宿主 secret-reference 工具。其他外部 secret、生产凭据和 lab 凭据不得随之交付。

## 2. Profile 的最小通用结构

使用 `plumb.contracts.target_deployment_profile.profile_example()` 或同构 JSON。核心字段为：

```json
{
  "schema": "target-deployment-profile/v1",
  "profile_id": "task-bound-profile",
  "revision": 1,
  "target": {
    "product_ref": "opaque-reference",
    "artifact_refs": ["authorized-material"],
    "version_evidence_refs": ["evidence"]
  },
  "components": [
    {"id": "product-component", "role": "product", "required": true,
     "identity": "authorized product runtime identity", "evidence_refs": ["evidence"]}
  ],
  "configuration_lineage": [
    {"id": "config-1", "source_ref": "authorized-material",
     "runtime_path": "authorized runtime path",
     "effective_evidence_ref": "evidence", "persistence": "verified"}
  ],
  "lifecycle": {
    "owner_kind": "docker|qemu|systemd|process|product-launcher",
    "owner_ref": "authorized-owner",
    "actions": {
      "start": {"command_authority_ref": "evidence"},
      "stop": {"command_authority_ref": "evidence"},
      "initialize": {"one_shot": true, "command_authority_ref": "evidence"},
      "health": {"command_authority_ref": "evidence"}
    }
  },
  "entry_bindings": [
    {"id": "product-entry", "component_ref": "product-component", "role": "product",
     "protocol": "http", "internal_address": "authorized internal URL",
     "external_address": "authorized client URL", "required": true,
     "readiness_refs": ["readiness-1"]}
  ],
  "readiness_requirements": [
    {"id": "readiness-1", "component_ref": "product-component",
     "kind": "protocol_semantics", "success_semantics": "product-specific semantic response",
     "required": true, "evidence_kind": "protocol_receipt", "timeout_s": 300,
     "failure_owner": "deployment_engineer", "evidence_refs": ["evidence"]}
  ]
}
```

## 2a. Bootstrap prerequisite input supplement

`target-deployment-profile/v1` 不支持顶层 `credential_roles`，未决输入也不得伪装成机器 profile 字段。它们只作为部署过程记录，不进入交付文件：

```json
{
  "target_deployment_profile": "...schema-valid profile object or profile_ref...",
  "bootstrap_contract": {
    "prerequisite_inputs": [
      {"role": "product-identity-or-installer-bootstrap-identity",
       "applicability": "required|optional|not_applicable|unknown",
       "input_ref": "official field, config key, or credential reference",
       "value_source": "credential-reference|official-default|installer-generated|inherited|integrated-auth|not_recorded",
       "consumed_by": "selected official action",
       "evidence_refs": ["evidence"]}
    ]
  }
}
```

不要把 `unknown` 直接填成 `false` 或 `not_applicable`；也不要强推一个额外管理员身份。先证明本次动作需要该输入，再证明当前授权 secret/官方默认/生成机制/集成认证或同一身份承担多角色成立。

## 3. 通用执行规则

- **配置血缘**：先绑 `source_ref → runtime_path → effective_evidence_ref`。修复必须记录最小 diff、应用回执与复验；未绑定 runtime path 前不得宣称持久配置已修复。
- **生命周期唯一 owner**：启动前清点同逻辑实例的既有主进程、wrapper、service unit、pidfile 与声明端口 owner。同一目标真实健康时 `reuse`；已归属且处于正常官方初始化阶段时继续观察或按官方路径续接；确认失败需重启或确需重建时才 `clean_then_start`；无法归属时 `blocked`。未 ready 本身不是清理依据，不得启动第二套 runtime 或绕开官方 lifecycle。
- **入口绑定**：区分 service listener namespace、internal address、published address 与 authorized client origin。依赖端口不计入产品 entry 分母；必需依赖必须由当前产品消费者成功使用。
- **Probe 能力对齐**：`plumb_lab_verify` 是局部探测，只覆盖 `systemd/process/docker host` 的端口/HTTP 原始证据，不验证初始化完成、许可、完整功能或业务语义。Topology 不受支持时保留原拓扑并提交 carrier-native 原始等价证据，不得为了通过 probe 而改用 host network。
- **Ready 分离**：profile 是预期，`env_state` 是观察结果。`runtime_status=ready` 只能由：初始化 completed/not_applicable、当前 fatal 消除、必需入口与访问验收通过、必要 dependency 被当前产品消费共同证明。
- **首装 credential role**：`create=true`、`migrate=true`、`create database/schema/tenant`、`provision first admin` 或同类 bootstrap 声明会改变 credential role。产品运行态账号可用于健康检查，不等于它自动拥有 installer/bootstrap 所需权限；同一账号是否可承担多角色必须由官方字段语义或运行证据决定。本次动作实际消费的每个 required input 必须有明确授权值、已有凭据引用、官方默认/生成/集成认证依据或 `not_applicable` 证据。空白模板字段、运行态账号可用或某个管理/健康端点返回成功，都不能单独替代 bootstrap identity。
- **失败分类**：`probe_unsupported`、`binding_mismatch`、`service_not_running`、`readiness_failed`、依赖未就绪、执行通道故障是不同分支；不得由单一状态码或 200 页面覆盖另一必需入口的失败。
- **修复循环**：无新事实、无纠正动作或无可测试假设时禁止重复建同等部署工单。同等失败必须引用新事实、修复动作或新的测试条件。

## 4. 与产物对齐

- target profile、credential-role 预检、入口分母和修复记录只保存在部署过程 observation / 会话工作记录中。
- 最终部署交付产物只有 `deployment_result.json`；它只包含服务器地址、账号密码和安装/登录/页面状态结论。
- 过程记录不得把旧部署文档包装成第六件 artifact，也不得要求 Lead 额外审核。
