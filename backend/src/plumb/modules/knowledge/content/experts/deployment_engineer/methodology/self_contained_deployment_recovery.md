---
title: "部署期自闭环修复"
doc_class: "methodology"
owner: "deployment_engineer"
must_read: false
source: {kind: "incident", ref: "generalized deployment failures", at: "2026-11-06"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:deployment_engineer"}
  prerequisites:
    - "部署失败证据可采集，且缺失件可在授权实验内补齐"
  neighbor_boundary: "deployment_engineer=启动、初始化、工具、依赖和入口修复；不为部署缺口另派专家"
evidence_required: ["failure_evidence", "repair_action", "rerun_result"]
validity: {as_of: "2026-11-05", review_by: "2027-05-01"}
---

## 定位

部署过程中出现的常规失败由专家自行修复，不回退 `predeploy_planner`，也不派 `env_doctor`。本档只在失败发生时使用；若隔离入口和符合访问契约的真实验收已经通过，不需要再用这里的错误凭据对照、功能巡检或资源诊断层继续延长部署。

## 修复规则

- **工具/基础系统**：Docker/QEMU、容器/VM 运行时、Java runtime、系统解包/网络/文本工具等“部署和启动必需工具”缺失时在授权机器上安装；能启动则继续，不要求全局系统审计。
- **研究/准备工具边界**：CFR/JD/Jadx 等反编译准备工具不属于部署必需工具。`preparation_tools.cfr_jar` 未配置时，不得自行安装目标/来源不明的 jar，也不得把 `capability_missing` 写成部署失败。若真实访问已成功，立即交付；若尚未成功，先按官方安装、初始化、重置和配置路径修复。
- **产品依赖**：优先使用产品内嵌 runtime、官方 launcher 和安装器声明的依赖；不要为每次探针复制完整产品目录。若完整部署需要一个独立数据库、缓存或身份服务，且没有指定外部实例，专家应在同一隔离栈内自行启动一个官方兼容实例，并把连接参数写入本次运行配置；这类常规依赖不是默认外部输入。
- **初始化**：首次安装或迁移失败时执行官方初始化、建库、向导或建号流程，复测相关入口。
- **生命周期**：产品需要 supervisor、CLI 或 launcher 启动时选择官方方式；入口可自动恢复即可，不要求 systemd 三件套。
- **端口/配置**：公开入口映射失败时改选本实例宿主空闲端口；internal 组件不需要纳入宿主映射。
- **License**：先确认是否真实阻断核心能力，再读取 `license_gate_recovery` 做本地恢复。

## 循环

对于一个新的失败信号，采集一个原始证据 → 尝试一个最小修复 → 复测被阻断能力 → 记录结果。每一轮都必须带来新的日志、资源、协议或配置证据；同一失败特征连续两轮修复失败后，停止扩大搜索和新建副本，输出 blocked/partial。若同一目标已有健康实例，修复其中一处，不用新建副本替代排查。

说明：在授权、材料、runtime 或目标制品确实不可获得时，才将结果标为 blocked/partial。其他缺项必须先完成职责内修复，不另派工单。
