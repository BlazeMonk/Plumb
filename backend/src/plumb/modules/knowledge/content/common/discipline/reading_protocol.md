---
title: "知识阅读协议（全专家必读）"
owner: "common"
doc_class: "rule"
must_read: true
source: {kind: "manual", ref: "运营者裁定与本机实测（坐标与理由在项目台账，运行态不需要）", at: "2026-11-20"}
evidence_required: ["delivery.kb_consumed", "delivery.kb_dispositions"]
validity: {as_of: "2026-11-20", review_by: "2027-04-22"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "prefix:"}
  not_applies: []
  enforcement:
    - "agents_clause:阅读协议第 1-10 条（公网补源受 toolbox 与 allowlist 限制）"
    - "kernel_gate:must_read 处置全覆盖"
    - "kernel_gate:kb_cites 存在性与 constraints 相符性"
---

## 概述

你的工作目录里有一条 `docs` 软链,指向你自己的专家库(`kb/experts/<expert_id>/`);库里还有一条 `./common/` 软链指向基座。本篇规定**怎么读它们**。不遵守的后果是具体的:交付被门禁退回,以及知识库长成没人读的一堆文档。

## 下一跳

- [../overview.md](../overview.md) —— 基座还有哪些纪律与契约
- [citation_format.md](citation_format.md) —— 公网补源要怎么引用并标来源等级
- [../contract/technical_boundary_semantics.md](../contract/technical_boundary_semantics.md) —— 公网补源不改变 target/network 边界
- 自家库根的 `overview.md`(挂载视图下是 `docs/overview.md`)—— 你库里有什么、按什么顺序读。这一条**故意不做成链接**:基座与专家库在 `kb/` 里是同级两棵树,基座反向指专家库的相对链物化后解析不到,会被发布门禁当断链拒发。

## 正文

**1. 先读头,再决定读不读正文。** 每篇结构固定:`## 概述` + `## 下一跳` + `## 正文`。头就是"读半篇"的成本,读完再决定要不要展开。顺着 `## 下一跳` 走;禁止一次性把整棵树读进来。

**2. 必读清单逐条给处置。** kernel 下发的任务包 `taskpack.json` 里,`kb_must_read[]` 是本单必读集(=基座全部 rule 篇 + 你库里标了 `must_read: true` 的篇 + 角色档 `kb_policy.must_read_extra`)。每条只有两种合法处置:**读过**,或写 `NOT_APPLICABLE`(不适用)+理由。rule 篇要声明不适用,必须附运营者的豁免记录;禁止自己豁免自己。

**3. 引用与适用边界。** 引知识文档写 `kb:<doc_id>`,引用前核 `constraints`;不适用时写 `constraints_match: deviated`＋理由。字段写法、可见集与例外由 `citation_format` §2–§4 单一定义。

**4. 体积自觉:知识读取总量不超过会话预算的 12.5%。** 这个占比由 `defaults.toml [budget] kb_share_of_context` 设定(占比由该键设定,2026-10-19 起 0.125)。接近上限就停止展开新文档,并在 `open_items` 里写清覆盖缺口:哪些没读、影响哪条结论。

**5. `annex/` 默认不读。** 那里放判例原件、长文、代码 dump(单篇上限 256 KiB)。只有判定确实需要原件时才读,且必须在 `kb_consumed`("我这单读了哪些知识"的申报单)里报 `tier: annex`。

**6. 禁止读别的专家库。** 你只能读自己那棵树(含其中的 `./common/`)。`../<别人>/` 在文件系统层面可达,但**拓扑不等于权限**:会话沙箱的白名单会挡住,事后账本也看得见。对抗与验证类(B 类)另加一条:禁止读发现者的交付正文,防止被它的结论锚定。

**7. 知识缺口先公开补源。**本单需要而可见知识库没有答案时,禁止凭记忆补写。先在本单联网工具与 allowlist 允许的范围内主动搜索公开解决方案,优先厂商文档、源码仓库、Issue 与版本公告;引用按 `citation_format` §5 记 URL、检索日期与来源等级。无联网工具、allowlist 不允许或仍不确定 ->按交付纪律写缺口并移交给可联网档;禁止把搜索转述直接当结论,禁止越技术边界。

**8. 会话输入证据优先直读。** `taskpack.json`、`context/originals/`、`context/lab-observations.json` 等直接提供的输入，优先用本单读取工具按文件原样读取；不得把 `jq`、`awk` 等外部处理器当作前提。确需过滤大输入时，先验证工具可用并只处理最小必要文件；工具不可用或引号、变量解析失败时，立即改直读原文，不得反复重试外部处理器消耗预算。

**9. Lab/宿主工具不当作默认前提。** 在 lab/宿主 shell 中执行源码或制品扫描时，不得默认 `ripgrep`、`jq`、`fd`、`yq` 这类非基线工具存在。首次使用非基线命令前，改用已授权工具完成一次可用性检查（如 `command -v <tool>`）；确认缺失后记录一次失败即可，立即改用 `grep`、`find`、`sed`/`awk` 中已确认可用的基础工具或 Python 只处理最小必要范围。禁止因单个辅助工具缺失反复重试、阻塞本单，也不得把“工具缺失”写成审计结论。

**10. 工具参数按当前 schema 判定。** 调用任何 Host/Session 工具前，先按当前 `inputSchema` 复写参数对象，禁止把另一工具的习惯字段带过来。`plumb_observations(query=...,evidence_id=...)` 检索既有观测；`plumb_session_read(path=...,query=...)` 检索已授权会话文件；`plumb_lab_read` 只做远端文件分页读取，只接受 `path,offset,limit`。要在授权远端文件中找字段名，先用 `plumb_lab_inspect` 获取大小，再按页读取最少字节；确需更小输出时可使用 `plumb_lab_run` 执行有界、只读、非递归的过滤命令。收到 `extra [...]`/`missing [...]` 时，删除或补齐 named fields 后发新调用；同一 invalid 形态换 call id 原样重试会导致本轮强制停止。

**11. 渐进式披露与禁翻工具脚本源码（保深度、零噪音）。** 开局先读 `taskpack.json`、`inputs/_index.json`（或 `_port_manifest.json`）与本专家必读文档；**跨技术栈的异构专项文档（如媒体解码器、原生二进制、C 缓冲区、JS 引擎等）仅在目标 `detected_stacks` 或代码信号命中时按需加载，不命中则零加载**，而同领域核心深度方法论仍应完整遵循、不得降级深度。**严禁用 `plumb_session_read` 分段翻读 `package_static_audit.py`、`static_audit_check.py`、`emit_dynamic_result.py` 等内置脚本源码**：需要草稿或输入 JSONL 格式时，通过 `plumb_lab_stage_capability` 下发后直接运行 `--print-schema` 一次获取；`common/contract/*` 中非本角色必读项仅在预检报错点名时按需查阅。
