---
title: "补丁控制旁路回归"
doc_class: "methodology"
owner: "bypass_tester"
must_read: true
source: {kind: "external", ref: "public technical reports reviewed 2026-10-28; generalized root-cause patterns only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:bypass_tester"}
    - {kind: "artifact_signal", match: "eq:patched_or_hardened_control"}
  not_applies:
    - {kind: "artifact_signal", match: "eq:unpatched_only_no_control_available"}
  prerequisites:
    - "原候选、原证据、补丁后目标和补丁差分可得；未修版本可得时优先提供"
    - "Auth/hardening map、路由/派发图和运行态环境可读"
  stop_conditions:
    - "无补丁版本或无法配对 -> only_patched_regression，写入 restraining condition"
    - "差分只改文档文案且无控制行为 -> control_absent 或 not_applicable"
    - "运行目标漂移或 baseline 不可复测 -> inconclusive，不写 bypassed"
  neighbor_boundary: "code_restorer=补丁差分 | auth_auditor=目标专属方案 | dynamic_prober=单元验证 | 本档=授权 lab 中的兄弟面回归与三态结论"
evidence_required:
  - "old_and_new_target_ref"
  - "patch_differential_ref"
  - "control_denominator"
  - "sibling_variant_matrix"
  - "baseline_and_patch_negative"
  - "bypass_run_and_differential"
  - "residual_controls"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "已引入平台可用性/安全控制补丁、热修、WAF 规则或临时缓解的授权目标"}
---

## 正文

### 1. 从代码重建控制族

先从补丁差分归纳控制的真正不变量，不按公开文章措辞命名：

| 控制形态 | 典型证据 |
|---|---|
| 全局不变量 | 同一 dispatcher/token/parser 层统一校验所有页、操作和编码 |
| 单目标规则 | 只对一个 handler、参数或字符串形态加判断 |
| 临时清单 | denylist、路由注释、WAF 匹配、手工补丁或规则更新 |
| 配置封闭 | 开关、规则作用域、目录或配置文件控制入口 |

必须记录控制代码位置、调用链和被控制的原 `point_id`。

### 2. 兄弟面分母

用代码推导下列替换轴，每次只改一个轴：

1. 同一根入口下的其他 page/form/component/event/service；
2. 同一目标的其他 method、路径形态、消息字段或对象版本；
3. URI 编码层数、分隔符、大小写、尾缀、扩展名、multipart 层；
4. 同一逻辑的本地/远端、明文/封装、体/header、同步/异步入口；
5. 恢复后的 lifecycle 阶段、setup、迁移、导入导出和升级状态；
6. 相同配置控制的相邻文件、规则作用域或 include 树；
7. 新装配的回调是否被外层 dispatcher 或重定向吞掉。

禁止把兄弟面理解为所有字符串组合；每个变体必须来自差分、路由/派发图、合同或运行配置。

### 3. 运行矩阵

1. 未修补或原候选：证明原路径仍有效，作为阳性对照；
2. 修补目标原候选：应当被拒绝，这是补丁负例；
3. 每个兄弟变体：baseline、candidate、service marker；只改控制相关轴；
4. 补丁存在但 control 只在非 canonical 分支时，记录真实生效配置；
5. 保存运行目标指纹、差分脚本输出与原始证据链。

一个兄弟面成功则生成新 dossier，并把控制分母重算一次；不要把旧控制清单继续当完整分母。

### 4. 输出

沿用既有 `bypass_dossier/<control_id>/` 与四个脚本；`code_analysis.md` 必须新增 `patch_control_regression` 小节，列旧差异、控制形态、兄弟面分母、闭表与残余控制。若无任一变体绕过，明确写全部兄弟面已测并记录补丁不变量证据。
