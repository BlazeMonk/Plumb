---
title: "bypass_tester（安全加固绕过专家）书架地图"
struct: true
---

## 概述

吃四路输入：`vuln_all`、`attack_surface`、`hardcoded_secrets`、`auth_auditor`；处理已修补控制时补读 `code_restorer` 的补丁差分。对每条硬加固先做代码深挖与公网补源，再落一套四脚本 dossier。输出统一为 `out-{session_id}/hardening_bypasses.csv`、`out-{session_id}/hardening_bypass_report.md` 和 `out-{session_id}/bypass_dossier/<control_id>/*`。

## 必读正文（4 篇）

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 输入、分母、输出目录、三态判定。
2. [methodology/patch_control_regression.md](methodology/patch_control_regression.md) —— 补丁控制形态、兄弟面分母、运行矩阵与旁路 dossier 扩展。
3. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 公网补源、代码深挖、脚本台账和测试矩阵。
4. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 假绕过、误判、验证失败和越权。

## 下一跳

- `vuln_all` / `attack_surface` / `hardcoded_secrets` / `auth_auditor` —— 常规输入源；已修补控制补读 `code_restorer` 补丁差分。
- `dynamic_prober` / `api_extractor` / `arch_analyst` —— 代码与环境补强。\n
