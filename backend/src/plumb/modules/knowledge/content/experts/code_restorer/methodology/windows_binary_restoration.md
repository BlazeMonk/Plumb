---
title: "Windows PE 专项还原路线"
doc_class: "methodology"
owner: "code_restorer"
must_read: false
source: {kind: "external", ref: "https://codeberg.org/reverse-skill-lab/exe-reverse.git 1.0", at: "2026-10-27"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S4"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "artifact_type", match: "eq:windows_x86_x64_local_software"}
  not_applies:
    - {kind: "product_family", match: "eq:non_windows_artifact_only"}
    - {kind: "product_family", match: "eq:pure_source_code_only"}
  prerequisites:
    - "制品或提取件已带 SHA-256"
    - "Windows PE、安装包、外壳或运行时 bundle 信号可判"
  stop_conditions:
    - "需联网获取、安装或执行 exe-reverse -> NEED_SECOND_MEANS 交 runner/kernel"
    - "需补丁、调试、注入、dump 或驱动加载 -> 仅出方案并交 runner/kernel"
    - "目标不是还原代码、符号或结构 -> 不属本档"
  neighbor_boundary: "extractor=外壳展开 | code_restorer=路线选择与还原组织 | dynamic_prober=运行验证 | runner/kernel=工具执行 | 本档禁目标执行、联网、漏洞裁决"
evidence_required:
  - "artifact hash"
  - "PE triage result"
  - "trigger signal"
  - "chosen route"
  - "runner evidence"
validity: {as_of: "2026-10-27", review_by: "2027-04-27", target_range: "Windows x86/x64 PE、安装包、加固、托管运行时、bundle 与驱动"}
---

## 概述

exe-reverse 是 Windows 专项逆向路线索引；code_restorer 只做触发判定、能力需求与结果组织。

## 正文

### 1. 触发场景

| 信号 | 路线 | 本档动作 |
| --- | --- | --- |
| `.exe/.dll/.sys/.msi` 或安装器 | `doctor.py`、`plan.py --from-sample`、`pe_triage.py` | 记录架构、节表、导入导出、熵、托管或加壳特征 |
| 安装包外壳压住真实制件 | `installers-and-packaging` | 定位待展开件；实际展开交 runner/extractor |
| 高熵节、导入异常、入口桩 | `protectors-and-packers` | 熵只作线索；需 dump 时交 runner |
| PE 含 CLR 或托管元数据 | `managed-dotnet`、`dotnet-decompilation` | 按程序集、命名空间和类拆分 |
| `GameAssembly.dll` 或 IL2CPP 元数据 | `unity-il2cpp` | 恢复类、方法、元数据；缺口写 residual |
| `data/app.so`、Flutter AOT | `flutter-and-dart-aot` | 区分 native 壳与 AOT 逻辑层 |
| `pythonxxx.dll`、`_internal`、PyInstaller/PyArmor | `python-runtime-bundles` | 按包与模块还原 Python 源码 |
| `.sys` 或驱动装载信号 | `kernel-and-drivers` | 只登记隔离机、测试签名等条件 |
| 跨版本差异或 AOB 定位 | `pe_diff.py`、`aob_scan.py` | 交差异、命中数和可信度 |
| 修复 IAT 或壳后 dump | `iat_callsite_restore.py`、`memory-and-dumps` | 要求 dump 哈希、节映射与修复证据 |
| 调试、硬件断点、ETW、hypervisor | `hwprobe.py`、`hardware-tracing` | 提能力探测需求；不连接调试器 |

### 2. 路由规则

1. 通用 native/managed 还原先评估 REA；命中上表信号时并入或改走 exe-reverse，并写明二者分工。
2. 先做静态 PE 初判；真实执行、dump、调试、联网、补丁只交 runner/kernel。
3. 保护层拆除必须先经 kernel 判定授权；本档不做产品保护绕过。
4. 工具不可用时登记 `NEED_SECOND_MEANS`，禁止用推测替代执行结果。

### 3. 交付回落

- `analysis_report.md` 记录触发信号、路线、工具证据和“本专家未执行”项。
- `restored_code/<artifact_id>/src/` 按语言、程序集、模块或包拆分。
- 默认通过 `location.json`、真实源码树与 `analysis_report.md` 追溯来源和缺口。
- `source_map.csv`、`symbols.csv` 或 `residual.md` 只在专项任务明确要求时生成，或引用固定工具自然返回的可选证据；不得为普通成功文件生成大表。
- 不能保留原始路径时用可读逻辑名；禁止 `all.c`、`all.cs`、`all.py`。
