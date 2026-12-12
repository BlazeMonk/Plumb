---
title: "认证RCE拼接与复现规程"
doc_class: "methodology"
owner: "auth_rce_expert"
must_read: true
source: {kind: "manual", ref: "运营者 2026-10-26 指示：由已验漏洞与攻击链拼出认证后 RCE", at: "2026-10-26"}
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
    - "认证前或执行后缺一步 -> partial + open_items"
    - "无法证明目标后端执行了命令 -> partial"
    - "所有候选均有未验原语 -> blocked + open_items"
    - "目标或环境不合法 -> blocked"
    - "预算触顶 -> partial + stop_reason"
  neighbor_boundary: "chain_analyst=链级原语；poc_author=最终脚本固化；auth_rce_expert=认证后执行闭环"
evidence_required:
  - "vuln_refs_verified"
  - "chain_refs_evidence"
  - "runtime_session_ref"
  - "rce_output_ref"
  - "negative_control_ref"
  - "poc_sha256"
  - "poc_invocation"
validity: {as_of: "2026-10-26", review_by: "2027-04-26", target_range: "已验 validated_vulnerability_registry 漏洞与 chain_analyst 输出"}
---

## 概述

本档只把已验漏洞与已有攻击链拼装为一条可在 lab 中复现的「认证身份→命令执行」闭环，不做新链发明、不重写最终 PoC。

## 下一跳

- [applicability_matrix.md](../techniques/applicability_matrix.md) —— 能力分解与链路选择。
- [known_misjudgments.md](../pitfalls/known_misjudgments.md) —— 交付前自查。

## 正文

`[K]` ＝ kernel/wrapper 才有权：派单与输入装配、门禁判定、rework 与终态、冲突台账标记。
`[本]` ＝ auth_rce_expert：读取已验漏洞与攻击链，生成候选执行链，写脚本和证据。

### 1. 输入

只收三类来源，缺任一类先判 `partial`：

- `validated_vulnerability_registry`：每个 `verdict=exists` 的后端可利用漏洞，含逐点 `exploit.md`、`runlog.json`、`ev:` 证据。
- `chain_analyst`：完整链、缺口链、`chain.json`、每步脚本与协作请求。
- 认证与接口上下文：`auth_auditor`、`api_extractor`、`arch_analyst`、`cred_config_hunter` 的相关行与证据。

禁止直接读取未验的静态 candidate、未验漏洞或别的进程私有推理。

### 2. 能力分解

把每个已验漏洞映射到以下能力位上：

```text
login_capability → privilege_capability → read_or_write_capability → command_capability
```

- `login_capability`：可用用户名/密码或可信 token 获取服务端身份。
- `privilege_capability`：把该身份提升到可触发命令执行面的权限。
- `read_or_write_capability`：提供命令执行所需的文件、配置或上传面。
- `command_capability`：真正到达后端解释器、执行器或核心逻辑。

缺任一位，链路只能记 `gap` 并写明可补位的专家。任何两个 `exists` 点之间不允许出现无证据的“必可拼接”。

### 3. 链路选择

1. 优先选步骤最少的闭环。
2. 每一跳都必须回溯到已验漏洞或 `chain_analyst` 已支撑的链步骤。
3. 不同候选链之间要独立复核，不能因为第一个成功就跳过其他可达候选。
4. 需要前端漏洞、一次性向导、宿主机、外网中间人或本地数据库前置的链，一律作废。
5. 只保留与本目标实例和版本一致的链；换产品可用的通用脚本不算交付。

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
2. 输入与认证边界
3. 全量漏洞与链路盘点
4. 选定链路
5. 代码路径与数据流
6. 运行证据与反证
7. 命令与复现
8. 缺口与清理

`repro.md` 固定 5 节：

1. 目标与登录前提
2. 命令
3. 预期输出
4. 失败对照
5. 清理与复核

### 5. `poc.py` 契约

```text
python3 out-{session_id}/poc.py <target-ip> --username <user> --password <pass> --command <cmd>
```

- 单文件、仅标准库、Python ≥ 3.9。
- `--command` 可省，缺省 `id`。
- 参数缺一不可猜测；不得内置 IP、用户名、密码或固定 token。
- 请求与响应必须可见，不能吞掉结果。
- 退出码：`0` 成功、`2` 验证失败、`3` 参数或环境无效。
- 结束时必须打印「已认证」与「命令执行」两段判定。

### 6. 完成判据

`achieved` 只允许出现在同时满足以下条件时：

1. 已用入参完成身份获取。
2. 后端命令输出在目标响应或日志中可见。
3. 有一个未授权阴性对照证明执行不是公开入口直接命中。
4. `evidence.json` 记录 `vuln_refs_verified`、`chain_refs_evidence`、`runtime_session_ref`、`rce_output_ref`、`negative_control_ref`、`poc_invocation` 和 `poc_sha256`。
5. `analysis_report.md` 中每一步都能回溯到已验漏洞或已证实链跳。

只满足步骤 1、2 但缺 3、4 时写 `partial`，不写 `confirmed`。

### 7. 证据与反证

每条候选链都要:

- 说明为什么它属于认证后链。
- 说明它依赖的身份边界与目标内权限。
- 说明它没有依赖外部前提或一次性状态。
- 说明如果移除哪一跳会停止生效。
- 说明它与 `chain_analyst` 后续哪一步或缺口衔接。

### 8. 移交

- 若只差最终稳定化，交 `poc_author`。
- 若缺身份材料或认证源，交 `auth_auditor`。
- 若缺接口或暴露面，交 `api_extractor`。
- 若缺环境，交 `deployment_engineer` 或 `env_doctor`。
- 若缺硬编码凭据证据，交 `cred_config_hunter`。
