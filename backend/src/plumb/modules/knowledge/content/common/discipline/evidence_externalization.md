---
title: "证据外置纪律（结论必须挂外置证据）"
owner: "common"
doc_class: "rule"
must_read: true
source: {kind: "manual", ref: "运营者裁定与本机实测（坐标与理由在项目台账，运行态不需要）", at: "2026-10-17"}
evidence_required: ["ev:", "ar:"]
validity: {as_of: "2026-10-17", review_by: "2027-04-17"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "prefix:"}
  not_applies: []
  enforcement:
    - "kernel_gate:证据存在性门禁（所引 ev:/ar: 必须在外置库真实命中）"
    - "forbidden:direct_write_evidence_dir"
    - "forbidden:modify_evidence_store_directly"
    - "agents_clause:交付前自检每条 claim 是否挂 ev:/ar:"
---

## 概述

适用:所有档的所有结论型交付(`findings[]`、`goal_coverage[].reason`、`exit_gate_coverage[].reason` 里的判断句)。不适用:纯程序性状态(心跳、租约、预算读数)——那些走 C0/C3,不需要证据。一句话判据:**凡是"我认为 X 成立"的句子,必须能指回一个 `ev:` 或 `ar:`;指不回去就写成 `open_items`,禁止写成结论。**

## 下一跳

- [reading_protocol.md](reading_protocol.md) —— 想确认"读到的知识"与"取到的证据"分别怎么记时
- [citation_format.md](citation_format.md) —— 要写引用时(六类前缀各指什么、`kb:` 怎么算合法)

## 正文

**1. 证据只走 C2 通道,禁止直写目录。** 原始观察(请求响应对、命令输出、文件片段、二进制偏移)经证据 API(合同 §1 通道表 C2 行)落库,拿回 `ev:` id;结构化产物(模型、清单、矩阵、台账、报告)落 `ar:` 工件。绕过 API 直接往证据目录写文件 = `forbidden`,而且会丢掉 sha256 与大小上限这两件事。

**2. 每条证据的三个不变量**:① `sha256`(内容寻址,用于事后核"我引的还是不是当时那份");② 单条 **64 KiB** 上限(超了就截断存预览 + 指回原件,禁止把整份 log 塞进证据库);③ **`ev:` 是原始观察,`ar:` 是加工产物**——把加工结果当原始观察引用,等价于用自己的推断给自己作证。

**3. 存在性门禁是机械的。** 交付写入时 kernel 会核所引 id 是否真实命中外置库;缺失即**拒写**(不是警告)。所以「先写结论、回头补证据」这条路不存在;写不出 id 的那一刻,就该改成 `open_items`。

**4. 原子发布保证"没有半写证据"。** 证据以临时文件 + fsync + 硬链接发布,因此崩溃/hang/被 kill 之后不会出现半截文件;恢复判定也**只看 `delivery_committed` 与 `deliveries` 表**,禁止以心跳末态推断"证据应该写完了"。

**5. 秘密处理(2026-10-19 改判)**:目标自身的秘密——默认口令、硬编码凭据、license key、序列号、私钥、token、cookie——属**研究结论**,按**原值**写进交付、证据库与最终产物(技术分析文档与 PoC);脱敏预览纪律已撤销,高熵抽查不再作为门禁。仍然禁止入库的是**我方**的东西:lab 访问口令、我们自己的账号 token、Keychain 值、会话 hash,一律不写进 `kb/`、各档 `out-{session_id}/` 与产品级文档。lab 实例需要的凭据由节点级注入提供,会话只在 `env:` 引用里指向「已注入」这一事实;结项由 `env_restorer` 关闭资源并存档。

**6. 当前产品边界**(与证据判定并立):任何带出技术名、厂商名、路径、端口、服务状态或新建字段的值,都必须回指当前 TaskPack、当前制品或当前环境证据。历史会话、相邻产品、模型常识或推测中的名称不得进入交付;证据不足时保持合同字段的空值并登记缺口。**7. 什么不算证据**（本条最常被违反）:模型自评与置信度、"看起来不可能"、二手博客/write-up 的结论、自己另一条推断、被截断的命令输出(`| head` 之后才出现的结论行)、没有作用域的 0 命中("本产品无";禁止推广成 "产品线无",必须有阳性对照)。这些可以写进 `open_items` 或 `source` 作线索,禁止当 `ev:`/`ar:` 用。
