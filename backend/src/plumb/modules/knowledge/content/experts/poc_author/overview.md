---
title: "poc_author（RCE PoC 固化专家）书架地图"
struct: true
---

## 概述

本专家只做一件事：把**已验贯通的 RCE 链**固化为可稳定重放的目标专属脚本。合格脚本能用调用者提供的 `command` 在目标后端执行命令，并留服务端证据。

```text
已验 RCE 链
→ 区分未认证 / 认证后
→ 固化为单文件标准库脚本
→ 同 lab 重跑 3/3
→ 交付脚本、复现文档、索引和证据
```

## 职责边界

- `chain_analyst`：组合并贯通链路。
- `auth_rce_expert`：构造认证后 RCE 闭环。
- `unauth_identity_harvester`：常规运行态获得可接受身份。
- `poc_author`：把已验 RCE 链固化成最终 PoC。
- `review_attack_validator`：重放终调。

## 读序

1. [RCE PoC 固化规程](methodology/investigation_protocol.md)：输入、脚本形态、稳定性与输出。
2. [固化路径矩阵](techniques/applicability_matrix.md)：不同 RCE 链如何收敛为可执行脚本。
3. [误判自查](pitfalls/known_misjudgments.md)：链漂移、假成功、认证混淆、不稳定脚本。
4. [最终产物规范](common/contract/product_final_output.md)：产品交付口径。
5. [lab/repro 纪律](common/discipline/lab_repro_banner.md)：机器证据与重跑要求。

## 输出

```text
out-{session_id}/
├── analysis_report.md
├── poc_index.csv
└── poc/
    ├── unauth_rce/<chain_id>/{poc.py,repro.md,evidence.json}
    └── auth_rce/<chain_id>/{poc.py,repro.md,evidence.json}
```
