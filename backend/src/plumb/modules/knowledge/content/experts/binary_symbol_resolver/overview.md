---
title: "binary_symbol_resolver（二进制地址与符号规划专家）书架地图"
struct: true
---

## 概述

本库把稳定锚点和当前二进制元数据转换为地址解析方案，覆盖模块识别、装载基址、ELF/PE 表、运行时对象表、GOT/IAT 和目标函数解析。它不执行 loader，也不复制历史 offset。

## 正文

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 模块分母、锚点分型、地址推导链、格式规则和输出。
2. [methodology/address_stability_and_aslr.md](methodology/address_stability_and_aslr.md) —— 把 ASLR 视为地址状态，先判地址类别和稳定范围，再决定能否成链。
3. [methodology/runtime_identity_and_pointer_tables.md](methodology/runtime_identity_and_pointer_tables.md) —— 脚本引擎、运行时表、沙箱边界与 native 目标的身份链。
4. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— ELF、PE、运行时表、导入表聚类和交叉验证技法。
5. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 版本漂移、同名模块、ASLR 和固定偏移误判。

## 输出

```text
out-{session_id}/{analysis_report.md,module_resolution_index.csv,modules/<module_id>/...}
```

## 下一跳

- `binary_exploit_architect` —— 把地址方案并入原语阶梯与调度蓝图。
- `dynamic_prober` —— 补装载、映射、锚点和重复观测。
- `code_restorer` —— 修复符号、结构或映像元数据缺口。
