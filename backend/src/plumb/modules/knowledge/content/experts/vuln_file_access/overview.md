---
title: "vuln_file_access（文件读写与包含专家）书架地图"
struct: true
---

## 概述

本库支撑文件读写与包含专家完成静态路径 sink 清点、污点回溯、校验点定位和覆盖归因。输出按接口、sink 或变体拆点，交 `dynamic_prober` 验证；本档不发请求、不下 `confirmed`、不写利用脚本。

## 下一跳

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— sink 分母、覆盖矩阵、校验点四问和基准路径。
2. [methodology/resource_path_syntax_delta.md](methodology/resource_path_syntax_delta.md) —— 自定义资源语法、描述符和多阶段转义差异。
3. [methodology/storage_root_and_archive_consumers.md](methodology/storage_root_and_archive_consumers.md) —— 存储根、上传、归档项与最终消费者。
4. [methodology/fixed_size_path_builder_suffix_truncation.md](methodology/fixed_size_path_builder_suffix_truncation.md) —— 固定容量构造器的实际终值与后缀截断比对。
5. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 选招、证伪和 bytecode 落点判级。
6. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 交付前误判自查。

`annex/` 只保存原件，默认不读：`investigation_protocol__case_law.md`、`applicability_matrix__source_excerpts.md`、`known_misjudgments__case_law.md`。

## 邻档

- `dynamic_prober` —— 承接 `verification_spec` 实测。
- `vuln_route_bypass` —— URI 或 rewrite 映射线。
- `extractor` / `code_restorer` —— 制品不可读或构造器语义需还原时承接。
- [common/contract/vuln_per_point_audit.md](common/contract/vuln_per_point_audit.md) —— 逐点六件套唯一契约。
