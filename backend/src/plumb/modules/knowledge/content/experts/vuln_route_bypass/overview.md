---
title: "vuln_route_bypass（路由绕过专家）书架地图"
struct: true
---

## 概述

本库支撑 **路由绕过专家**（类 E）：对目标全部活跃挂载上下文，静态识别 Access plane 范围判定与 Dispatch plane 路由解析之间的语义错配，按 `mf01..mf12` 固定方法族矩阵交付 `analysis_report.md`、`coverage_matrix.csv`、`coverage_reconciliation.json` 与候选点包（含三形态 `.burp` 验证桩），交由 `dynamic_prober` 动态实测。本专家不以接口清单作分母，禁止发送目标攻击/探测请求、禁止修改目标状态、禁止宣称 `confirmed`（纯静态置信 `<= med`）、禁止自封 `achieved`。`annex/` 存只读历史判例原件（默认不读）；共享基座经 `common/`。

## 本库正文（7 篇；`facts/` 为空）

**推荐读序（与 `AGENTS.md` `reading_order_hint` 一致）**：开局必读 `docs/pitfalls/known_misjudgments.md`（唯一 `must_read: true`）与 `docs/techniques/middleware_uri_semantics.md`；需要详细合同/矩阵字段或专项分析时再按需查阅其余 5 篇。

1. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 通用误判与踩坑自查（`pitfall`，`must_read: true`）。覆盖归档盲区、工具误用、两波正交拆分、`mf02`/`mf03` 反直觉禁区、单形态复用、`W3-QA` 准出复核与 staged 打包预检 14 项红线。gate `gz` 断言源。
2. [techniques/middleware_uri_semantics.md](techniques/middleware_uri_semantics.md) —— 主流容器、网关与框架 URI 解析语义速查（`technique`，`must_read: false`）。沉淀 JVM/Servlet、反代网关及 Go/Node/Python/PHP 的原始视图 vs 派发视图默认解析差异，避免重复反编译第三方容器源码。
3. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 路由绕过方法族清点与收口规程（`methodology`，`must_read: false`）。定义双平面语义错配、Wave 0–3 全上下文摸排与建账流程、12 族四态覆盖矩阵与 0 命中否证条件。gate `g1`/`g2`/`g3`/`g9` 断言源。
4. [methodology/method_family_catalog.md](methodology/method_family_catalog.md) —— 语言中立的路由绕过方法族目录（`methodology`，`must_read: false`）。定义 `route_bypass_method_catalog`、`route_bypass_method`、`scope_crossing`、三形态验证桩、`chain.md`/`trigger.md` 字段与 staged 交付预检规范。gate `g8` 断言源。
5. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 路由绕过技法矩阵（`technique`，`must_read: false`）。定义三轴值域、十二招适用信号与 `falsify_by` 判据、三形态 `.burp` 验证桩与职责边界。gate `g4` 断言源。
6. [methodology/framework_dispatch_audit.md](methodology/framework_dispatch_audit.md) —— 嵌套派发与残留向导专项审计（`methodology`，`must_read: false`）。命中 page-in-page、form/event/component token 或残留生命周期向导时按需阅读。gate `g7` 断言源。
7. [methodology/apache_httpd_config_confusion.md](methodology/apache_httpd_config_confusion.md) —— 反向代理与 Apache HTTPD 配置混淆专项（`methodology`，`must_read: false`）。命中反代、`RewriteRule`、`Alias`、`ProxyPass` 或 `.htaccess` 时按需阅读。gate `g6` 断言源。

## 内置可复用脚本（`docs/scripts/`，经 `plumb_lab_stage_capability` 下发）

- `docs/scripts/route_surface_recon.py` —— Wave 0 通用只读摸排引擎（同步索引接口清单、磁盘与归档内配置、第一方高危门卫原语与中间件版本）。
- `docs/scripts/prepare_static_delivery.py` & `docs/scripts/static_audit_check.py` —— 交付规范化、基线核验与本地 `--preflight` 规则/广度告警自检。

## `annex/` 原件（3 册，默认不读）

`investigation_protocol__case_law.md`、`applicability_matrix__case_law.md`、`known_misjudgments__case_law.md`（仅在需要查阅历史判例对照时按需读取）。

## 下一跳

- `common/discipline/reading_protocol` —— 知识库阅读与引用纪律
- `common/contract/vuln_per_point_audit` —— 逐点六件套与三形态验证桩唯一正源
- `dynamic_prober`（动态验证承接）· `bypass_tester`（绕过三态判定）· `review_attack_validator`（重放与 `confirmed` 唯一通路）
- `vuln_http_protocol`（协议帧/头解析歧义）· `surface_mapper`/`arch_analyst`/`api_extractor`（暴露面与入口线索）· `vuln_code_exec`/`vuln_file_access`/`vuln_ssrf`/`vuln_admin_surface`（下游 sink 承接）
