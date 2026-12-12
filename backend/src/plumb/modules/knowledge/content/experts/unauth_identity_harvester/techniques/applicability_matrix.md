---
title: "未授权身份收割能力矩阵"
doc_class: "technique"
owner: "unauth_identity_harvester"
must_read: true
source: {kind: "manual", ref: "运营者 2026-10-26 指示：脚本、分析与复现过程", at: "2026-10-26"}
annex: []
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S15"}
  prerequisites:
    - "validated_vulnerability_registry 与 chain_analyst 可读"
    - "认证和接口上下文可判"
    - "目标 lab 实例可复现"
  falsify_by:
    - "服务端不接受收割身份"
    - "候选链依赖前端校验、安装向导或本地访问"
    - "无法得到运行态接受证据"
    - "仅离线合成身份材料，或服务端仍强制可信链、私钥证明与会话绑定"
    - "脚本需要第三类秘密参数"
  failure_modes:
    - "把离线生成的 token 视为服务端合法身份"
    - "把相似 token 结构当作校验成功"
    - "把一次性安装流程当成常态运行"
    - "把公开元数据或自报身份字段当成服务端已验证身份"
  evidence_required:
    - "target_and_environment_fingerprint"
    - "request_response_pair"
    - "harvested_identity_ref"
    - "accepted_identity_request_ref"
    - "negative_control"
    - "poc_invocation"
    - "poc_sha256"
validity: {as_of: "2026-10-26", review_by: "2027-04-26", target_range: "常规运行态下的未授权身份收割"}
---

## 概述

本档把可行漏洞链做成一个可复现的目标专属身份获取步骤；核心验收是服务端是否承认这份身份，而不是字符串是否可解析。

## 正文

`[K]` ＝ kernel/wrapper 才有权：派单与输入装配、门禁判定、rework 与终态、冲突台账标记。
`[本]` ＝ unauth_identity_harvester：读取已验漏洞与攻击链，生成身份获取原语，写脚本和证据。

### 1. 优先技法

| 技法 | 典型链路 | 入口必属 |
|---|---|---|
| 签名/密钥材料复用 | 未授权读取密钥或对象注入后生成 token | 未授权 |
| Session 注入 | 空引用/伪造 cookie/引入共享状态 | 未授权 |
| 会话生成端点误导 | 受保护接口错误暴露 token | 未授权 |
| 属性注入绑身份 | 映射提交导致用户或角色对象被写入 | 未授权 |
| 公开身份材料合成 | 公开证书/服务元数据＋协议认证绕过，由服务端解析为已存在身份，并用连接/会话绑定 | 未授权 |
| 会话存储污染 | 可控存储/缓存, 使后续请求读到可控身份 | 未授权 |

### 2. 构建判据

1. 入口必须是服务端网络面，不留前端逻辑或浏览器本地效果。
2. 每一跳必须来自已经验过的漏洞，引用中须有 `validated_vulnerability_registry` 行号或 `chain_analyst` 步骤。
3. 必须能从目标内部或者请求响应对上验证身份，不能只做离线复杂解析。
4. 收割到的身份不能只在某个本地请求中表现“像”，必须能用后续受控请求复现。
5. 公开材料或自报身份字段只是装配输入；最终必须证明服务端把连接或会话绑定到已存在身份，并接受后续请求。
6. 用户存在性差异只能作为候选信号，不能替代认证成功证据。
7. 不能使用 MITM、本地数据库初始化或一次性安装期状态。
8. 目标必须处于 factory 或 same-state 部署状态，并在报告里留 `target_environment_ref`。

### 3. 输出结构

`analysis_report.md` 固定 8 节:
1. 目标与结论
2. 输入与身份边界
3. 全量漏洞与链路盘点
4. 选定链路
5. 代码路径与数据流
6. 运行事实与反证
7. 复现与移交
8. 缺口与清理

`repro.md` 固定 5 节:
1. 目标与运行态前提
2. 命令
3. 预期输出
4. 失败对照
5. 清理与复核

`poc.py` 固定接口:

```text
python3 out-{session_id}/poc.py <target-ip> --username <user>
```

- 单文件、仅标准库、Python≥3.9。
- 不内置目标、用户或 token。
- 退出码 `0` 成功、`2` 身份未通过校验、`3` 参数或环境无效。
- 输出必须包含：初始请求、收割身份证据、受保护请求、命中身份验证。

### 4. `evidence.json` 固定字段

```json
{
  "chain_refs_evidence": [],
  "harvested_identity_material_ref": "",
  "negative_control_ref": "",
  "poc_invocation": "",
  "poc_sha256": "",
  "runtime_acceptance_ref": "",
  "vuln_refs_verified": []
}
```

### 5. 与邻档分工

- `auth_auditor` 提供流程与用户结构证据，本档负责拼链并验证可运行身份。
- `validated_vulnerability_registry` 提供已验漏洞，本档不新发逐点本土 audit。
- `chain_analyst` 提供人前置原语，本档负责把该原语闭环到服务端认证。
