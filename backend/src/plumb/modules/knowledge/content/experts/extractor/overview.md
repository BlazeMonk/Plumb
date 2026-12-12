---
title: "extractor 书架地图"
struct: true
---

## 概述

本库支撑 **目标 Web 服务完整后端提取与逆向**：运行时优先、静态仅补缺；依赖、软链目标与多目录层级一并闭环，产出 `out-{session_id}/analysis_report.md`、`out-{session_id}/extraction_manifest.csv` 与 `out-{session_id}/backend/{static,runtime}/` 成品树和服务归属、排除、覆盖清单；**禁止整盘拖取、目标内执行**。`annex/` 存原件(禁止`doc_class`、默认不读),基座经 `./common/`,角色档见同目录 `AGENTS.md`。

## 本库正文(3 篇;`facts/` 暂空)

**读序=规程 → 技法 → 踩坑**;穷举登记只在本文件。

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 提取规程:来源选择、服务归属过滤、原件固定、产物派生地位与墙登记(`methodology`,`must_read: true`)。1. 执行方与边界(两行 marker)、2. `ar:` 合格线(g1)与范围/排除证据、3. 原件哈希+七面、4. 交付包相对 `out-{session_id}/`、运行时只读提取与派生地位、5. 墙类型三值与三枚标记、6. 目标后端覆盖分母与 0 命中、7. status 选择器。gate g1/g2 断言源。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 服务边界判别、载体族工具落点、运行时快照路线与逐族证伪(`technique`,`must_read: true`)。1. 先定目标服务根,再按静态/运行时只读来源选工具(g3)、2. 载体七族落点、3. 墙型投影、4. 逐族证伪、5. 保真度面、6. 交接面。
3. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 提取误判:毁证、假阴性、范围混入与越权(`pitfall`,`must_read: true`)。1. 交付前自检(gz)、2. 十族误判：含整盘拖取、无据纳入、手动解包当运行形态、3. 姊妹档分界、4. 越权六禁。gate gz 断言源。

## `annex/` 原件(1 册,默认不读)

`investigation_protocol__case_law.md`(12778 B)。六段头齐(**置信度四值**);明文凭据只登 `<file:line>`。

## 下一跳

- [common/discipline/reading_protocol.md](common/discipline/reading_protocol.md) —— 读库纪律(rule 类)
- 承接方（交付经 kernel C1 中转，禁止档间直连）：vuln_* 静态类（按 technique_ref）、sca_analyst、arch_analyst。
