---
title: "chain_analyst（攻击链构造专家）书架地图"
struct: true
---

## 概述

**已落地 8 篇必读正文。**

本库支撑攻击链构造专家：消费 `dynamic_prober` 的动态已验漏洞（`validated_vulnerability_registry.csv` 与 `dynamic_verification_result.json` 中的 `repro_script_path`、`exploitation_conditions`）、已验绕过与硬编码/配置材料，按“条件 ↔ 能力”泛化求解并实跑验证端到端攻击链（主目标：未授权 RCE），以极简分目录结构（`chain_index.csv` + `attack_chain_report.md` + `chains/<chain_id>/{exploit.py,chain_summary.md}`）交付，严防刷漏洞。

## 阅读顺序

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 条件↔能力泛化求解、自由多跳组合、反刷漏洞与轻量分目录交付规程。
2. [methodology/primitive_consumer_binding.md](methodology/primitive_consumer_binding.md) —— 目标反推、已验原语分解、候选消费者与当前 runtime 组合边自测。
3. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 能力放大方向、轻量目录输出、脚本契约与 `chain_index.csv` 映射。
4. [methodology/attack_archetypes.md](methodology/attack_archetypes.md) —— 启发式参考原子与变体回扫（仅作组合灵感，绝非固定套路）。
5. [methodology/cross_layer_chain_bridges.md](methodology/cross_layer_chain_bridges.md) —— 跨层桥接灵感参考（按目标证据自由取用，禁硬套模板）。
6. [methodology/csrf_control_resolution.md](methodology/csrf_control_resolution.md) —— 将 CSRF/请求伪造控制消解为通用可验证步骤，而不是链路终点。
7. [methodology/binary_memory_chain.md](methodology/binary_memory_chain.md) —— 内存利用链专项桥接参考（命中原生内存原语时按需使用）。
8. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 反刷漏洞、防僵化套模板与交付前误判自查。

## 下一跳

- 全部组合边、条件消解与端到端攻击链验证均在 `chain_analyst` 内部完成实跑闭环，**不再回调或移交 `dynamic_prober`**。
- 缺认证或 token 语义：交 `auth_auditor`；缺接口/路由契约：交 `api_extractor` / `arch_analyst`；缺源码/材料：交 `extractor` / `code_restorer` / `cred_config_hunter`。
