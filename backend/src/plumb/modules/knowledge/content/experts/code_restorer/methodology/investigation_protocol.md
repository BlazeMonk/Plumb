---
title: "二进制代码还原规程"
doc_class: "methodology"
owner: "code_restorer"
must_read: false
source: {kind: "manual", ref: "运营者 2026-10-23 裁定；REA https://github.com/morluto/rea", at: "2026-10-23"}
annex: ["investigation_protocol__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S4"}
    - {kind: "stage", match: "eq:S10"}
  not_applies:
    - {kind: "expert_class", match: "eq:C"}
    - {kind: "product_family", match: "eq:no_binary_or_obfuscated_artifact"}
  neighbor_boundary: "extractor=制品提取 | dynamic_prober=运行验证 | arch_analyst/api_extractor=结构化消费 | kernel=派单与终态 | 禁止本档=漏洞判定或执行目标"
  prerequisites:
    - "宿主已验收且可访问的输入材料位置"
    - "还原动作或输入材料在当前授权环境内可执行"
  stop_conditions:
    - "制品完全加密且无可用线索 -> blocked"
    - "语言或壳型判不明 -> partial + open_items"
    - "JVM 无受信 CFR 或 javap 不可用 -> partial，保留字节码/符号成果和精确缺口"
    - "只还原出部分模块 -> partial，报告关键缺口"
    - "工具不可执行 -> partial + NEED_SECOND_MEANS"
    - "预算触顶 -> partial + stop_reason"
evidence_required:
  - "coverage_contract"
  - "source_root_abs"
validity: {as_of: "2026-11-24", review_by: "2027-01-23", target_range: "二进制、加密或混淆制品的代码还原"}
---

## 概述

本档只做代码还原，不做漏洞裁决。成功标准是：后续专家能从 `location.json` 指向的 `source_root_abs` 直接消费完整、可导航的多文件源码树；报告、映射、哈希与工具版本记录均可选。

## 正文

`[K]` ＝ kernel/wrapper 才有权：派单与输入装配、门禁判定、rework 与终态、冲突台账标记。
`[本]` ＝ code_restorer：只读制品、还原代码、组织输出目录，不执行目标、不发请求。

### 1. 输入

+ 精确输入路径
+ SHA-256
+ 格式与容器结构
+ 符号、字符串、资源、导入表
+ 外壳或加密信号
+ 已提取件或元数据

### 2. 输出目录

```text
out-{session_id}/
└── restored_code/<artifact_id>/
    ├── location.json
    └── src/
        ├── native/<module>/
        ├── managed/<assembly>/<namespace>/
        └── script/<app>/<package>/
```

每个 artifact 必须交付 `location.json`（唯一准出必填）:

```json
{
  "coverage_contract": "restoration-coverage/v3",
  "artifact_id": "...",
  "source_root_abs": "/experiment-host/.../out-{session_id}/restored_code/<artifact_id>/src",
  "carrier_closure": {
    "primary_code_carrier_count": 0,
    "restored_primary_carrier_count": 0,
    "unresolved_primary_carrier_count": 0,
    "unknown_code_carrier_count": 0
  }
}
```

`source_root_abs` 必须是实验宿主机真实绝对路径，且指向 `out-{session_id}/restored_code/<artifact_id>/src/`。`carrier_closure` 是唯一必填计数：它必须覆盖 primary 与 dependency 载体的完整闭包，并区分已还原、未闭合与 unknown；输入路径、哈希、文件数、工具与版本可作为可选 provenance 保留。不得把单个 JAR 的 complete 交付表述为全产品源码树 complete，也不得在 primary、dependency/unknown 未闭合时交付 complete。

固定工具自然生成的 manifest、coverage、source-root、symbols、mapping 或 residual 文件可按《Restoration Coverage Contract v3》保留为可选证据，但不是本准出的必填物，更不允许逐 ordinary success 单元生成大表。

### 3. 拆分规则

1. 一个模块一个目录，一个语义单元一个文件。
2. Native：src/native/<binary>/<module>/<function>.c。
3. Managed：src/managed/<assembly>/<namespace>/<class>.cs。
4. Script：src/script/<app>/<package>/<module>.py。
5. 能恢复原始结构就按原始结构落目录。
6. 不能恢复原始结构，就按运行时逻辑模块命名。
7. 禁止生成 all.c、all.cs、all.py。

### 4. 交付选择

`analysis_report.md` 与其他过程记录均为可选。真正送检的文件只需一个 `location.json`，并且 final Delivery 的 `artifact_refs` 只引用该文件的本轮 staging ID；宿主路径只出现在 JSON 字段中，不写入 `artifact_refs`。

### 5. 状态与移交

- 输入不可读：blocked
- 只出符号或部分模块：partial
- 输出目录真实、`location.json` 有效、工作范围内无未答复的必需代码缺口时，才可提交 complete 候选；范围内已知代码缺口必须使交付为 `partial`，并通过 open_items/失败计数显式登记
- 需要运行验证：dynamic_prober
- 需要 JVM 压缩容器/Java class 级材料：先按《JVM 容器与 Java 类还原契约》这一专项规则发固定 material preparation 请求
- 需要外壳展开：extractor
- 需要架构或接口消费：arch_analyst / api_extractor
