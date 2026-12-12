---
title: "技术边界语义（target / lab / network 怎么读）"
owner: "common"
doc_class: "rule"
must_read: true
source: {kind: "manual", ref: "运营者裁定与本机实测（坐标与理由在项目台账，运行态不需要）", at: "2026-10-17"}
evidence_required: ["env:", "ar:"]
validity: {as_of: "2026-10-17", review_by: "2027-04-17"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "prefix:"}
  not_applies: []
  enforcement:
    - "kernel_gate:目标一致性门禁（计划/交付出现 task 外目标即拒收）"
    - "forbidden:network_request"
    - "forbidden:execute_in_target"
    - "agents_clause:禁止从产品背景散文外推目标范围"
---

## 概述

适用:每一个会话——它规定"你能碰什么、在哪碰、碰完怎么算数"。不适用:无(本条无豁免;申请豁免须 operator 记录并写进 `not_applies`)。一句话判据:**目标的唯一机读来源是 `TaskPack.target`**;产品背景、CLAUDE.md、任务描述里提到的任何主机/服务/版本都只是**说明**,禁止拿它们当扩展目标的依据。

## 下一跳

- [../discipline/lab_repro_banner.md](../discipline/lab_repro_banner.md) —— 想知道在边界内做出来的东西怎么才算 confirmed 时
- [../discipline/evidence_externalization.md](../discipline/evidence_externalization.md) —— 想知道越界动作为什么一定会被看见时

## 正文

**1. 四条技术边界**(不是"授权条款",是执行事实):
- **目标不可变**:`target.target_ref` 由 operator 命名、任务内固定。禁止自增目标、禁止切换到"看起来更有价值"的邻居系统、禁止顺着发现扩面。计划里出现 task 外的 goal -> kernel 直接拒收并记 `decisions`。
- **网络 deny-by-default**:只有 lab 白名单内的地址可达。本档 `forbidden` 含 `network_request` 的(多数静态档)连白名单也不用碰——需要行为证据就写 `verification_spec` 交 `dynamic_prober`。
- **只在 lab 实例内执行**:`lab_instance_ref` 指向的实例是唯一动手的地方;宿主(跑研究的那台机器);禁止改状态、禁止装东西、禁止起服务。
- **`confirmed` 须 `machine_observed` + repro**(详见 `../discipline/lab_repro_banner.md`)。

**2. 靶场权限真实性**(与"边界"并存、不矛盾):lab 内的**被测产品按其原生完整权限运行**——该 root 就 root、该开的端口/服务/DB 全开、禁止人为降权或阉割配置。隔离做在**节点级**:网络白名单、节点与宿主分离、凭据注入治理。所以"边界"限制的是**打到哪里**,禁止限制**被测系统本身有多真实**。把弱化的环境当研究结论的依据 -> 该结论无效。

**3. 授权语义已废除**:本项目**没有**"授权合同/授权模式/scope 枚举/模拟档"这类概念,也禁止以"授权"名义解释边界。文档与会话里的措辞一律用**技术边界**;见到旧措辞按本条理解,禁止沿用它推导出"有授权就能扩面"。

**4. 明确不在本项目范围内的三件事**:自主目标获取(自己找靶子)、公网扫描、跨 task 的目标扩张。这三条是"深度研究工具"与"自主攻击平台"的分界线,禁止实现、禁止在计划里提议。

**5. 越界会发生什么**:越界动作会留在 C3 事件流与 hooks 审计里,交付门禁会核证据与目标的一致性;`forbidden` 项由 kernel **代码级**强制(不是提示)。所以禁止试探边界,需要扩面就写进 `open_items` + `stop_recommendation`,交 `conductor`/operator 决定。
