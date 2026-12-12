---
title: "动态前置功能入口恢复"
doc_class: "methodology"
owner: "deployment_engineer"
must_read: false
source: {kind: "incident", ref: "dynamic probe reports required runtime feature route unavailable", at: "2026-11-10"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:deployment_engineer"}
  not_applies:
    - {kind: "expert_id", match: "eq:dynamic_prober"}
  prerequisites:
    - "conductor 传入已验收动态点的 runtime_prerequisite_gap 回执"
    - "基础授权访问成功或产品语义入口可用"
    - "同一逻辑栈、载体和产品身份可在授权范围内观测"
  stop_conditions:
    - "无法确认同一实例或授权边界 -> partial/blocked，退回 conductor 补证据"
    - "官方部署形态确实不包含该功能、未启用或所需官方输入缺失 -> 收口为运行态能力事实"
    - "同一修复假设两轮失败且无新事实 -> partial/blocked"
  neighbor_boundary: "deployment_engineer=部署配置、官方初始化、生命周期、端口映射与运行态能力事实 | dynamic_prober=后续候选点真值复测 | code/restored 材料不得被本档替代 | 本专家不下漏洞结论"
evidence_required:
  - "same_stack_identity"
  - "expected_runtime_function"
  - "dynamic_failure_receipt"
  - "current_route_registration_or_config"
  - "minimal_recovery_action"
  - "post_recovery_or_absence_result"
  - "rollback_or_recovery_point"
validity: {as_of: "2026-11-10", review_by: "2027-05-01"}
---

## 1. 定位

本档处理动态研究已经证明基础访问可用，但已验收点合同要求的**运行态功能入口**在授权访问来源不可用的情况。典型事实是同一点的基础入口或身份验证成功，而指定功能入口在授权来源和同一容器/VM 来源均返回 `404/refused/reset`，导致动态专家无法取得真实对象、执行候选或完成阴性对照。

这是部署/运行态前置事实，不是漏洞结论，也不是泛化的大规模端口扫描。本方法只对齐“当前产品形态是否应暴露该入口，以及如何最小恢复”。

## 2. 必须先对账

1. 核对 conductor 传入的动态回执是否包含：目标/版本、同一逻辑栈身份、授权访问契约、真实候选入口、route-control matrix、授权来源和同容器来源的等效失败、原始证据引用、清理状态。若回执给出 `runtime_prerequisite_gap`，先原样消费其 `kind`、`cause_status`、候选入口、对照结果和证据；初始 `endpoint_unavailable/unresolved` 不是最终根因，不得由 dynamic_prober 或本档凭响应码抢先改写。
2. 复核当前实例身份与启动形态，不得切换到未归因副本。
3. 只针对该功能入口读取部署配置、官方启动参数、初始化/许可状态、路由注册或日志中的首个相关信号。
4. 区分四类事实：映射缺失、进程未启动/初始化未完成、官方功能未启用或未部署、源码内内部入口不作为官方公开入口。

## 3. 有界恢复

优先做最小、可回滚、符合官方形态的修复：

- 若初始化、许可或官方配置导致功能未注册，执行官方初始化/启用流程并复测该入口。
- 若入口属于该产品官方 public entry 但宿主映射缺失，只修复该实例映射，不发布 unknown port，不做全端口扫描。
- 若入口只存在于内部监听且不属于官方公开面，不强行对外发布；记录当前访问来源不可达和内部可达性。
- 若产品当前版本/edition 明确不部署或未启用该功能，写 `runtime_capability_absent_or_disabled`，并用当前配置、官方启动日志或实例证据支撑。

禁止修改目标源码、伪造路由、绕过授权、开放无关端口或为探测便利扩大暴露面。除必需的官方配置修复外，不影响动态研究造成的临时状态；动态专家后续按其合同自行清理。

## 4. 复验与交付

修复后必须晚于修复动作重新从授权来源实测同一入口，并记录状态、协议身份和原始证据。若仍有差异，可按需做一次同容器来源对照，不得反复循环。

恢复诊断和动作只记录在会话工作区；最终仍只交付 `deployment_result.json`，并按当前登录/页面可访问结果更新其中结论。若能力确实不可恢复，写清当前产品形态、无法由部署侧取得的前提和唯一解除条件，不预判漏洞真值。

## 5. 交付状态分层

`Delivery.status` 表示本工单诊断义务是否完成；`route_status` / `recovery_status` 表示目标功能入口的运行态结果。二者不得相互替代。

- `route_status=not_live`：在指定实例、时间、授权来源和请求条件下，目标入口未建立可用性；不等于功能不存在、不等于漏洞不存在。
- `recovery_status=not_restored`：本单的可逆/官方恢复动作没有恢复入口；不表示诊断失败。
- `Delivery.status=complete`：已完整执行本单要求的配置核对、日志/端口/生命周期观测、来源对照、最小恢复尝试、唯一结果文件和真实端态结论；运行态剩余条件只写入可选 `open_items`，不生成额外部署文档。
- `Delivery.status=partial`：本单仍有未执行的指定诊断、未覆盖的来源对照、未交付的产物或证据不足以收口诊断结论。
- `Delivery.status=blocked`：缺少授权通道、实例身份、工具或关键材料，导致核心诊断无法开展。

诊断义务完成后，不得因路由仍不可用、恢复失败或下游 dynamic 前置未解除而把顶层 Delivery 降为 `partial`。已有等效诊断回执且实例、配置、入口或授权来源没有变化时，后续不得重派同等诊断，也不得重复探测同一路径；新工单必须携带新的诊断问题、实例事实或修复回执。

`route_status=not_live` 的证据边界必须保持精确：无对应端口监听可证明该端口当前未监听；404 可证明该请求路径未建立目标入口可达性。除非另有路由注册/日志/官方形态证据，不得升级为“产品不支持该功能”或“路由必然不存在”。

## 6. 交接

成功恢复时，conductor 只在收到 accepted 的 `env_state` 后复测原动态点；仍不可用时，dynamic_prober 依据已闭合的运行态事实和点合同输出 `inconclusive_with_blocking_observation`；不得仅凭 404 与阳性对照失败写 `not_exists`。本专家不得把“容器 Up、进程在、端口监听、源码存在该类”当成当前运行态入口已可用。
