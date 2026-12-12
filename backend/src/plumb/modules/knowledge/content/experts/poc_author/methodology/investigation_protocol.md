---
title: "RCE PoC 固化规程"
doc_class: "methodology"
owner: "poc_author"
must_read: true
source: {kind: "manual", ref: "operator 2026-10-26", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:poc_author"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
  prerequisites:
    - "上游链已贯通且有每跳证据；认证后链有 auth_rce_expert 闭环"
    - "常规运行态未认证链有 chain_analyst 或等效已验链"
    - "lab 环境、目标指纹、恢复点与运行许可齐备"
    - "可执行 command 为无害验证命令，缺省 id"
  stop_conditions:
    - "无已验 RCE 链 -> blocked 并回交 chain_analyst"
    - "链未闭合或只能构造原始漏洞请求 -> partial 并登记缺口"
    - "同 lab 3 次重跑失败 -> partial/rework，禁止交付"
    - "需要脚本入参之外的人工前置 -> blocked 并回交上游专家"
    - "budget 触顶 -> partial，已固化项和差集全部登记"
  neighbor_boundary: "chain_analyst=组合贯通 | auth_rce_expert=认证后 RCE | unauth_identity_harvester=常规态身份原语 | dynamic_prober=逐点验证 | review_attack_validator=终调 | env_restorer=环境恢复 | kernel=派单门禁 | 禁止本档=新造链、补漏洞、宣布 confirmed、交付非 RCE 脚本"
evidence_required:
  - "每个 PoC 的 script_sha256"
  - "同 lab 3 次 runlog 与环境指纹"
  - "命令由目标后端执行的机器证据"
  - "上游链每跳的 verified 引用"
  - "残留与清理结果"
---

## 正文

### 1. 接收与分类

逐条读取上游 RCE 分母。只有每个关键跳都能回溯到已验漏洞或已验链工件时才可固化；缺任一跳就是 `partial` 或 `blocked`，不得补造调用、补写 payload 或临时改环境。

固定两类：

- `unauth_rce`：调用者不需要提供账号或密码；脚本必须在**已完成正常首次初始化并修改出厂初始密码的生产稳态**下独立到达命令执行。依赖文档化出厂初始管理员口令或标准首次登录强制改密/EULA 流程获取会话的链，不属于 `unauth_rce`，必须归入 `auth_rce`；若素材依赖未授权链产生账号，只允许使用上游已验真未授权身份路径，禁止预留手工造号。
- `auth_rce`：调用者必须提供有效 `username` 和 `password`；脚本必须先完成登录并进入后续 RCE 链。

两类不能合并。若都存在，分别输出 `out-{session_id}/poc/unauth_rce/<chain_id>/poc.py` 与 `out-{session_id}/poc/auth_rce/<chain_id>/poc.py`；同一 `auth_mode` 有多个已验稳定链时，每条链独立目录。只有 payload 写法不同、代码路径相同的变体只记为脚本报错路径，不新增交付目录。

### 2. PoC 构造

每个脚本固定做四件事：

1. 校验输入并归一化目标地址；
2. 完成 `unauth_rce` 的材料前置或 `auth_rce` 的登录；
3. 复用已验链路下发 `command`;
4. 从同通道或可用证据 API 回读命令执行结果。

脚本必须绑定当前产品与版本，不能只替换 IP 后就跨产品复用。内部步骤要能定位失败阶段，不吞错误。若链路含上传、SSRF、文件写、身份获取、二次 hop 或带外通道，任何一步不稳定就回上游，不强固化为假脚本。

成功标准不是“漏洞请求返回 200”，而是 command 在目标后端执行并有可复核结果，例如命令输出、目标日志、受控观察点或唯一 marker。只有攻击方进程本地 echo、前端提示、通用错误页或状态码差异不算成功。

### 3. CLI 固定

未认证：

```text
python3 poc.py <target-ip> ["<command>"]
```

认证后：

```text
python3 poc.py <target-ip> ["<command>"] --username <username> --password <password>
```

约束：

1. `<target-ip>` 支持域名、IP、`host:port` 或 URL，其他地址语义由输入自带，不得拆端口参数；
2. `<command>` 可省，默认 `id`；
3. 只允许 auth 增补 `username/password`，且均为必填；
4. 禁止其他必填参数与长选项；
5. 禁止在脚本、注释、示例中写入实际 IP、账号、密码、token、序列号或历史环境；
6. 开头必须打印固定字段的用法说明，函数命名与错误文本可控。

### 4. 稳定性与证据

脚本至少经历三对照质检，不做无底线重试。先做不含 command 的对照，再执行默认 `id`，最后执行指定 command；三次完整重跑均须以同一 command 判定成功。

必须输出三组事实：

1. 负性对照：原入口或常规请求在下发 command 前不产生相同执行标记；
2. 施加：执行 `command` 后目标侧出现命令输出或 marker;
3. 复原/清理：移除或复位脚本引入的状态，检查产物、账号、会话、上传物与进程残留。

完成三对照后，同一 lab 指纹继续完整重跑 3 次。每次 `poc.py` 调用都记录 stdout、stderr、exit code、命令结果摘要、时间戳和目标指纹。任一次失败即交付 `partial` 或 rework。

### 5. 输出文件

`poc_index.csv` 固定 20 列：

```csv
poc_id,auth_mode,chain_id,source_expert_id,input_contract,script_path,script_sha256,
default_command,stability_runs,stability_result,rce_marker,evidence_refs,
negative_control_ref,cleanup_state,target_product,target_version,
poc_invocation,runlog_refs,status,notes
```

`auth_mode` 只允许 `unauth_rce|auth_rce`。`stability_result` 只允许 `3_of_3|failed|not_run`。状态禁止写 `confirmed`，用 `stable_artifact|failed|refuted|not_run`。

每个 PoC 固定目录：

```text
out-{session_id}/poc/<auth_mode>/<chain_id>/
├── poc.py
├── repro.md
└── evidence.json
```

`repro.md` 固定五节：目标与版本、命令行、脚本步骤、预期输出与判据、失败对照与清理。

`evidence.json` 固定顶层键：`poc_id`、`auth_mode`、`chain_id`、`target_fingerprint`、`verified_chain_refs`、`negative_control_ref`、`rce_command_ref`、`runlogs`、`stability_result`、`poc_sha256`、`residue_state`、`notes`。

### 6. 报告

`analysis_report.md` 固定十节：

1. 结论摘要；
2. 输入与 RCE 分母；
3. 未认证 RCE 固化结果；
4. 认证后 RCE 固化结果；
5. 脚本入参与执行步骤；
6. 三对照与三次重跑；
7. RCE 证据与反例；
8. 残留与清理；
9. 未固化链与缺口；
10. 移交。

报告只描述本档固化事实，不改上游结论，不写 `confirmed`。
