---
title: "合规检查矩阵"
doc_class: "technique"
owner: "report_compliance"
must_read: true
source: {kind: "manual", ref: "methodology/investigation_protocol.md", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:D"}
    - {kind: "stage", match: "eq:reporting"}
  prerequisites:
    - "报告三件套可读"
    - "运营者披露边界和终稿人工确认规则可读"
  falsify_by: "任一输入缺失、扫描命令不可复算或规则无法追溯到运营者约束时，不适用检查，写 blocked 或 partial。"
  failure_modes:
    - "只检查格式而漏敏感信息"
    - "零命中未做阳性对照"
    - "用风格猜测作者"
    - "把合规任务扩展为改稿或发送"
  evidence_required: ["lint_run_record", "hit_ref", "gap_list"]
validity: {as_of: "2026-10-26", review_by: "2027-04-26", target_range: "最终报告与对外披露前审查"}
---

## 概述

本矩阵给出六类规则的可执行检查法。每条规则必须记录命令口径、命中位置、证据引用和建议；不能机械核验的项目写不可核，不主观赋分。

## 下一跳

- [合规审查规程](../methodology/investigation_protocol.md) —— 输入输出与六类规则。
- [合规误判](../pitfalls/known_misjudgments.md) —— 假 pass、silent pass 和规则扩大化。
- [交付纪律](../common/discipline/delivery_discipline.md) —— 零发现和覆盖说明。

## 正文

### 1. 执行方

`[K]` ＝ kernel 装配输入、判定门禁、处理修订与终态、登记冲突并执行熔断。

`[本]` ＝ 本专家只读报告与引用，并写入本档 `out-{session_id}/` 合规审查结果；不改正文、不代写终稿、不外发、不做研究验证。

### 2. 检查矩阵

| 规则族 | 检查法 | pass 条件 | 失败处置 |
|---|---|---|---|
| 语言边界 | 检查双层章节（6 节总览 + 12 节逐洞报告）、未解释缩写、过度断言和读者身份 | 可理解且无夸大修辞 | 标行并给替换文案 |
| 个人信息 | 扫描姓名、邮箱、电话、客户名、安装商、主机管理信息 | 对外件无未脱敏可识别信息 | 标位置并给占位符建议 |
| 我方秘密 | 扫描实验账号、口令、token、会话、Keychain、实验 IP、工具路径 | 无我方秘密；探针不落盘 | fail 并要求回修 |
| 披露时序 | 拉取修复、公告、致谢与受影响状态，逐结论比对 | 公开状态满足披露边界 | 移交披露协调；不能审 pass |
| 来源声明 | 核对“人工撰写”声明与生成稿谱系记录 | 终稿可追溯到人工并区分生成材料 | 声明不可核；不做 AI 判断 |
| 结构引用 | 解析报告 JSON、引用路径、行号、状态枚举和禁止字符串 | 输出结构与引用可复算 | 标不可解析项并回 report_writer |

### 3. 零命中与输出

零命中必须同时满足：分母对象数大于零、扫描参数可解释、同一批次存在阳性对照。否则只能写不可核，不能写 pass。

输出 `compliance_review.md` 与 `lint_results.csv`。CSV 每行只表示一个规则对一个位置的判定；总体结论来自行表聚合，不得凭印象覆盖表结果。
