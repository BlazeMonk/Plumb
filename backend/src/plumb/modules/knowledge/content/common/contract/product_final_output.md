---
title: "产品最终产物规范（analysis_report.md + RCE PoC 交付目录 + 可写路径白名单）"
owner: "common"
doc_class: "rule"
must_read: false
source: {kind: "manual", ref: "运营者裁定 2026-10-19；2026-10-26 裁决：最终 RCE PoC 必须稳定执行 command，未认证与认证后同时存在时分别生成，认证后仅新增 username/password；2026-10-28 裁决：专家运行态 work/out 必须带 {session_id} 后缀隔离", at: "2026-10-28"}
evidence_required: ["dl:", "ev:", "ar:"]
validity: {as_of: "2026-10-28", review_by: "2027-04-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "prefix:"}
  not_applies: []
  enforcement:
    - "kernel_gate:write_path_whitelist（过程只准写本档 work-{session_id}/，最终只准写本档 out-{session_id}/，使用无会话后缀目录或越界写入即 fail）"
    - "kernel_gate:最终报告名逐字符等于 analysis_report.md；每个最终脚本名均为 poc.py，改名或非 Python 即 fail"
    - "kernel_gate:poc_author 必须按 unauth_rce 与 auth_rce 分别生成目录；两类同时存在时缺任一类即 partial，不得混合成一个脚本"
    - "kernel_gate:unauth PoC 入参仅 target-ip 与可选 command；auth PoC 仅新增 username/password；出现其他必填参数即 fail"
    - "kernel_gate:PoC 不得只用状态码、回显或前端差异替代后端 command 执行证据"
---

## 概述

产品结项的核心产物是完整技术分析报告与**稳定实现后端 RCE 的目标专属 PoC**。`poc_author` 负责把已验贯通的 RCE 链固化为脚本；没有可稳定固化的 RCE 链时不得交付凑数脚本，只能报告缺口和无 RCE 的明确原因。

## 下一跳

- [../discipline/research_scope_redlines.md](../discipline/research_scope_redlines.md) —— 越界写与目标范围
- [../discipline/delivery_discipline.md](../discipline/delivery_discipline.md) —— 交付状态与覆盖缺口
- [../discipline/lab_repro_banner.md](../discipline/lab_repro_banner.md) —— machine evidence 与重跑要求
- [delivery_schema_usage.md](delivery_schema_usage.md) —— Delivery 字段与证据外包

## 正文

### 1. 最终产物

- `analysis_report.md`：完整技术分析，必须让未参与复现的读者能够理解 RCE 边界、前提、链路、运行结果和缺口。
- `poc_index.csv`：RCE 脚本总索引；无脚本时仍须记录已验 RCE 分母和不可固化原因。
- `poc/<auth_mode>/<chain_id>/poc.py`：每个稳定 RCE 链一个脚本目录，脚本名固定为 `poc.py`。
- `repro.md` 与 `evidence.json`：与脚本同目录，说明命令行、步骤、预期输出、失败对照、runlog 与脚本哈希。

`auth_mode` 固定为 `unauth_rce|auth_rce`。两类同时存在时必须分别生成；不能把认证后脚本伪装成未授权脚本，也不能在一个 CLI 中合并两类入口。

### 2. 可写路径

```text
$PLUMB_WORKSPACE/products/<product_id>/experts/<expert_id>/work-{session_id}/
$PLUMB_WORKSPACE/products/<product_id>/experts/<expert_id>/out-{session_id}/
$PLUMB_WORKSPACE/products/<product_id>/pitfalls.md
$PLUMB_WORKSPACE/products/<product_id>/constraints.md
```

`{session_id}` 是当前会话标识，由编排层在启动会话时注入；禁止自行猜测、复用其他会话、写入无会话后缀的 `work/` 或 `out/`。除以上白名单外禁止写入。引用其他专家产物必须使用 `dl:|ev:|ar:` 引用，禁止代写或复制证据。

### 3. 标准目录

```text
out-{session_id}/
├── analysis_report.md
├── poc_index.csv
└── poc/
    ├── unauth_rce/<chain_id>/{poc.py,repro.md,evidence.json}
    └── auth_rce/<chain_id>/{poc.py,repro.md,evidence.json}
```

无 RCE 时不创建虚假 `poc/`，在 `analysis_report.md` 明确输出无脚本结论。同一 auth_mode 可有多个 `chain_id`；仅 payload 层不同而代码路径相同的变体不新增目录。

### 4. 技术报告（双层出版级结构）

1. **产品级 6 节总览报告**（`out-{session_id}/analysis_report.md`）：

```text
# <产品名> <版本> — 安全研究总报告

## 1. 执行摘要与核心发现总表
## 2. 目标产品与授权实验环境
## 3. 认证与信任边界总图
## 4. 逐漏洞独立报告导航
## 5. 覆盖分母、未固化链与剩余缺口
## 6. 产品级系统性修复优先级建议
```

2. **单漏洞 12 节独立深度分析报告**（`out-{session_id}/reports/<auth_mode>/<chain_id>/<poc_id>/analysis_report.md`，每条最终 PoC 一份，不得合并，自动对应导出至 `~/.plumb/0day/`）：

```text
# <厂商与产品名> <版本> - <一句话精准根因与效果标题>

## 1. Overview — 概述
## 2. Vulnerability Summary — 漏洞摘要
## 3. Authentication Boundary — 认证与信任边界
## 4. Attack Surface — 攻击面
## 5. Sink Identification — 汇点识别
## 6. Source Identification — 源识别
## 7. Data Flow — 数据流
## 8. Exploit Construction — 利用构造
## 9. Dynamic Verification — 动态验证
## 10. Reachability and Security Impact — 可达性与安全影响
## 11. Fix Recommendations — 修复建议
## 12. CWE and CVSS — CWE 与 CVSS 定位
```

报告必须严格区分未认证（`unauth_rce`）与认证后（`auth_rce`）结果，不得把需要登录的执行写成未授权 RCE；`confirmed` 只能引用 `review_attack_validator` 的最终盲重放证据；动态验证须并列阳性运行、阴性对照与验证边界/负面项。

### 5. PoC CLI

未认证 RCE：

```text
python3 out-{session_id}/poc/unauth_rce/<chain_id>/poc.py <target-ip> ["<command>"]
```

认证后 RCE：

```text
python3 out-{session_id}/poc/auth_rce/<chain_id>/poc.py <target-ip> ["<command>"] --username <username> --password <password>
```

固定规则：

1. **Python 3.9+ 单文件，仅标准库**。
2. `<target-ip>` 支持域名、IP、`host:port` 或 URL，由脚本归一。
3. `<command>` 可省，默认 `id`。
4. auth 差额仅允许 `username`、`password`，且脚本内部完成登录与工件获取；禁止把 token、cookie、路径、接口名、文件或环境配置变为必填参数。
5. 禁止在脚本、注释或报告中内置真实 IP、账号、密码、token、序列号或历史环境。
6. 结果必须为后端 command 输出、目标日志或等效机器证据；攻击方进程本地 echo、普通前端提示、HTTP 状态码不是最终成功证据。
7. 入口与 sink 必须绑定当前产品与版本，禁止显式跨目标通用脚本。
8. 退出码固定 `0|2|3|4`：0 成功、2 目标不可达或环境无效、3 参数无效、4 链路前置不满足或未执行 command。

### 6. 索引与结项门槛

`poc_index.csv` 每行代表一个 PoC，至少记录 `poc_id,auth_mode,chain_id,input_contract,script_path,script_sha256,rce_marker,stability_result,evidence_refs,cleanup_state,status`。`stability_result` 必须有三条同 lab runlog 支撑，禁止凭单次运行写 3/3。

`poc_author` 负责脚本生成和稳定重跑；`review_attack_validator` 负责最终重放判定。缺报告、缺应交付脚本、CLI 出现第三类入参、或无法区分 auth_mode 时结项退回。
