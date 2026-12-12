---
title: "供应链交付前误判自查"
doc_class: "pitfall"
owner: "sca_analyst"
must_read: true
source: {kind: "retro", ref: "历史判例见 annex · 本项目 expert_io_contracts.md §4.1/sca_analyst · expert_module_catalog.md §3.1/sca-analyst", at: "2026-10-22"}
annex: ["known_misjudgments__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S7"}
  misjudge_signals:
    - "supply_chain.csv 只有应用包，缺 runtime/native/OS/container 五层分母"
    - "native 二进制存在但未入清单或未登记 gap"
    - "基础镜像、OS 包和厂商层来源未区分"
    - "scanner 行缺 source_path、coordinate 或 file_hash"
    - "version 取自范围、tag、banner、文件名或猜测"
    - "shaded、repack 或裸二进制身份未归一"
    - "runtime_evidence 与 static_evidence 同时为空"
    - "assembly_state 从 packaged 跳到 enabled"
    - "漏洞映射缺 affected_version_assertion 或 evidence_refs"
    - "impact_scope 不是 component 或出现产品可利用性结论"
    - "复现环境或宿主工具混入产品分母"
    - "零命中无分母、作用域和阳性对照"
    - "对 source_map/symbols/class_instance/source_tree/nested_archive 大台账无 query、无分页整读，导致上下文或执行中断"
    - "用知识库默认表头覆盖本单 artifact_contract 的固定列"
    - "清单中仍有 gap/open item 就宣称无缺口，或者把报告 partial 误写到 Delivery.status"
  contrast_ref:
    - "experts/sca_analyst/methodology/investigation_protocol"
    - "experts/sca_analyst/techniques/applicability_matrix"
    - "experts/arch_analyst"
    - "experts/intel_scout"
---

## 概述

本篇是交付前自查清单：一条命中，先修再交；无法修复就登记缺口。不得用“大致覆盖”或扫描器输出替代自查。

## 下一跳

- [清点规程](../methodology/investigation_protocol.md)：五层分母、固定表头、状态语义。
- [取证矩阵](../techniques/applicability_matrix.md)：应用生态、二进制、镜像和运行时证据的读取方式。
- [书架地图](../overview.md)：本库结构。
- [基座阅读协议](../common/discipline/reading_protocol.md)：阅读与申报口径。

## 正文

`[K]` ＝ kernel/wrapper：派单、输入装配、门禁判定、终态与冲突标记。
`[本]` ＝ sca_analyst：只读解析与登记，并通过本地只读扫描器、权威公开只读漏洞库 API（如 OSV）或上游输入完成第三方组件漏洞映射；不执行目标、不向目标业务发请求、不解包、不写知识库、不自记终态。

### 交付前自查

| 误判 | 识别信号 | 修复要求 |
|---|---|---|
| 供应链截断在应用层或语言包 | CSV 或报告缺 runtime、native、OS、container 五层计数；只出现 jar、npm、Python 包 | 重算五层分母；输入或闭包缺失无法补齐时报告覆盖标 `partial` 并登记缺口（三份产物齐全时顶层 `Delivery.status` 填 `complete`） |
| native 二进制被无坐标文件名忽略 | `.so`、`.dll`、`.a`、`.lib`、`.exe`、`.dylib` 未入清单，或只归为“其他文件” | 按取证矩阵解析 ELF、PE、Mach-O、静态库和运行时；裸二进制用归一名加哈希，版本未知也保留行 |
| 基础镜像或 OS 包未拆分 | 所有组件同一 scope；base_image 与厂商层未区分 | 用包数据库、layer history、`os-release` 和实际路径对账；未逐层闭合时报告覆盖标 `partial` 并登记缺口 |
| 扫描器结果当最终事实 | scanner 行没有 source_path、coordinate、file_hash 或版本证据 | scanner 只作为输入；必须对上实物、包 DB、runtime snapshot 或 manifest；无法对账写 `inconclusive` |
| 版本被猜 | version 来自范围、spec、banner、CHANGELOG、tag 或文件名 | 改用 lockfile、包内 metadata、binary version string、runtime evidence；不可得写 `unknown` 并列查空位置 |
| 身份混淆 | shaded、repack、文件名或类名直接当 canonical 标识 | 用包 metadata、release coordinate、符号与版本字符串交叉归一；无法归一保留原始名并登记缺口 |
| 重复或合并失效 | 同一 hash 多路径重复计数；同库多版本被合并 | 保留 file_hash、version、scope 和 source_path；只有 identity、version、scope 完全一致才可合并 |
| 运行时存在等同已使用 | `assembly_state=enabled` 但没有 loaded process、mapping 或配置证据 | 按 `declared|packaged|referenced|enabled` 逐级降级；文件在场只能支撑 `packaged` |
| 组件漏洞被升格 | claim 出现“产品漏洞”“可达”“可利用”“高危产品风险”，或 `impact_scope != component` | 保留组件、版本、来源和版本范围；可达与可利用归 E 类和 validator，价值与判级归其他专家 |
| 缺漏洞源仍填 advisory | advisory 来自记忆或 scanner 摘要；没有 affected version | 写 `unknown` 或 `inconclusive`，登记缺口并交 `intel_scout` 或 kernel 补齐 |
| 研究资产混入产品供应链 | 复现脚本添加的包、运行环境工具或宿主工具被计入产品 | 标 `state=excluded` 或移出产品分母；notes 写来源，避免污染清单 |
| 分母幻觉 | 报告只给命中数；无枚举数、未覆盖数、作用域和阳性对照 | 报告 §2 逐层给分母；零命中必须限定本资产或本目录，并附同批阳性对照 |
| 大台账被全文读入 | 调用读取工具时对几十 MiB 的 ledger/index 不给 query、offset 或 limit；工具结果出现整段成员清单或符号表 | 先读输入元数据；用 query/小页获取代表性记录，或在授权实验节点上用有界脚本流式聚合；模型可见 stdout 目标不超过 32 KiB，完整结果先写入 `PLUMB_SESSION_OUT` |
| 输出表头跟错合同 | CSV 使用本库默认列，忽略本单 `artifact_contract.csv_columns` 或 goal 中固定的简化列 | 交付前逐字比对本单合同；不能复用旧会话表头，也不能用本库扩展列替代合同列 |
| 中间 CSV 直接 join | 远程脚本假设上游 CSV 一定有某个字段，最终渲染阶段以 KeyError 失败并被迫重试 | join 前读取 `DictReader.fieldnames`；显式校验 join key 与引用字段，缺字段时输出 `schema_mismatch` 并补充或重新生成该来源记录 |
| 外部输入阻塞成交付 | 缺少 advisory、OS/package DB 或容器层材料时填写 external_input_requests，把已取证清点置于 waiting_external_input | 缺口写入 open_items 和 version=unknown/missing，external_input_requests 保持空，报告覆盖状态写 partial，先交付已确认组件/制品事实 |
| 覆盖 partial 与 Delivery.status 混用 | 三份产物已 staging 后把 Delivery.status 写成 partial，导致 kernel 判定工作未完成并反复重试 | 报告有 gap/open item/unknown 时，报告覆盖状态保持 partial；本单产物和缺口登记完整且当前 acceptance/exit gate 全部 `met` 时，Delivery.status 才可写 complete；两者不得相互替代 |
| 结果被自我美化 | 报告有 gap/open item/unknown，但结论仍写“无缺口”“complete”或 `achieved` | 报告摘要、结论和 CSV/报告计数保持同一 coverage 状态；缺口不闭合就写 partial，不得虚增覆盖 |
| 组件计数被折叠 | `supply_chain.csv` 将大量 class、driver、plugin、runtime group、framework 或 native binary 合并成“corpus/应用层/多目录”一行，报告只给总数，看不到逐组件身份 | 自动改写为每个实测组件一行；cache/archive group 本身不是单一组件时逐成员登记，或精确登记未拆分边界 |
| 厂商分叉分母截断 | 候选列表因包名前缀未命中早前过滤器而遗漏 repack/shaded/重命名/内部管理 bundle | 以制品证据分类候选：repack 标记、版权、版本漂移、元数据不一致、非标准 coordinate；随后建立全局分母并逐候标注 |
| Delivery 字段漂移 | JSON 多出顶层键、缺少 acceptance/gate 行，或用 `artifact_regs`、旧会话产物代替本轮 staging refs | 逐字复制当前 TaskPack/Delivery contract；交付前完整校验 acceptance/exit gate ID、staging ref 与 artifact path |
| 缺件阶段外送研究 | package DB 或成员级输入尚未解除，本会话仍是 preparation handoff 时外送 partial inventory findings/artifacts | 先发精确 material/preparation request；当前研究数组保持空，解除后再交 Lead / code_restorer / extractor / env expert 与最小恢复条件 |

### 终止规则

- 任一层未覆盖、native 文件未识别、版本未知或漏洞源不可核验时，报告覆盖状态至少是 `partial`，缺口进入 open_items；核心材料不可得且无法产出本单清点时 Delivery.status 可为 `blocked`。若三份产物完整且当前 acceptance/exit gate 全部 `met`，Delivery.status 才可写 `complete`；任一检查仍 `unmet/unresolved` 时保持 `partial`/`blocked`。
- 无命中必须保留材料边界和“仅本次输入内成立”的作用域。
- `findings` 只承载 component-risk、组件、版本、来源与边界事实，不承载 exploitability、reachability、severity 或选品结论。
