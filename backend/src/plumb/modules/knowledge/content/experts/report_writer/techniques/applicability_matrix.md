---
title: "报告写法矩阵：12 节出版级单漏洞报告与 6 节总览写法"
doc_class: "technique"
owner: "report_writer"
must_read: true
source: {kind: "manual", ref: "common/contract/product_final_output.md · methodology/investigation_protocol.md", at: "2026-12-07"}
annex: ["applicability_matrix__case_law.md"]
constraints:
  applies_to: [{kind: "expert_class", match: "eq:D"}, {kind: "stage", match: "eq:S16"}]
  prerequisites:
    - "规程篇双层报告结构（12 节单漏洞 + 6 节总览）、输入分母和引用规则已确认"
  falsify_by: "输入引用、环境指纹、复现包或最终重放证据缺失时，写 blocked 或 partial 并登记缺件。"
  failure_modes:
    - "把 candidate 升格为 confirmed，或把登录后 RCE 写入 unauth_rce"
    - "单漏洞报告缺 12 节骨架、代码机理、数据流图或阴性/门禁对照"
    - "多条漏洞合并写入同一逐漏洞报告，或与 report.json findings 路径失配"
    - "隐藏未覆盖面/负面项，或泄露我方凭据与实验机公网 IP"
  evidence_required: ["report_artifact_ref", "lab_instance_ref", "coverage_ref", "independent_review_ref"]
validity: {as_of: "2026-12-07", review_by: "2027-06-07", target_range: "最终产品报告装配阶段"}
---

## 概述

本矩阵定义出版级报告每一类内容的“必须写 / 禁止写”标准。判据：未参与复现的技术读者仅凭单漏洞 12 节报告就能完整看懂代码根因、认证边界、端到端污点流与实证对照，并可通过上游引用与 PoC 独立复核。

## 下一跳

- [报告装配规程](../methodology/investigation_protocol.md) —— 12 节单漏洞报告与 6 节总览规程。
- [报告误判](../pitfalls/known_misjudgments.md) —— 交付前的反向自查。
- [最终产物规范](../common/contract/product_final_output.md) —— 双层报告与 PoC 交付边界。
- [复现标签](../common/discipline/lab_repro_banner.md) —— confirmed 入栏标准。

## 正文

### 1. 出版级写法矩阵（跨语言 / 跨框架通用）

| 内容模块 | 必须写 | 禁止写 |
|---|---|---|
| 概述与公开独立性（§1） | 3–4 段因果总览、运行栈简图、与相近 CVE 在端点/汇函数/根因上的差异（链头含 n-day 明示）、容器/仿真验证边界及环境补充项 | 把 n-day 当 0-day 吹嘘、隐瞒非实机/环境补丁、空泛产品简介 |
| 事实表与机理（§2） | 完整事实表 + 从只读源码核实的 10–30 行关键代码片段（标 `file:line`）+ 2–3 个决定性实现点 + 全部前置条件 | 凭记忆默写伪代码、粘贴数百行整文件、省略前置依赖 |
| 认证边界（§3） | 防护门代码实现、豁免白名单、链条移除了哪道门/未触碰哪道门、已拦截相邻路径反例 | 把登录后/高权操作写成 `unauth_rce`、不区分认证前与认证后 |
| 攻击面/汇/源（§4–§6） | 接入层与路由分发模型、汇点原语与净化边界、执行身份、可控字段与语法/长度/编码约束、同根因近邻 | 只报路径字符串无分发链路、把 URL 解码或前端校验当服务端控制 |
| 数据流与利用构造（§7–§8） | ASCII 端到端逐跳污点图、阳性运行最终拼接出的真实语句/命令/对象形态、脱敏请求序列、多载体表、PoC CLI 与边界 | 只给 payload 不画调用链、把真实私钥/实验机公网 IP 写进请求样例 |
| 动态验证三脚支撑（§9） | 精确环境与观测通道表 + **阳性运行**（脱敏输出/标记/属主/稳定性）+ **阴性对照**（良性输入零标记）+ **门禁对照**（安全分支零标记）+ **负面项/局限** | 只贴 HTTP 200 状态码、只给单侧阳性无对照、隐瞒未证载体或提取限制 |
| 可达性与影响（§10） | 逐跳网络位置、实际执行权限及可触达数据/控制面 | 脱离部署网络假设夸大公网暴露 |
| 分层修复建议（§11） | ① 根除漏洞类；② 输入/权限纵深防御；③ 链头/认证加固；④ 回归测试建议；⑤ 临时运维缓解 | 放之四海而皆准的泛泛清单、脱离具体代码符号的空话 |
| CWE/CVSS 与引用（§12） | 主类/相邻/前置 CWE 理由、CVSS 3.1 逐项取值依据、完整 `dl:/ev:/ar:/env:/ctl:` 索引 | 仅丢一个 CWE 编号或分数无理由、混抄不可解析的伪 ID |
| 总览/覆盖/复核 | 6 节总览与 `coverage_limits.csv` 对齐、完整 `open_items`/`stop_reason`、独立复核原意见并列、严守上游判级原值 | 只写命中项、截断反对意见、私自重排严重度或计数 |

### 2. `g2` 可断言自检

1. 有 accepted PoC 时：6 节总览报告 + 每条 PoC 独立 12 节报告 + `report.json`（含精确 `findings[].report_path`）+ 10 列 `coverage_limits.csv` 全部齐备。
2. 每份单漏洞报告 12 节完整，含关键代码片段、ASCII 数据流图、阳性+阴性对照与如实负面项，且未把多条漏洞混写在同一份文件。
3. 每条结论至少绑定一个可解析上游引用；`confirmed` 同时具备机器观测、复现包与最终盲重放证据。
4. `unauth_rce` 与 `auth_rce` 严格分立；无我方秘密、实验机公网 IP 或个人信息。
5. `open_items`、`stop_reason` 与独立复核意见未被截断，计数与上游原值一致。
