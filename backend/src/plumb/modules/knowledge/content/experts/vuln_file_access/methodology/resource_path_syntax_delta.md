---
title: "资源路径语法差审计"
doc_class: "methodology"
owner: "vuln_file_access"
must_read: true
source: {kind: "external", ref: "public technical reports reviewed 2026-10-28; generalized root-cause patterns only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
    - {kind: "artifact_signal", match: "eq:custom_path_separator_or_escape_transform"}
  not_applies:
    - {kind: "service_stack", match: "eq:no_file_system_or_resource_loading"}
    - {kind: "artifact_signal", match: "eq:only_standard_filename_component"}
  prerequisites:
    - "路由/资源入口、资源描述符查找与最终文件 API 均可源码定位"
    - "至少能还原一段外部可控字符串到最终路径的变换链"
  stop_conditions:
    - "自定义分隔符只用于展示、排序或日志，不达文件 API -> 记排除证据"
    - "转义与反转义发生在同一校验作用域且 sink 前再被规范化 -> 写否定证据"
    - "资源描述符或真实根目录不可恢复 -> partial＋open_items"
  neighbor_boundary: "vuln_route_bypass=门与派发错配 | vuln_http_protocol=URI 解析本体 | api_extractor=入口与资源描述符来源 | dynamic_prober=实测 | 本档=语法链到文件落点"
evidence_required:
  - "external_component_ref"
  - "syntax_transform_chain"
  - "validation_view_ref"
  - "sink_view_and_file_api_ref"
  - "descriptor_and_base_dir_ref"
  - "negative_and_baseline_design"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "存在产品自定义路径语法、资源映射或多阶段转义的资源加载面"}
---

## 正文

### 1. 语法链建模

对每个资源型入口建立五段链：

```text
外部请求组件
│ 解析、分割、URL 解码
├ 产品自定义转义/分隔符
│ 资源描述符、插件 key、目录映射查找
├ 反转义、规范化、相对路径展开
└ 最终文件 API 或资源工厂
```

每段写 `file:line` 与该时刻的字符串形态。不要把语法换算概括成“编码层”；必须登记转换方向、次数和触发条件。

### 2. 必查语法

1. 自定义路径分隔符、重复转义、保留前缀、命名空间、查询片段、矩阵段、压缩段和容器内路径词汇；
2. 同一入口分段后的独立解析顺序，以及哪一段先进入校验；
3. 资源描述符中的尾部目录、通配段、固定 key 与可控尾段的组合；
4. 资源查找在相对目录、bundle、插件或归档中的落点；
5. 校验使用未转义、转义后、规范化前、规范化后哪一种视图，而 sink 使用哪种视图；
6. 大小写、Unicode、重复解码、主机文件系统规则和归档解包规则是否在最后统一。

对普通 `..` 载荷判定失败时，不得直接关族；先证明本链所有自定义语法都不改变分隔符、目录层级或资源查找语义。

### 3. 对照设计

每个候选至少给四组：

1. 良性同形资源：名称、长度、段数尽量相同；
2. 普通目录穿越负例：证明常规分隔符确实被挡或无效；
3. 自定义语法的候选：只改变语法相关字段；
4. 绝对/相对落点对照：说明基目录、描述符真实根和目标位置。

预期观测面以文件内容、存在性差异、资源工厂日志或目标侧 marker 优先，不用 HTTP 状态码替代。破坏性删除或覆盖只交 `dynamic_prober` 设计。

### 4. 收口

候选按既有逐点六件套交付，`point_id` 包含语法族、资源描述符和可控段。0 命中时登记入口数、类型转换函数、校验视图、sink 视图与排除理由。缺真实根目录、插件清单或运行态文件系统语义时写 `partial`，禁止用静态猜测补路径层数。
