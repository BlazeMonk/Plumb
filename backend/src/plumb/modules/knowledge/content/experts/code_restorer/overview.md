---
title: "code_restorer（二进制代码还原专家）书架地图"
struct: true
---

## 概述

输入二进制、加密或混淆制品，输出分层、多文件、覆盖可对账、可继续审计的还原源码树。核心方法为 inventory / select / restore / coverage / handoff 五段流水线。通用工具线索优先记录 REA；Windows PE、安装包、托管/运行时 bundle、加固或驱动场景另读 exe-reverse 专项路线，执行归 runner。

## 必读正文（7 篇）

1. [methodology/general_restoration_pipeline.md](methodology/general_restoration_pipeline.md) —— java-reverse 归纳出的五段流水线，并同构映射到多语言。
2. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 输入、输出目录、拆分规则。
3. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— REA 工具线索、语言/模块路径与还原策略。
4. [methodology/windows_binary_restoration.md](methodology/windows_binary_restoration.md) —— Windows PE、安装包、加壳、托管/运行时 bundle、驱动与调试观测场景的 exe-reverse 触发路线。
5. [methodology/binary_patch_differential.md](methodology/binary_patch_differential.md) —— 前后版本配对、函数/调用点/状态差分和残留限制。
6. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 单文件 dump、错误语言、缺链、越权执行。
7. [methodology/jvm_artifact_recovery.md](methodology/jvm_artifact_recovery.md) —— JAR/WAR/KAR 成员精确解包、单 class javap、无受信 CFR 时的 partial 语义。
8. [methodology/managed_assembly_recovery.md](methodology/managed_assembly_recovery.md) —— .NET 程序集定位、受信 ILSpy 还原与逐类型覆盖语义。
9. [methodology/delivery_alignment.md](methodology/delivery_alignment.md) —— 当前 TaskPack/Delivery 合同、file-backed artifact 与 Lead 准出对齐规则。
10. [methodology/preparation_tool_sources.md](methodology/preparation_tool_sources.md) —— 多语言工具矩阵、固定版本、主备下载源与离线部署规则。

## 下一跳

- `extractor` —— 外壳和容器展开。
- `dynamic_prober` —— 运行态验证还原结果。
- `arch_analyst` / `api_extractor` —— 还原后的结构化消费方。
