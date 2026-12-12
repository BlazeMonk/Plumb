---
title: "已验原语到消费者接口的适用边"
doc_class: "methodology"
owner: "chain_analyst"
must_read: true
source: {kind: "manual", ref: "operator 2026-11-17 instruction: target-directed consumer binding for validated primitives", at: "2026-11-17"}
annex: []
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S15"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
  neighbor_boundary: "validated_vulnerability_registry=上游已验原语 | 静态/接口/架构材料=候选消费者 | chain_analyst=目标反推、适用边与当前 runtime 全量自测闭环（不再回调 dynamic_prober） | kernel=终态"
  prerequisites:
    - "active/ready registry 已注入，运行环境绑定可读"
    - "接口/路由清单、攻击面、还原源码或配置档案按目标缺口条件可得；无关档案不得阻塞"
    - "完整专家名册可读取，用于交接缺口"
  stop_conditions:
    - "registry 或目标运行态缺失 -> blocked"
    - "关键使用边未 runtime_verified -> 不能宣称为 complete"
    - "适用性证据缺失 -> binding_state=unknown 并形成 gap"
    - "目标导向搜索已无可行候选且缺口可执行 -> 不要求无限枚举"
evidence_required:
  - "primitive_refs_and_registry_snapshot"
  - "target_requirement_decomposition"
  - "candidate_consumer_refs"
  - "applicability_evidence_refs"
  - "residual_controls"
  - "consumer_binding_states"
  - "runtime_evidence_refs"
---

## 概述

已验原语不是某个 URL，也不等于所有同类接口自动可用。它是"在已记录的前置条件下可以提供的能力"。链构造的核心是一次目标反推：先算出最终效果还缺哪些能力，再把已验原语作为锚点，去候选消费者和材料生产者中验证能否补上这些能力。

## 正文

## 1. 原语分解

从 registry 与 `dynamic_verification_result.json` 提取：witness（原证入口）、capability（可复现能力）、preconditions（`exploitation_conditions`）、mechanism（访问/派发/执行语义）、environment（实例指纹）与 residual_controls。witness 不等于可调用接口全集。

## 2. 目标反推

以最终目标（优先未授权 RCE）反写能力图：初始身份与入口 → 受保护消费者 → 消费者所需参数/状态/令牌 → 材料生产者 → 能补齐条件的已验原语或正常辅助功能 → 尚缺的适用边。搜索必须有界，不得无边界重做全量审计。

## 3. 候选消费者适用表

| 检查项 | 核心核对点 |
|---|---|
| 访问/派发链 | 消费者是否经过等价访问判定与路径规范化/派发解析 |
| 请求形态与绑定 | method/path/query/body/header 能否保留并落到真实目标而非 fallback |
| 后续控制与环境 | 角色/对象/token/CSRF 控制是否仍拦截；是否属同一运行实例 |
| 参数与状态前置 | 所需参数/对象 ID 能否在链内通过正常功能或前置原语取得 |

正常功能不是漏洞，但若能产出后续步骤真实消费的材料（如 token、对象 ID、注册会话），必须记录来源与消费路径。

## 4. 适用边状态

- `runtime_verified`：当前目标实例上实跑进入消费者并取得预期结果（唯一支撑 `complete`）；
- `statically_supported`：静态证据匹配但尚未实跑（只能作候选或 gap）；
- `proposed` / `incompatible` / `unknown`：未验证、明确不匹配或缺证据，不能被原始 registry 的 exists 覆盖。

### 4.1 组合边验证责任（专家内部闭环）

`chain_analyst` 是当前授权 runtime 内全部跨原语组合边、条件消解与端到端攻击链的**唯一闭环验证者**。得到候选 consumer 后，直接在授权 lab 构造最小请求与完整 `exploit.py`，主动解决 CSRF/状态/格式/盲测等工程障碍并记录阴性对照与证据；请求符合预期时把该边升级为 `runtime_verified`，支撑下游链为 `complete`。**严禁再回调、转发或移交 `dynamic_prober`**；经有界自测仍无法闭环时如实登记 `gap` 收口。

### 4.2 Runtime-snapshot mismatch

Before testing a candidate consumer, construct a runtime binding comparison:

- `expected_binding`: the environment or runtime snapshot recorded with the accepted primitive;
- `observed_binding`: the current target binding from `taskpack` or the injected runtime environment;
- compare only product/build identity, runtime instance identity, network binding, startup epoch, and configuration generation where the target host supplies them.

If immutable runtime identifiers disagree, set the consumer binding to `incompatible` with `missing_reason=runtime_snapshot_mismatch`. If a required identity field is unavailable, set it to `unknown` with the same subreason. Either result remains a candidate or gap; it cannot become `runtime_verified` or complete.

A runtime-snapshot mismatch is not a breakthrough result and does not refute the historical primitive. That primitive remains an accepted capability under its previously recorded binding. Record the expected and observed field values and do not continue source or environment exploration merely to explain the mismatch. Use at most one current-runtime witness or baseline control when needed to classify the observed response, then stop and record the discrepancy. Do not bounce the chain back to `dynamic_prober`: if the current runtime supports bounded self-replay, `chain_analyst` performs that replay itself and records `runtime_verified` only when the current binding and observed result agree; otherwise close the discrepancy cleanly as a `runtime_snapshot_mismatch` gap.

## 5. 证据与交接

候选多时按"缺失能力最小、环境匹配最强、授权开销最低"优先。创建辅助材料后必须回到原图检查它是否实际消费；未消费则记 `unused_reason`。

`binding_state=statically_supported` 时，`chain_analyst` 直接在当前授权 runtime 中完成可复核的自测闭环；自测成功则升级为 `runtime_verified`，**不再回调或转派 `dynamic_prober`**。仅当自测确认缺乏上游静态事实无法闭环时登记精准 gap：缺接口、路由或参数契约时交 `api_extractor`；缺身份模型时交 `auth_auditor`；缺配置或路径绑定时交 `arch_analyst` / `extractor` / `code_restorer`。所有 gap 写可执行下一步和 owner。 A runtime-snapshot mismatch must carry expected_binding, observed_binding, the exact mismatched fields, the affected consumer binding, any reproducible current-runtime control, and the owner responsible for re-verifying the edge.

## 6. 反过拟合

禁止把特定语言、框架、类名或路径写入通用规则；只描述层间通用语义（访问与派发、原始与规范化、生产者与消费者、静态注册与运行装载）。
