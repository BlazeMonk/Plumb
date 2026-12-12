---
title: "二进制代码还原技法矩阵"
doc_class: "technique"
owner: "code_restorer"
must_read: false
source: {kind: "manual", ref: "REA https://github.com/morluto/rea", at: "2026-10-23"}
annex: ["applicability_matrix__source_excerpts.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S4"}
    - {kind: "stage", match: "eq:S10"}
  prerequisites:
    - "输入制品已可读"
    - "语言或运行时已初判"
  falsify_by:
    - "源码只有一个 all.* 文件"
    - "输入身份与实际输出目录无法对应"
    - "已知代码缺口没有可追溯依据"
  failure_modes:
    - "把伪码当源码树"
    - "把所有函数拼进单文件"
  evidence_required:
    - "artifact_id"
    - "language"
    - "restored_path"
    - "symbol"
    - "tool"
validity: {as_of: "2026-10-23", review_by: "2027-01-23", target_range: "二进制、加密或混淆制品的还原"}
---

## 概述

还原结果的可用性取决于两件事：来源可回溯、目录可导航。工具只解决怎么解，本篇解决怎么落。

## 正文

`[K]` ＝ kernel/wrapper 才有权：派单与输入装配、门禁判定、rework 与终态、冲突台账标记。
`[本]` ＝ code_restorer：只读制品、还原代码、组织输出目录，不执行目标、不发请求。

### 1. 工具线索

首选工具线索：REA
https://github.com/morluto/rea

用法：
1. 作为 native / 托管件还原候选工具。
2. 由 kernel 或 runner 评估可用性。
3. Windows PE、安装包、外壳、托管/运行时 bundle 或驱动场景，先查 [Windows PE 与 packaging 专项还原路线](../methodology/windows_binary_restoration.md)。
4. 本档不联网安装、不直接执行。
5. 若 runner 不可用，登记 NEED_SECOND_MEANS。

### 2. 目录策略

Native ELF/PE/Mach-O：src/native/<binary>/<module>/
.NET / Java / Kotlin：src/managed/<assembly>/<namespace>/
Python / JavaScript / Lua：src/script/<app>/<package>/
加密资源：src/decrypted/<module>/
混淆字符串：src/constants/<module>/

### 3. 还原动作

1. 判定输入类型和哈希。
2. 判定墙型。
3. 选择工具。
4. 恢复符号、名称、字符串、控制流。
5. 按目录规则拆成多文件。
6. 落地 v3 多文件源码树与 location.json；需要符号、映射或专用分析时再按需生成 bounded 证据文件。
7. 登记残留和置信。

## 4. 可选 bounded 证据

mapping、symbols、result inventory 或 residual 是按需生成的专用证据，不是默认硬交付。一旦生成，必须使用 bounded 文件、确定性和可读路径，不得压缩成大 payload 或逐普通成功单元循环生成。

推荐表头：artifact_id,entity_id,original_ref,restored_path,tool,evidence_ref,state。专家组允许在固定动作返回现有证据时直接引用该结果。

### 5. 完成判据

- `src/` 至少有一个语言目录，并真实存在多个还原源文件。
- `location.json` 交 `restoration-coverage/v3`、输入路径与哈希、工具及版本、`restored_code_root_abs`、`source_root_abs`、`source_file_count` 与失败/未知计数。
- `analysis_report.md` 明确输出根目录和 open_items；不粘贴目录树或源码。
- 已知代码载体、关键单元或能力失败不能被隐藏；unknown code-bearing unit 不能伪装为 resource。
- 无单文件 dump；工具产物仅为可选 bounded 证据；native/managed/script 的落盘结构可被 Lead 对照 accepted input 树核对。
- 通用目标工具线索含 REA；Windows 专项目标还必须给出 exe-reverse 触发映射。
