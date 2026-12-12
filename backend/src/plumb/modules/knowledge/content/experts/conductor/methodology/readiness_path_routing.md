---
title: "固定就绪验证失败归属与防往返"
doc_class: "methodology"
owner: "conductor"
must_read: true
source: {kind: "incident", ref: "generalized carrier readiness verification failure & deploy-first recovery", at: "2026-12-07"}
constraints:
  applies_to: [{kind: "stage", match: "eq:cross_stage"}, {kind: "expert_class", match: "eq:A"}]
  not_applies: [{kind: "expert_class", match: "eq:E"}]
  prerequisites:
    - "deployment_engineer 交付了固定 readiness 验证失败回执，或 dynamic_prober 交付了运行态功能前置缺口回执"
  stop_conditions:
    - "无法读取失败回执或实例标识时，恢复原 deployment 工单补取证"
  neighbor_boundary: "deployment_engineer=部署期工具、依赖、初始化、端口映射、首登改密稳态与运行态恢复 | dynamic_prober=消费 ready 环境复验候选"
evidence_required: ["probe_failure_receipt", "carrier_identity", "failure_class", "owner_decision", "runtime_prerequisite_receipt"]
---

## 正文

### 1. 失败归属（全部归 `deployment_engineer` 单主闭环）

readiness 失败不得随意升格为外部阻塞；以下五类全部归属并复用 `deployment_engineer`：
1. **验证路径不支持**：固定工具无法穿透 bridge/NAT/端口映射时，由部署专家补载体原生等价归因与服务身份校准。
2. **产品故障**：服务未启动、内部依赖未就绪、首次初始化/首登改密未完成或协议探针失败，由部署专家最小修复并重跑。
3. **载体能力**：Docker/Podman/QEMU 等基础载体工具缺失或损坏，由部署专家补齐复测。
4. **机器水位**：资源/磁盘/端口冲突异常，由部署专家采集证据、调整单目标实例或标记物理不可承载。
5. **运行态功能前置缺失（`CONDITION_BLOCKED`）**：基础入口正常但候选功能入口在授权与同容器来源等效不可达，由部署专家核查配置、官方 Feature 初始化与路由注册；静态在途工作照常推进，不被中断。

### 2. 派单与防循环纪律

- **首单强制部署先行（`adaptive` 模式硬纪律）**：存在授权实验机目标且 `RuntimeEnvState` 尚未进入 `completed_singleton_ports`（且部署未终态失败）时，Turn 1 **必须唯一派发 `deployment_engineer`**；禁止先派 `predeploy_planner`/`env_doctor` 热身，也禁止提前抢跑或同波混派 `extractor` 及任何静态研究单；
- 复用或恢复部署单必须携带失败回执、同一逻辑栈实例标识与最小修复目标，**不回退 `predeploy_planner`、不另派 `env_doctor`、不建空等待单**；
- 授权 same-host/lab 私网访问验收已通过时，公网探测 timeout/reset 只记 `public_entry_blocked` observation/open_item，**不得阻塞部署就绪**；
- 恢复完成并更新 `RuntimeEnvState` 后，通知 `dynamic_prober` 严格锚定新的真实监听地址复测（禁端口漂移）；若部署专家用证据证明该能力在当前产品形态不可启用，动态专家如实记阻塞/不可利用，禁止盲目第三轮重复探测；
- 只有制品、官方专属密钥、物理架构、授权或预算真实不可得时才置 `blocked`，并写明唯一可解除条件。
