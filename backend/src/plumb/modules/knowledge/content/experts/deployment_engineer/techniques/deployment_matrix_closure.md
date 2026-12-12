---
title: "部署技法收口规则"
doc_class: "technique"
owner: "deployment_engineer"
must_read: false
source: {kind: "manual+incident", ref: "technique closure", at: "2026-11-05"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:deployment_engineer"}
  prerequisites:
    - "目标已按选定隔离载体开始部署"
  falsify_by: "隔离载体、授权入口或符合访问契约的真实验收无法证明产品可用"
  failure_modes:
    - "把 exit 0、容器 Up、端口监听或登录页 200 当 ready"
    - "未按产品访问契约完成真实访问或身份验证"
  evidence_required: ["carrier", "entry_probe", "access_validation", "license_state"]
validity: {as_of: "2026-11-05", review_by: "2027-05-01"}
---

## 收口

1. 选定的 Docker/QEMU 形态必须与材料、架构和官方 runtime 兼容。
2. 不需要为了双重保障反复重新执行安装；只有失败处依赖安装/配置时才复跑相关段。
3. 成功以最小可见能力为准：真实入口与符合产品访问契约的真实访问或身份验证。
4. license 阻断时按 `license_gate_recovery` 解锁后复测同一阻断能力。
5. 如果以上能力不存在或失败，交付 `partial/blocked`；不要延长成资源/证书/文档审计。
