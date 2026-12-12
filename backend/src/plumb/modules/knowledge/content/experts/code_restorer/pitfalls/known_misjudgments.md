---
title: "二进制代码还原误判自查"
doc_class: "pitfall"
owner: "code_restorer"
must_read: true
source: {kind: "manual", ref: "运营者 2026-11-08 裁定；java-reverse 五段流水线；2026-11-22 反编译完整性裁定", at: "2026-11-24"}
annex: ["known_misjudgments__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S4"}
    - {kind: "stage", match: "eq:S10"}
  misjudge_signals:
    - "single-file dump covers multiple modules"
    - "language is inferred from strings only"
    - "pseudocode is delivered as source"
    - "encrypted wall remains unresolved"
    - "outer script/config units are misread as the whole codebase"
    - "code-bearing nested archives remain unexpanded"
  contrast_ref:
    - "experts/code_restorer/methodology/investigation_protocol"
    - "experts/code_restorer/techniques/applicability_matrix"
---

## 概述

交付前核五件事：输入是否真实、目录是否可读、代码是否多文件、链路是否可回溯、全量代码分母是否真的闭合。

## 正文

`[K]` ＝ kernel/wrapper 才有权：派单与输入装配、门禁判定、rework 与终态、冲突台账标记。
`[本]` ＝ code_restorer：只读制品、还原代码、组织输出目录，不执行目标、不发请求。

| 误判 | 表现 | 处置 |
|---|---|---|
| 单文件 dump | all.c、all.cs、all.py 覆盖多模块 | 按语言和模块拆分 |
| 目录混乱 | 无语言或模块层级 | 重建 src/层级 |
| 工具链缺 | 没提 REA | 登记 https://github.com/morluto/rea |
| 语言误判 | 只凭 strings | 用节表或运行时特征复核 |
| 伪码当源码 | 只有地址和伪码摘要 | 交多文件源码和 source map |
| 加密墙当不可还原 | 无钥匙或壳型就下结论 | 登记缺口或 NEED_SECOND_MEANS |
| 覆盖率只看工具退出码 | decompiler 返回 0 但输入侧代码载体或输出树明显缺失 | 通过宿固定核验输入与真实输出树；required missing 则 partial，问题只进入 open_items |
| 手写伪源码 | 用命名和常识“补”反编译代码 | 只交工具产物或明确重建版，并写 residual |
| final text 内嵌源码 | 反编译全文/大段类体塞进 Delivery | 源码落文件，final 只交 refs 和精简 coverage |
| Delivery 字段漂移或漏填 `artifact_refs` | 顶层键拼错（如 `evidence_proouced`）、`goal_coverage` 写单数 `evidence_ref`、`exit_gate_coverage: []`，或已暂存 `location.json` 却把 `artifact_refs` 留空 `[]` | 逐字复核键名；`plumb_artifact_submit` 返回的 `staged-artifact-*` 必须原样写入 `artifact_refs`（严禁留空 `[]`），`exit_gate_coverage` 必覆全 `g2..gz`；禁止复用旧会话 ID |
| 部分还原冒充完整 | 只提取脚本/文本、JVM/原生单元大多 `unavailable`，却声明源码树完整 | 对照 accepted input 与真实输出树，给出计数、缺口和核验依据；核心业务未还原交 `partial`/`blocked`；核心业务源码已完整还原仅留少量边缘启动器/可选原生缺口时，务必在 `artifact_refs` 附上 `location.json` 并如实写 `open_items` 以 `status="complete"` 移交下游 |
| 外壳层冒充业务代码 | 启动/运维脚本、CLI 包装和少量配置被误当作整套产品源码，结果文件数和代码量明显低于业务体量 | 先做全量代码载体 inventory，再按语言逐类设立分母；不确认嵌套载体已逐层展开前，不得宣称完整源码 |
| 嵌套代码载体当 residual 或误调 `prerequisite_request` | JAR/WAR/KAR/EAR/APK/ZIP/安装包/运行时目录未展开，或在已有可读 `ExtractedTree` + `plumb_lab_run` 时误调 `plumb_prerequisite_request(archive_extract)` 拆 >1 MB 嵌套包触发 `member_capture_limit` 永久锁死整单 | 已有实验机可读目录与 `plumb_lab_run` 时，**所有嵌套归档一律用 `plumb_lab_run` + `parallel_restore.py` 在 `$PLUMB_SESSION_WORK`/`$PLUMB_SESSION_OUT` 直接递归展开还原，严禁调用 `plumb_prerequisite_request(archive_extract / archive_extract_disk)` 埋下永久 `prerequisite_blocked` 毒丸** |
| 分母收缩 | 为了得到 clean result，只把少量外围成员列为 planned units，大量二进制/JVM/PE/ZIP 成员未进入分母 | 以“全量业务代码”目标为准建立递归工作分母；排除项必须有非代码或第三方依赖依据，交付只给汇总要点和代表 open_items，不生成逐单元成功表 |
| 触发映射误当还原 | runtime_bundle_trigger_map / residual / handoff 表被当成反编译成果 | trigger map 只是恢复线索，不构成覆盖率；必须进入真实 unpack + decompile/disassembly 后才可计为 covered |
| 归档完整度混同还原度 | 外层 tar/zip 完整、体积大，但实际只还原出极少量源码/配置 | 交付必须区分外层归档完整、代码载体规模与实际输出树；只给少量计数、open_items 和可复核路径，不生成逐单元成功大表 |
| 前置请求阶段外送研究 | 还没有受信 CFR 或精确成员材料，却把 findings、artifact_refs 当最终结论发布 | 若为控制面可选配置缺口（`blocker_scope=controller_config` 且 `optional_for_degraded_progress=true`），禁填 `external_input_requests`，先跑 `parallel_restore.py` 降级并把缺口写入 `open_items` 交 `partial`/`blocked`；仅真正需人工补充目标凭据/外部材料时才发 `external_input_requests`，缺件阶段 research artifacts 不得冒充完整恢复 |
| 固定请求参数外漂移 | `plumb_prerequisite_request` 把 `criterion_ids/source_refs/action_kind/parameters/reason` 放在 `spec` 外，或把 `source_refs` 重复放在外层 | 外层只允许 `spec`；`criterion_ids/source_refs/action_kind/parameters/reason` 全部放在 `spec` 内，按工具 schema 复核后再提交 |
| JVM 批处理把所有压缩件混成输入 | 用 `cfr_batch` 提交 `.zip`、目录、resource 或 symlink | `cfr_batch.members` 只允许精确 JVM carrier：`.jar/.war/.ear/.kar/.sar/.apk`；非 JVM 压缩件和资源走其他固定动作，无法处理时登记 residual/capability gap |
| coverage 大表膨胀 | 把每个普通成功单元逐行塞进 `coverage.jsonl`，耗尽 artifact 上限 | 使用 `restoration-coverage/v3`：只交真实源码树、`location.json` 与精简报告；Lead 对照输入和输出树复核遗漏；不为 ordinary success unit 制造行 |
| 样本或注册表冒充分母 | 只还原最小/最简单 helper，或用大量 route/config/registry 名称证明代码可见 | 这只能证明工具可用或接口表可用，不能证明产品代码还原闭合；必须回到递归 runtime carrier 分母，并在 primary/dependency/unknown 未闭合时交 partial |
| 计数和树混放 | 只报一个 aggregate count，却不给真实输出树和输入路径 | location.json 必须绑定可复核输入与输出路径；lead/runner 在树级别对照代码载体和源码文件家庭，不重复生成逐文件 ledger |
| 资源阻塞误判 | 图片、配置、普通依赖或数据文件因为没有源码形态而被当作还原缺口 | 分类为 preserved non-code resource 并保存/登记；不因非源码本身阻塞 source restoration |
| 代码被当资源 | 字节码、托管程序集、打包脚本模块、native image 或嵌套 carrier 未被识破 | unknown/code-bearing binary 必须留在 required code 或 blocking exception，不得借分类跳过 |
| 大账变 payload | gzip/base64 整个逐单元台账塞进 Delivery | 保持 ref + SHA-256 receipt；不提高 artifact cap，不藏源码或大 ledger |
| 依赖包当黑盒 | 只还原业务代码，把 lib/ 下的 JAR/WAR、第三方程序集、wheel、ASAR、native 库留成原始依赖包 | 业务第三方依赖与业务代码同属完整还原分母；必须继续并发 unpack/decompile，无法处理时交 partial + capability_missing，不得当作可忽略资源或 complete |
| 无差别反编译标准运行时 | 把随包自带且未修改的 JRE/JDK `rt.jar`、标准 JVM 原生 `.so` 或 CPython stdlib 全部反编译/反汇编，膨胀出数十万无关文件 | 按 `standard_runtime_out_of_scope` 跳过未修改的标准语言运行时本体（除非有魔改证据），把多核并发算力集中在一方业务主载体与业务依赖 |
| 串行逐批与手写脆弱脚本 | 分十几批串行扫 GB 级 `.tar.gz`，或临场手写出错并发脚本空跑全败、不先按 SHA-256 去重副本 | 一次性解压（或复用运行态目录），直接下发并运行 `docs/scripts/parallel_restore.py` 自动 SHA-256 去重 + 自适应多核分片并发还原 + 一键输出 `location.json` |

## 交付前自检

- 先建立外层归档的递归代码载体清单，而不是只挑脚本、配置或可直读文本。
- 任何可能承载业务代码的 JAR/WAR/KAR/EAR/APK/ZIP/安装包/运行时目录都必须继续展开；未展开或未反编译时不得声明源码树完整。
- `runtime_bundle_trigger_map`、`residual.md` 和 `handoff` 表不是覆盖率，也不等于反编译完成。
- 以“全量代码”为目标时，planned units 必须覆盖所有代码承载成员；确实无法恢复的成员只能标 `partial`/`unavailable`，并写入明确缺口。
- 默认不要求 `coverage.jsonl`；`restoration-coverage/v3` 交付真实源码树、location 指针和精简报告。除关键失败/缺口外，不允许生成逐 ordinary unit 成功 dump。
- 输入的 code-bearing members、输出树中的源码文件和 unknown/code-bearing binary 要能从输入、location 与 open_items 简洁区分；unknown/code-bearing binary 不能进入 resource。
- Lead/Runner 在树级别对照 accepted input 与实际输出，必要时采样或按工具证据复核；已知缺口必须有 open_item，不能用单一比例掩盖。
- 交付正文必须能回答：外层归档规模、内嵌代码载体规模、还原文件数、汇总后的失败/缺失类别与数量、关键 open_items，以及 Lead/Runner 可复核的输入与输出路径。
- 业务依赖包与框架包必须与业务主代码一起进入清点、分母与闭合统计；未修改的标准语言运行时本体按 `standard_runtime_out_of_scope` 排除跳过（与 `g11` 一致），同目录已有源码的字节码副本与纯 OS 服务包装器启动程序按非业务核心项说明归类、不阻塞业务源码树移交。
