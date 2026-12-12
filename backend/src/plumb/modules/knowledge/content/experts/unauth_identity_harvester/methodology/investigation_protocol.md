---
title: "未授权身份收割复现规程"
doc_class: "methodology"
owner: "unauth_identity_harvester"
must_read: true
source: {kind: "manual", ref: "运营者 2026-10-26 指示：由已验漏洞与攻击链从未授权前置直接取得可用身份", at: "2026-10-26"}
annex: []
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S15"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
  prerequisites:
    - "validated_vulnerability_registry 已验漏洞清单可读"
    - "chain_analyst 的链路与参考证据可读"
    - "认证与接口上下文可读"
    - "lab 实例与环境指纹可回溯"
  stop_conditions:
    - "目标不认收割身份 -> partial"
    - "无法证明常规运行态 -> partial"
    - "所有候选均缺已验原语 -> blocked + open_items"
    - "目标或环境不合法 -> blocked"
    - "预算触顶 -> partial + stop_reason"
  neighbor_boundary: "chain_analyst=链级原语；auth_rce_expert=认证后执行；unauth_identity_harvester=身份获取原语"
evidence_required:
  - "vuln_refs_verified"
  - "chain_refs_evidence"
  - "harvested_identity_material_ref"
  - "runtime_acceptance_ref"
  - "negative_control_ref"
  - "poc_invocation"
  - "poc_sha256"
validity: {as_of: "2026-10-26", review_by: "2027-04-26", target_range: "已验 validated_vulnerability_registry 漏洞与 chain_analyst 输出"}
---

## 概述

本档把已验漏洞与现有攻击链拼成「服务端未授权入口→目标真实承认的合法身份」的最短闭环；重点不是本地构造 token，而是服务端接受并使用这个身份。

## 下一跳

- [applicability_matrix.md](../techniques/applicability_matrix.md) —— 身份链路与验收方式。
- [known_misjudgments.md](../pitfalls/known_misjudgments.md) —— 交付前自查。

## 正文

`[K]` ＝ kernel/wrapper 才有权：派单与输入装配、门禁判定、rework 与终态、冲突台账标记。
`[本]` ＝ unauth_identity_harvester：读取已验漏洞与攻击链，生成身份获取原语，写脚本和证据。

### 1. 输入

只收三类来源，缺任一类先判 `partial`：

- `validated_vulnerability_registry`：`verdict=exists` 的后端可利用漏洞，含逐点 `exploit.md`、`runlog.json`、`ev:` 证据。
- `chain_analyst`：完整链、缺口链、`chain.json`、每步脚本与协作请求。
- 认证与接口上下文：`auth_auditor`、`api_extractor`、`arch_analyst`、`cred_config_hunter` 的相关行与证据。

禁止直接读取未验静态 candidate、未验漏洞或别的进程私有推理。

### 2. 身份边界分解

把每个已验漏洞映射为:

```text
unauth_entry -> identity_material_creation -> identity_signature_or_storage -> runtime_acceptance
```

- `unauth_entry`：无需登录即可触达目标服务。
- `identity_material_creation`：通过已验漏洞产生 token、session、cookie、序列化身份对象或等效身份材料。
- `identity_signature_or_storage`：材料进入目标原生的签名或存储链路。
- `runtime_acceptance`：目标服务用这个身份响应一个需要身份的请求，且该响应可由受控用户验证。

缺任一位只能记 `gap` 并写明可补位的专家。任何“只需看起来像 token”的推论不算身份。

### 3. 链路选择

1. 优先选不需认证、且只依赖常规运行服务的最短链。
2. 每一跳必须回溯到已验漏洞或 `chain_analyst` 已支撑的链步骤。
3. 依赖前端漏洞、一次性安装向导、宿主机文件、MITM 或本地数据库预置的链，一律作废。
4. 不能用离线解密或本地签名代替目标服务端接受。
5. 每条候选链都要比较明细，不能因为第一条成功就停。
6. 若需要不可逆写入目标身份数据，先记录副作用与清理方式；不清理则只能 `partial`。

### 4. 输出

路径固定为：

```text
out-{session_id}/
├── analysis_report.md
├── repro.md
├── poc.py
└── evidence.json
```

`analysis_report.md` 固定 8 节：

1. 目标与结论
2. 输入与身份边界
3. 全量漏洞与链路盘点
4. 选定链路
5. 代码路径与数据流
6. 运行事实与反证
7. 复现与移交
8. 缺口与清理

`repro.md` 固定 5 节：

1. 目标与运行态前提
2. 命令
3. 预期输出
4. 失败对照
5. 清理与复核

### 5. `poc.py` 契约

```text
python3 out-{session_id}/poc.py <target-ip> --username <user>
```

- 单文件、仅标准库、Python ≥ 3.9。
- 不得内置目标 IP、用户名或固定身份 token。
- 必须依次输出：
  1. 收割得到的身份材料或引用；
  2. 使用该身份访问受保护接口的请求；
  3. 目标接受并返回身份所属用户的证明。
- 退出码：`0` 成功、`2` 验证失败、`3` 参数或环境无效。

### 6. 完成判据

`achieved` 只允许出现在同时满足以下条件时：

1. 该链完全由已验漏洞或已支撑的 `chain_analyst` 步骤构成。
2. 目标在常规运行态下接受收割身份，并在受保护接口返回可验证结果。
3. 存在一个无身份阴性对照，证明同一请求本身不公开可用。
4. `evidence.json` 记录 `vuln_refs_verified`、`chain_refs_evidence`、`harvested_identity_material_ref`、`runtime_acceptance_ref`、`negative_control_ref`、`poc_invocation`、`poc_sha256`。
5. `analysis_report.md` 能逐跳说明代码路径和证据。

只在离线产生字符串、没有服务端接受时，必须 `partial`，不写 `confirmed`。

### 7. 证据与反证

每条候选链都要：

- 说明初始请求的未授权性质。
- 说明身份材料的产生方式。
- 说明身份如何通过目标原生校验或存储。
- 说明后续受保护请求为何证明身份成立。
- 说明移除哪一跳会失败。
- 说明该链是否会留下持久身份数据，如何清理。

### 8. 移交

- 若只差最终稳定化，交 `poc_author`。
- 若差认证流程细节，交 `auth_auditor`。
- 若差接口或暴露面，交 `api_extractor`。
- 若差硬编码凭据，交 `cred_config_hunter`。
- 若差环境，交 `deployment_engineer` 或 `env_doctor`。
