---
title: "结论反驳技法矩阵"
doc_class: "technique"
owner: "review_falsifier"
must_read: true
source: {kind: "manual", ref: "运营者裁定 2026-10-26；expert_io_contracts §4.2；common/contract/vuln_per_point_audit.md", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "stage", match: "eq:S14"}
  prerequisites:
    - "已按规程完成必要条件拆解"
    - "结构化 claim 与原始证据可回溯"
    - "只读制品、配置、源码或既往运行记录可用"
  falsify_by: "任一成立即降级：需请求目标或修改状态 -> open_proof_gap；制品不可读 -> extractor/code_restorer；无法识别必要条件 -> 原 expert；运行态绑定不符 -> sca_analyst/chain_analyst。"
  failure_modes:
    - "反驳相邻功能或相似 payload，而非当前 claim_id"
    - "把上游正确结论当作反证强度"
    - "无正向证据时解释 0 命中"
    - "把静态反驳或 survives 写成动态验证成功"
evidence_required:
  - "每个 claim 至少一条可回溯 rebuttal_method"
  - "反驳范围、正向证据和证据位置可复算"
  - "驳回条件必须附带 next_expert"
validity: {as_of: "2026-10-26", review_by: "2027-04-26", target_range: "只读判别面上的漏洞点与攻击链结论"}
---

## 概述

本矩阵回答“如何反驳”：优先找一票否决条件，再复核范围、控制位、版本和最终效果。每条反驳必须绑定 claim_id、作用范围和原始证据。

## 下一跳

- [结论证伪规程](../methodology/investigation_protocol.md) —— 判定线与输出语义。
- [误判与无结果归因](../pitfalls/known_misjudgments.md) —— 空命中与证据不足处理。
- [逐点审计契约](../common/contract/vuln_per_point_audit.md) —— 漏洞点对象结构。
- [交付纪律](../common/discipline/delivery_discipline.md) —— `partial/blocked` 与覆盖缺口。

## 正文

### 1. 技法选择

```text
读当前 claim
→ 找一票否决条件
→ 核验源码、配置、制品或既往证据
→ 对照正向证据、控制点与版本绑定
→ 只读无法判定时转 open_proof_gap
```

优先顺序：入口或链路断点；实际生效控制；版本与运行态漂移；材料或接口不匹配；最终效果夸大；上游推理错误。

### 2. 漏洞点反驳矩阵

| 被攻击条件 | 反驳动作 | 证据要求 | 驳回后 next_expert |
|---|---|---|---|
| 制品与版本匹配 | 核对指纹、组件版本、路径和运行态 | 制品哈希或版本清单 | `sca_analyst` / 原 `vuln_*` |
| 入口可达 | 核对 bind、ingress、gateway、协议和方法 | 路由表或运行时快照 | `api_extractor` |
| 结构化对象完整 | 复核 `point.json`、source、sink、路径、控制和证据引用 | claim object 与原始证据 | 原 `vuln_*` |
| 输入可控 | 核对参数来源、包装点和调用关系 | `file:line`、schema 或调用链 | 原 `vuln_*` |
| source 到 sink 贯通 | 找修复、分支、覆写、净化或调度阻断 | 路径与中间约束 | 原 `vuln_*` / `arch_analyst` |
| sink 有效 | 复核 sink 类型、返回值消费、组件配置和调用条件 | sink 行、配置键、组件版本 | 原 `vuln_*` / `sca_analyst` |
| 控制实际不存在 | 穷举 filter、gateway、middleware、运行时加固和业务拦截点 | 注册与执行顺序 | `auth_auditor` |
| 控制可被绕过 | 对编码、协议、大小写、规范化和 scope 变体做静态一致性核验 | 同一控制点证据 | `bypass_tester` |
| 触发状态可用 | 核对角色、状态初始化和 service 前置 | 配置或运行时记录 | `arch_analyst` |
| 影响真实 | 核对进程权限、隔离、回显来源和副作用 | 实际效应证据 | `arch_analyst` / `dynamic_prober` |

### 3. 攻击链反驳矩阵

| 被攻击条件 | 反驳动作 | 证据要求 | 驳回后 next_expert |
|---|---|---|---|
| 步骤顺序 | 核对依赖、初始化、状态写入和事务边界 | 步骤、handler、状态机或部署配置 | `chain_analyst` |
| 材料可用 | 核对凭据、token、证书、license、文件和版本 | 原始配置或制品证据 | `cred_config_hunter` / `chain_analyst` |
| 材料用途 | 核对消费方是否读取、解密、解析或导入该材料 | 消费方 `file:line` | `chain_analyst` |
| 授权状态 | 找跳层、租户隔离、admin-only、本地请求或外部身份绑定 | 中间件、权限模型或入口请求 | `auth_auditor` / `arch_analyst` |
| 控制面 | 找实际 enforcement point 与被声称绕过的差异 | filter、gateway 或中间件执行序 | `bypass_tester` |
| 接口要求 | 校验协议、方法、参数、序列化、版本和大小限制 | 请求处理代码或 schema | `api_extractor` |
| 运行态绑定 | 核对版本、哈希、实例、容器和服务指纹 | fingerprint、镜像或实例证据 | `chain_analyst` / `sca_analyst` |
| 步骤副作用 | 找写入顺序、回滚、失效、租户互扰或异步竞争 | 事务、状态提交或行为记录 | `chain_analyst` |
| 最终效果 | 区分命令执行、文件读写、身份获取、数据访问和理论原语 | 实际 sink 或业务返回 | `chain_analyst` / `review_attack_validator` |
| 动态证据断层 | 核对 dynamic marker、响应和控制组 | 运行记录与控制组 | `dynamic_prober` |

### 4. 移交映射

| next_expert | required_analysis |
|---|---|
| 原 `vuln_*` | 修正 claim、source/sink、污点路径、控制点、触发状态或证据 |
| `chain_analyst` | 修正步骤、材料用途、身份条件、运行态绑定或最终效果 |
| `extractor` / `code_restorer` | 补齐可读源码、反编译产物、配置或符号 |
| `api_extractor` | 重核网络暴露面、路由、协议和接口兼容性 |
| `arch_analyst` | 重核组件拓扑、进程权限、状态初始化和信任边界 |
| `sca_analyst` | 重核组件版本、发行形态、补丁线和 CVE 匹配 |
| `auth_auditor` | 登记控制点、执行顺序、作用域和生效条件 |
| `bypass_tester` | 实测控制绕过可行性并给出方案 |
| `cred_config_hunter` | 复核硬编码材料、路径、消费方和可用性 |
| `dynamic_prober` | 生成验证脚本、控制组并复核运行时行为 |
| `review_attack_validator` | 对静态未被推翻的结论做终态重放 |
| `intel_scout` | 补版本线、公开补丁、历史漏洞或根因材料 |

`required_analysis` 必须写具体对象和期望产物，如“复核 point_id P 的 filter chain，更新 blocking_controls”。禁止只写“继续分析”或“补充证据”。

### 5. 记录要求

`counter_evidence.csv` 逐反驳动作记录 challenge question、方法、scope、正向对照、证据、驳回理由和 next_expert。`verdicts.csv` 逐 claim 记录 verdict、claim_holds、attacked_condition、rebuttal_reason 和移交信息。0 命中必须有正向对照；截断输出、超时和沉默不能当作反证。
