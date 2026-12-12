---
title: "认证RCE能力与验收矩阵"
doc_class: "technique"
owner: "auth_rce_expert"
must_read: true
source: {kind: "manual", ref: "运营者 2026-10-26 指示：输出脚本、完整分析与复现过程", at: "2026-10-26"}
annex: []
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S15"}
  prerequisites:
    - "已验漏洞与攻击链可读"
    - "认证边界与接口面可判"
    - "目标 lab 实例可复现"
  falsify_by:
    - "任一跳不能回溯到已验漏洞或已支撑链"
    - "身份或命令执行缺一环"
    - "缺未授权阴性对照"
    - "脚本依赖内置硬编码目标或第三方参数"
  failure_modes:
    - "把静态可解释当成执行"
    - "把通用 payload 当目标特定链"
    - "把仅前端或安装期状态写成常规可复现"
  evidence_required:
    - "authentication_evidence"
    - "rce_evidence"
    - "negative_control"
    - "poc_invocation"
    - "poc_sha256"
validity: {as_of: "2026-10-26", review_by: "2027-04-26", target_range: "认证后 RCE 拼接与复现"}
---

## 概述

本档把「已验漏洞」变成一条能被脚本复现的执行链；核心是证据、步骤、权限三条边同时闭环。

## 正文

`[K]` ＝ kernel/wrapper 才有权：派单与输入装配、门禁判定、rework 与终态、冲突台账标记。
`[本]` ＝ auth_rce_expert：读取已验漏洞与攻击链，生成候选执行链，写脚本和证据。

### 1. 典型链路形态

| 形态 | 前置 | 判据 |
|---|---|---|
| 直接到达执行器 | 已认证身份 + 执行接口 | 执行接口非未授权可达 |
| 越权后再执行 | 认证身份 + 权限提升 | 提升漏洞使身份可到达执行面 |
| 文件/配置落地后执行 | 认证身份 + 可写面 | 写入文件或配置是产品原行为 |
| 帮助态/调试态再执行 | 认证身份 + 管理面 | 管理面在常规运行态可达，非首次安装 |
| 反序列化/对象注入 | 认证身份 + 线格式 | gadget 有依赖树与执行点证据 |

### 2. 技法与处置

| 技法 | 适用信号 | 必须证据 | 禁止 |
|---|---|---|---|
| 利用已验命令执行点 | `validated_vulnerability_registry` 中已标 command | 入口、响应、执行输出 | 只凭静态可解释 |
| 越权后进入执行面 | 水平/垂直越权结论 | 越权对照、响应差异、后续执行 | 把未验越权当已验 |
| 落盘后触发 | 文件写入/上传已验 | 落盘路径、触发路径、执行证据 | 虚增隐藏下载器 |
| 使用已有链路径 | `chain_analyst` 已给步骤 | 每步 `ev:` + `ar:` | 直接抄公开 CVE payload |

### 3. 排序

1. 步骤数最少者优先。
2. 只依赖目标内原生行为者优先。
3. 无需改动目标或宿主者优先。
4. 单点可获取证据者优先。
5. 可用脚本一条命令复现者优先。

### 4. `poc.py` 验收

| 项 | 判据 |
|---|---|
| 输入 | `target-ip`、`--username`、`--password`、`--command` 全部来自命令行 |
| 依赖 | 单文件、仅标准库、Python ≥ 3.9 |
| 过程 | 身份获取、命令下发、执行确认依次可见 |
| 证据 | 请求/响应/响应差值全部入证据库 |
| 失败 | 至少一次 `0` 或 `2` 对照，不能静默通过 |
| 结论 | 输出格式固定，包含 `auth: ok` 与 `rce: ok` |
| 清理 | 不留 shell 运行过程、不写宿主文件 |

### 5. `analysis_report.md` / `repro.md` 固定格式

`analysis_report.md` 固定 8 节：
1. 目标与结论
2. 输入与认证边界
3. 全量漏洞与链路盘点
4. 选定链路
5. 代码路径与数据流
6. 运行证据与反证
7. 命令与复现
8. 缺口与清理

`repro.md` 固定 5 节:
1. 目标与登录前提
2. 命令
3. 预期输出
4. 失败对照
5. 清理与复核

### 6. `evidence.json` 固定字段

```json
{
  "chain_refs_evidence": [],
  "negative_control_ref": "",
  "poc_invocation": "",
  "poc_sha256": "",
  "rce_output_ref": "",
  "runtime_session_ref": "",
  "vuln_refs_verified": []
}
```
