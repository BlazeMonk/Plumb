---
title: "机器触发验证误判与自检"
doc_class: "pitfall"
owner: "review_attack_validator"
must_read: true
source: {kind: "manual", ref: "AGENTS.md;expert_io_contracts.md §4.2;expert_module_catalog.md §3.2", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "stage", match: "eq:S14"}
  misjudge_signals:
    - "没有复位确认或环境指纹就执行"
    - "只执行触发动作，缺少 baseline 或有效凭据对照"
    - "把一次失败、一次超时或一次无效响应写成 no_on_target"
    - "把 harness 自身网络、客户端日志或宿主机枚举误当目标机信号"
    - "把任意脚本输出当 marker，而不是与 point 动作绑定"
    - "把其他 point 的 replay 结果推广到本 point"
    - "读取了源专家或前序复核结论叙事"
    - "没有原始 runlog 就下 yes_on_target 或 no_on_target 结论"
    - "跨 target_ref 或 lab_instance_ref 复用同一次观察"
    - "结论缺缺口登记，直接进入 achieved"
  contrast_ref:
    - "experts/review_attack_validator/methodology/investigation_protocol"
    - "experts/review_attack_validator/techniques/applicability_matrix"
    - "dynamic_prober"
    - "env_restorer"
    - "review_falsifier"
    - "review_reanalyst"
    - "review_oracle"
    - "poc_author"
---

## 概述

本篇防止验证者把“操作了”当成“触发了”。必须真实机器、真实实例、真实差分、真实 marker、真实控制，才有结论。

## 下一跳

- [规程](../methodology/investigation_protocol.md) —— 三态判定线。
- [技法](../techniques/applicability_matrix.md) —— 观测信号。
- [阅读协议](../common/discipline/reading_protocol.md) —— 证据引用。

## 正文

| 族 | 可见信号 | 纠正动作 |
|---|---|---|
| 环境漂移 | target_ref、lab_instance_ref、指纹不一致 | 停止判断，交 env_restorer |
| 权限错位 | 未验证 runner 白名单或自定工具 | 用授权 runner，不越权 |
| 控制缺失 | 只有触发面，缺少基线或有效凭据对照 | 补对照或降为 unknown |
| 假触发 | 响应或日志来自工具本身、宿主机或与本 point 无关 | 建立 point-bound marker |
| 假否定 | 一次失败就断言不触发 | 至少三次重放，必要时写 unknown |
| 结果漂移 | 每轮 marker 都不一样，或三面不稳定 | 重新核对路径或降级 unknown |
| 结论越界 | no_on_target 写成绝对不可利用或跨环境否定 | 明确“仅当前 target_ref 的机器” |
| 分母漂移 | 使用其他 point 的 replay 结果替代本 point | 以 point_id 为准 |
| 证据缺失 | 无 runlog 或结论无法回溯 | 该 point 只能 unknown |
| 越权表态 | 判级、出链、改 PoC 或合并结论 | 交给相应专家 |

每次交付前都要核对以上各条；不满足时只能 partial、blocked 或 unknown，不得提交为 achieved。
