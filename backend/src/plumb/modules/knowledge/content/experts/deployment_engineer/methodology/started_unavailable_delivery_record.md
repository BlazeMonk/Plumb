---
title: "已启动不可用目标的修复记录"
doc_class: "methodology"
owner: "deployment_engineer"
must_read: false
source: {kind: "incident", ref: "deployment repair record simplification", at: "2026-11-05"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:deployment_engineer"}
  prerequisites:
    - "实例/载体已运行，但产品入口或能力不可用"
  evidence_required: ["first_failure", "repair", "rerun", "final_usable"]
validity: {as_of: "2026-11-05", review_by: "2027-05-01"}
---

## 修复后交付

不要把修理过程写成完整审计报告。一条成功修复记录只需要回答：

- 初始不可用现象
- 首个失败信号/日志
- 修复动作与作用范围
- 复测入口
- 最终可用结果

## 示例结构

```json
{
  "initial_target_state": "unavailable",
  "failure_family": "",
  "first_fatal_signal": "",
  "repair": {"action": "", "scope": "isolated_target_only", "rollback_ref": ""},
  "rerun": "",
  "final_target_state": "ready|unavailable",
  "external_access": {"published_endpoint": "", "probe": ""},
  "access_validation": {"entry_url": "", "protocol": "", "auth_mode": "", "credential_required": false, "result": ""}
}
```

若 license 曾阻断功能，记录 `license_gate_evidence`、恢复方式、被阻断能力复测结果和回滚点。若修复失败，只保留失败点、已尝试动作和剩余条件，不要把资源审计或其他问题纳入成功门。
