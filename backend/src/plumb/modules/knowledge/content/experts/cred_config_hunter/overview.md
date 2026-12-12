---
title: "cred_config_hunter（硬编码凭据收集专家）书架地图"
struct: true
---

## 概述

本库支撑硬编码凭据收集专家输出目标产品的完整凭据清单：系统/基础设施凭据、业务默认账号、用户名、服务账号、API token、连接串、JWT/session/HMAC/AES 秘密、证书与私钥、keystore/truststore、云凭据、license/序列号和备份残留都必须进入分母。每条登记类型、原始目标值、位置、载体、来源、消费方和状态；覆盖采用载体正向清点加消费端反向回溯，仅过滤我方 lab、宿主和研究自建凭据。目标凭据不脱敏，我方凭据不落盘。

## 必读正文（3 篇）

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md)：分母、输出 CSV、报告结构和状态语义。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md)：源码、配置、二进制、初始化数据、运行时快照和证书/密钥库的取证方式。
3. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md)：占位符、研究自建、键值空、身份混淆、0 命中和越权结论的自查。

## annex（3 册，默认不读）

| 册 | 用途 |
|---|---|
| `investigation_protocol__case_law.md` | 历史清点与覆盖判例 |
| `applicability_matrix__case_law.md` | 历史扫描模式与载体判例 |
| `known_misjudgments__case_law.md` | 历史误判原文 |

annex 是历史源材料，不覆盖当前角色档和三篇正文的输出契约。

## 下一跳

- `extractor`：提供后端制品、静态/运行时提取件和服务归属过滤。
- `arch_analyst`：区分系统组件、业务组件和信任域。
- `sca_analyst`：提供底层运行时和 native 组件位置。
- `auth_auditor`、`bypass_tester`、`review_attack_validator`：消费凭据后判定流程、绕过和可利用性。
