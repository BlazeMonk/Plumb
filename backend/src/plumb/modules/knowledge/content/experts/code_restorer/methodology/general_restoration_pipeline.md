---
title: "多语言还原五段流水线"
doc_class: "methodology"
owner: "code_restorer"
must_read: false
source:
  kind: "manual"
  ref: "运营者参考 local	java-reverse 工具链 ~/Desktop/open_source/sonicwall/tools/java-reverse"
  at: "2026-11-08"
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    {kind: "stage", match: "eq:S4"}
    {kind: "stage", match: "eq:S10"}
  not_applies:
    {kind: "product_family", match: "eq:no_binary_or_obfuscated_artifact"}
  neighbor_boundary: "extractor=制品提取 | code_restorer=还原与覆盖记录 | static_audit/vuln_experts=审计 | runner/kernel=工具执行与终态"
  prerequisites:
    - "accepted deployment/extractor 材料可读"
    - "材料来源、容器身份或原始制品哈希可追溯"
    - "语言或运行时已有初步判定"
  stop_conditions:
    {condition: "输入不可读", -> "blocked"}
    {condition: "无受信还原器", -> "partial + NEED_SECOND_MEANS"}
    {condition: "计划单元未全部覆盖", -> "partial + residual"}
evidence_required:
  - "carrier_inventory"
  - "selected_units"
  - "tool_and_version"
  - "restoration-coverage/v3 location handoff"
  - "raw_to_recovered_map"
  - "residual_list"
---

## 正文

## 目的

`java-reverse` 的有效点不在某个固定命令，而在五条硬纪律：运行态优先、完整清单、可续跑批量还原、逐单元覆盖校验、缺口显式移交给审计。把这些纪律发给 Java，也把同构流程映射到其他语言。

## 一段：输入边界与清单

以 accepted deployment_engineer / extractor 的材料为唯一来源，优先运行实例或已提取 runtime closure，不把静态安装包当作默认代码态。先收敛一个 bounded 清单：

```
inventory.jsonl
carrier_ref, carrier_type, rel_path, carrier_sha256, bytes, version, metadata_source, owner_reason
```

- 清单优先级是运行态 > 已提取包 > 静态包；要先证明制品归属，不整盘拖取。第三方依赖、框架包和语言运行时包仍然属于登记范围。
- 这一登记范围不限 Java：.NET assembly、Python wheel/bytecode、JS/ASAR/sourcemap、native ELF/PE/Mach-O、Go/Rust/C/C++、移动/嵌入式包和自研 runtime 全部适用同一依赖闭包规则。
- Java/JVM 需覆盖 lib、bundled、webapp、hot-deploy/generated 与运行脚本目录；这些位置都可能装载真实 JAR/WAR。
- 对供应商制品逐件记录大小、哈希与版本。版本优先级为 pom.properties、MANIFEST Implementation-Version、Bundle-Version、文件名推断。
- 输入很大时先做材料索引，不把 blob、tar 或压缩包直接塞进上下文。

## 二段：选择计划单元（Select）

先为 current product task 建立全量 primary/runtime 代码载体分母，再进入选择。分批不等于收缩分母：

1. 明确 unit 的最小计划粒度：JVM class、.NET member/type、Python code object、JavaScript module、native routine 等；粒度按实际语言格式选择。
2. 每个 unit 登记真实路径、父容器、原字节大小和选择理由；selection 必须能从一个可复现的 carrier inventory 追溯。
3. 优先还原 live/runtime-loaded 业务的代码承载 carrier；入口、路由、认证、监听器、执行逻辑其次；安装 helper/外围工具最后。
4. 允许先做小样本验证受信工具能力，但样本成功只是 tool validation，不得把它当作全量分母闭合。
5. 巨大载体可先定位归属并分片，但所有 primary 与 dependency carrier 最终必须进入 restored / resolved / explained-partial 三种终态之一，不得用“第三方依赖”作为跳过依据。
6. JVM 大批量场景优先把 carrier 分组成 `cfr_batch` 请求。工具调用外层只有 `spec` 一个字段；`spec` 内含 `criterion_ids`、`source_refs`、`action_kind`、`parameters`、`reason`。示例：`{"spec":{"criterion_ids":[...],"source_refs":[...],"action_kind":"cfr_batch","parameters":{"path":"...","members":[...]},"reason":"..."}}`。不得把 `criterion_ids` 或 `source_refs` 放在 `spec` 外。`path` 指向已验收的提取归档；`members` 是每次 1..64 个精确 JVM carrier 成员，后缀仅限 `.jar/.war/.ear/.kar/.sar/.apk`；批次边界必须能从 carrier inventory 复现。`.zip`、目录、资源和 symlink 不是 `cfr_batch` 输入，需走其他固定动作或登记为 residual gap。

## 三段：还原（Restore / Decompile）

各语言采用同构还原顺序：

- 先把载体精确解析为 member list，再提出计划单元；原始 SHA-256 与 member 偏移保持不变。
- 再运行受信 tool：
  - JVM 少量探索性单元使用受信 CFR 0.152（`cfr`）按 package/ 输出；多 carrier、JAR/WAR 批量或一个 carrier 内大量 class 时，默认使用同一受信版本的固定 `cfr_batch` 动作，按批次处理精确 archive carrier 成员。无受信 CFR 0.152 时只交 javap bytecode disassembly 并登记能力缺口，不得用推测源码补洞。
  - .NET 托管程序集使用受信 ILSpy 9.1.0.7988（固定 `ilspy` preparation action）按程序集、命名空间和类型拆分；输出仍属 reconstructions，不是 original source_text。工具未配置时不得手写或伪造 source。
  - Python bytecode 使用对应版本的反编译或 disassembly；不得把 disassembly 改写为原始源码。
  - JavaScript/Electron/ASAR 先解包模块，再结合 real sourcemap 或 AST-based tool；混淆反写必须保留 sourceMap mapping。
  - Native ELF/PE/macOS binary 使用 Ghidra/IDA/REA route，输出是 pseudocode，控制流和命名以 decompiler evidence 为准。
- 工具来源必须按《还原工具与下载源矩阵》读取固定版本、哈希、主备下载源和离线分发边界； Experts 不得在目标侧自行下载或安装工具。
- `cfr_batch` 的并发、per-carrier timeout 与聚合磁盘上限是固定宿主能力，不能作为自由命令通道；调用方只能提交 `path` 与精确 `members`，不得发明 `workers`、shell 参数或用户指定工具。
- 对超大 JVM carrier，宿主侧会自动把 class 集合切分为固定上限的 sub-jar，并把原 carrier、shard 号和 output directory 的 source path 保持为 provenance；调用方不得自行复制这个行为，也不得把 shard 行当作新的原始产品成员。
- 分片只对超大 JVM carrier 适用，不改变原始 class path 或 package identity。必须在覆盖/映射层处理 multi-release JAR、重复 class entry、shard 输出重叠和续跑状态；不得因为一个 shard 成功就声明原始 carrier 成功，也不得把不同的 shard 输出互相覆盖。
- 批处理后的 `cfr_batch_manifest.json`、`cfr_batch_coverage.jsonl` 与 `cfr_batch_source_root.json` 是工具证据。它们最多是 carrier-level 结果，不能直接替代 planned-unit coverage。
- 输出目录永远按语言、包 namespace 和文件名落地，不合并成单文件。

## 四段：覆盖校验（Coverage，`restoration-coverage/v3`）

覆盖的核心不是复制明细表，而是确保 Lead/Runner 能用 `location.json` 追溯输入并在真实输出树上复核遗漏；此输入边界必须包含业务主代码与依赖/第三方代码：

- `location.json` 必须登记 `coverage_contract`、`artifact_id`、`source_root_abs` 与轻量 `carrier_closure` 四项计数；`input_path`、`input_sha256`、工具与版本、文件数等可作为可选 provenance 保留。partial 的 unresolved/unknown 必须如实计数；primary、dependency 与 unknown 未闭合时不得声明 complete。
- 不为普通成功单元生成一行；不把逐单元成功清单、大 CSV/JSONL 或压缩台账当成交付物。
- `analysis_report.md` 必须以少量计数和 open_items 说明成功、失败、歧义或缺失的代码载体/单元；多个零散失败需按根因或代表路径归并。
- Lead/Runner 对照 accepted input 与实际输出树复核。它可以从归档或载体清单实时建立输入侧代码载体/单元集合，再读取输出树的文件家族或代表路径；发现差异时才要求有界返工。
- 工具自然输出的 `cfr_batch_manifest.json`、`cfr_batch_coverage.jsonl`、`cfr_batch_source_root.json` 等轻量证据可以保留，但只是工具证据，不是每个 class 的替代台账。
- static audit 只能从 `source_root_abs` 消费实际还原源码；报告的缺口必须进入 open_items。扩展型映射、符号、mapping 或性能分析产物按需生成，不作为默认硬交付。

## 五段：移交给审计（Handoff）

`analysis_report.md` 固定包含：

1. 输入身份与健康状态；
2. 工具、版本与固定准备动作；
3. `location.json` 与 `source_root_abs` 的真实绝对路径；
4. 成功文件数、失败/缺失计数与核心 open_items；
5. 后续审计必须了解的盲区或利用条件。

所有源码必须落在外置多文件树；Delivery final message 只交 artifact_refs、`location.json` 引用和精简 border summary。后续审计、主机侧 omissions 对比和运行验证都以路径为准，不从报告目录清单中反推事实。
