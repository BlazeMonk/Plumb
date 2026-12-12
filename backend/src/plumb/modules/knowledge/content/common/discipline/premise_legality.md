---
title: "前提合法性（每个前提须出厂默认成立；禁止自建触发端点）"
owner: "common"
doc_class: "rule"
must_read: true
source: {kind: "manual", ref: "运营者裁定与本机实测（坐标与理由在项目台账，运行态不需要）", at: "2026-10-19"}
evidence_required: ["ev:", "ar:"]
validity: {as_of: "2026-10-19", review_by: "2027-04-19"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "prefix:"}
  not_applies: []
  enforcement:
    - "kernel_gate:链的任一前提缺「出厂默认」证据即 fail"
    - "forbidden:self_build_trigger_endpoint"
    - "agents_clause:前提不合法 -> 降 candidate 并写明缺哪个前提，禁止保留为已验证"
---

## 概述

链的每个前提都必须是**出厂默认值下已成立**的行为。本篇是这条规则与「禁止自建触发端点」的活形式;档内只写指针。

## 下一跳

- [research_scope_redlines.md](research_scope_redlines.md) —— 范围红线(禁止清单,条目会随裁定增补)
- [evidence_externalization.md](evidence_externalization.md) —— 前提证据怎么外置成 `ev:`/`ar:`

## 正文

### 1. 禁止以"默认关闭的选项"当前提

- **禁止**前提依赖默认关闭的开关、可选组件、需显式配置的路由。点名例:Express `preservePath: true`(默认 `false`)。
- 举证:配置项声明位 `file:line`/官方文档锚点/发行版默认值,三选一并落成 `ev:`/`ar:`。
- 禁止以「可能存在」「通常会开」当前提;禁止拿被我们改过的实例配置当默认。
- 后果:链不得进 `findings`;降 `candidate`+写明缺哪个前提、谁能确认;`open_items` 记一枚(派单归 `[K]`)。

### 2. 禁止自建"触发条件端点"制造利用条件

- **禁止**自己写 exec/eval/import/写文件/加载模块类接口来制造利用条件,再拿它当链的一环。
- 例外(观测型):仅回显 `req.*`、仅 stdout、不执行危险原语 -> 可用于取证;禁止进链的成立路径;须标注"本端点为取证所建、非产品原有"。
- 后果:把自建端点当链一环 -> **整链作废**,按 `research_scope_redlines.md` §2 写入 `open_items`。

### 3. 出厂默认配置 ≠ 未完成首次初始化的开箱瞬态（生产稳态生存测试）

判定一条链能否标为 **`unauth_rce`**，必须通过**生产稳态生存测试（Steady-State Survival Test）**：假设目标已完成正常部署上线（管理员已完成首次登录、初始化/EULA 与文档化初始密码修改，其余功能保持默认配置不变），攻击链是否仍能无凭据打通？
- **合法 `unauth_rce`**：真实 Pre-Auth / 认证绕过 / 路由绕过 / 无需旧口令的任意改密，或**正常改密后仍持久有效的隐藏未文档化后门账号、不可轮换硬编码内部服务账号与通用签名/加密密钥**。
- **必须归为 `auth_rce`（严禁标 `unauth_rce`）**：依赖**文档化出厂初始管理员口令**（含配合“校验旧口令 + 仅对首次登录强制改密标志生效”的标准首次登录改密/EULA 流程）获取管理员会话的链——该流程属合规初始化设计而非认证漏洞，生产改密后立即失效；未完成一次性安装向导的裸机抢注同理，不得归入常规运行态 `unauth_rce`。

### 4. 分工

- 前提是否合法=本篇;这招在合法前提下适不适用=档内 `falsify_by`/`failure_modes`。
- 前提不合法 -> 直接走后果,禁止再跑 `falsify_by` 试图救回。
- 前提合法但只到静态层 -> 标「**待运行实例证据**」+移交档名(真跑 `dynamic_prober`、重放 `review_attack_validator`),禁止简写成「待实测」。
