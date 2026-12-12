---
title: "review_attack_validator 书架地图"
struct: true
---

## 概述

`review_attack_validator` 只回答一个问题：**在当前 target_ref 对应的那台机器上，指定 point 能否真实触发？** 它不做再分析，也不是 PoC 编写者；结论只能来自 factory 复位后可重复的真实运行观测。

## 本库正文

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 复位、重放、触发证据、对照差分和三态结论的判定线。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 依据回显、外带、落地、授权、进程、文件、链路等信号选定重放观测面。
3. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 假触发、假对照、环境漂移、凭据失效与观测错位的自检。

固定交付为 `out-{session_id}/trigger_report.md`、`out-{session_id}/trigger_verdicts.csv`、`out-{session_id}/replays/<source_expert_id>/<point_id>/{trigger_result.json,runlog.json}`。

## 下一跳

- `env_restorer` —— 供给 factory 复位确认。
- `dynamic_prober` —— 可提供 runner 计划与原始运行工件，但其 narrative 结论不进入本档。
- `review_severity_ranker` —— 消费条目化触发结果。
- `poc_author` —— 若需要固定可复用脚本，从本档证据后再接手。
