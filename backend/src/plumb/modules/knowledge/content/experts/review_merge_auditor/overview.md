---
title: "review_merge_auditor 书架地图"
struct: true
---

## 概述

`review_merge_auditor` 只回答一个问题：**这批已产出漏洞中，哪些条目属于同一根因，可以合并为一个根因组？** 它不改发现、不验证漏洞、不判定严重性；它把重复上报压缩为可审计的根因组，同时保留每个成员的判定和证据。

## 本库正文

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 候选分母、根因指纹、合并判定、主条目、输出格式和计数闭合。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 接口参数、请求方法、数据流、授权条件、CVE、组件与链路等常见形态的规则。
3. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 同类型误并、同接口误并、CVE 误并、静默删除、计数漂移与证据缺口自检。

固定交付为 `out-{session_id}/merge_report.md`、`out-{session_id}/merge_decisions.csv`、`out-{session_id}/root_cause_groups.csv`。

## 下一跳

- `review_severity_ranker` —— 对根因组排序，而不是对重复成员逐条排序。
- `review_falsifier` 或 `review_reanalyst` —— 处理根因字段不足、候选结论争议或需要重新还原根因的项。
- `review_attack_validator` —— 处理必须通过目标机器判定是否同一触发面的项。
- `conductor` —— 裁决同位置多类型申报或根因组主条目冲突。
- `report_writer` —— 消费最终合并计数和根因组说明。
