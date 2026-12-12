---
title: "JVM 容器与 Java 类还原契约"
doc_class: "methodology"
owner: "code_restorer"
source: {kind: "manual", ref: "prerequisite contract: archive_extract/javap/cfr/cfr_batch; operator java-reverse pipeline", at: "2026-11-08"}
must_read: false
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S4"}
  not_applies:
    - {kind: "artifact_type", match: "eq:no_jvm_artifact"}
  prerequisites:
    - "输入制品或提取件可读"
    - "容器清单和关键成员可解析"
  stop_conditions:
    - "容器不可读或关键成员缺失 -> blocked"
    - "javap/cfr 中断时保留字节码/符号成果 -> partial"
  neighbor_boundary: "extractor=制品提取 | arch_analyst/api_extractor=结构化消费 | 禁止本档=漏洞判定或执行目标"
---

## 正文

## 适用

压缩的 JVM 容器（JAR/WAR/KAR 等）或内嵌 class 文件需要转成可审计材料时，先走固定 material preparation，再评估还原结果。本档执行《多语言还原五段流水线》；禁止因工具不可用把整条静态链路卡在 source_text 上。

## 固定动作链

1. 先读容器清单和原始 host observation，选出与入口、路由、认证、配置和执行 sink 直接相关的成员。
2. `archive_extract` 请求的 `path` 是绝对容器路径，`members` 是 1..128 个精确普通成员名；禁止把整个容器当作一个成员。
3. 从容器解出的单个 `.class` 文件才能发 `javap` 请求；`javap.path` 不接受 JAR、classpath、目录或通配符。
4. `javap` 的成果固定为 `bytecode_disassembly`，只能支撑签名、常量、方法和调用点证据，不能写成 Java source，也不能声明 `source_text`。
5. 只有管理员已在 `preparation_tools.cfr` 配置 `version=0.152` 的受信路径时才可以请求 `cfr` 或 `cfr_batch`；未配置或版本不匹配时禁止发起这些请求，只输出 `partial + capability_missing/cfr_not_configured` 和可用的字节码/符号结果。
6. 多 carrier / JAR / WAR 或大批量 class 还原时优先使用 `cfr_batch`，而不是逐个 `.class` 调用 `cfr`。`plumb_prerequisite_request` 外层只包 `spec`：`{"spec":{"criterion_ids":[...],"source_refs":[...],"action_kind":"cfr_batch","parameters":{"path":"绝对归档路径","members":[...]},"reason":"..."}}`。`members` 每次最多 64 个，且必须是精确 JVM carrier 成员，后缀仅限 `.jar`、`.war`、`.ear`、`.kar`、`.sar`、`.apk`。`.zip`、目录、resource、symlink 不能发送给 `cfr_batch`，需走其他固定动作或登记为 residual gap。不要额外提交 `workers`、timeout、工具路径或任意命令参数。
7. 批次超过 64 个 carrier 时按 deterministic batch boundaries 继续发后续固定请求；任一 carrier 失败或超时，它的 planned classes 只能进入 `partial` / `missing` 或 `unavailable`，不能被其他成功 carrier 的统计抵消。
8. `cfr_batch` 只交付 `cfr_batch_manifest.json`、`cfr_batch_coverage.jsonl`、`cfr_batch_source_root.json` 等轻量结果。`completed` 是工具对 carrier 的处理结论，不证明全量 class 覆盖；最终仍必须用真实输入与输出树做输入—输出覆盖核验，并只汇总失败、未知和歧义，不生成逐 class 成功台账。
9. `source_map` 只用于 v3 sourcemap 中真实存在的 `sourcesContent`，不得代替反编译。

## 交付语义

有 Java 源码或受信 CFR 结果时，把源码按包路径放入 `src/managed/<artifact>/<namespace>/`，每个类一个文件。无源码时不得手写“看起来像反编译器输出”的文本冒充工具结果。

按 `restoration-coverage/v3` 交付：真实多文件源码树、`location.json` 和精简报告。`cfr_batch_manifest.json`、`cfr_batch_coverage.jsonl` 与 `cfr_batch_source_root.json` 可作为可选工具证据保留，但不是完整 class 台账或替代 `src/`。

所有 JVM 依赖包（例如 lib/、webapp/、plugin/、bundle/、hot-deploy/ 目录下的 JAR/WAR/EAR/KAR/APK）都必须进入完整还原分母；不能只反编译主业务 jar。依赖包若无法用受信 CFR 0.152 还原，必须导入依赖包级 partial/capability_missing，不得用资源或第三方分类替代。

- 覆盖结论必须与真实输出树一致，不用 CFR 返回码或 carrier 级 `completed` 直接声明成功。
- 任一 required class 或关键 carrier 已知 `partial`、`recovered_ambiguous`、`missing` 或 `unavailable` 时，交付为 partial，并在报告 open_items 或 `unknown_or_failed_code_unit_count` 中显式体现。
- 只有 `javap` 结果时，报告必须明确 source restoration partial，不得声明 Java source_text or original source。

## 下游交接

`api_extractor`、`arch_analyst` 和 vuln 专家可消费 `bytecode_disassembly` 做路由、注解和调用链分析；需要变量级数据流或方法体源代码时，必须在 open_items 中单独说明还需哪几个 class 的 source_text，不得要求整包还原。
