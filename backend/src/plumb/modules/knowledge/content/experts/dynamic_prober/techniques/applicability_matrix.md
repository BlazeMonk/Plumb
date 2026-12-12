---
title: "dynamic_prober 轻量验证技法矩阵"
doc_class: "technique"
owner: "dynamic_prober"
must_read: true
source: {kind: "manual", ref: "dynamic-verifier/v2 + obstacle-solving verification", at: "2026-12-01"}
constraints:
  applies_to: [{kind: "expert_class", match: "eq:A"}, {kind: "stage", match: "eq:S11"}]
  prerequisites: ["TaskPack assigned static candidate or method-family probe", "authorized lab target"]
  falsify_by: ["same-principal negative control produces identical marker", "status-code delta without non-status evidence"]
  failure_modes: ["treating CSRF or login precondition as terminal not_exists", "unverified repro_script_path"]
validity: {as_of: "2026-12-01", review_by: "2027-06-01"}
---

## 概述

本矩阵定义跨语言、跨框架的最小动态复现技法与非状态码阳性 marker 判据，确保先解决非卡点障碍，再以三对照闭合 `exists` 事实并固化独立复现脚本。

## 正文

### 1. 通用漏洞类型验证矩阵

| 上游类型 | 最小实测与非卡点排障 | 真实 `exists` 阳性 marker |
|---|---|---|
| `vuln_route_bypass` | 按方法族构造真实请求（不扫描全接口，按 `scope_of_verdict=method_family` 做 `unauthenticated_direct`/`authenticated_baseline`/`candidate_transformed` 三态对照；若示例靶标自身基线为 302/404 但候选已脱离登录壳，按 `route_bypass_method` 对 `RouteRegistry` 已知受保护接口按前缀分批受控只读验证并输出可访问接口清单） | 真实到达/调用 protected target 的非状态码证据（响应内容 marker、`Allow`/handler 签名、服务端日志或状态变化），且在已知受保护接口中证实打通 `>=1` 个端点 |
| `vuln_code_exec` | 解齐登录/CSRF/前置对象与格式后，注入无害命令或脚本/表达式求值；无回显改用随机唯一 marker 临时文件（验后清理）、日志或本机回环回调 | 唯一随机 marker 出现在响应、临时文件、服务端日志或本机回环捕获中，且负对照无此效应 |
| CSRF / 请求伪造控制 | 按 `csrf_control_verification.md` 选定单通道（抓动态 token / 形态变体 / 来源关系等）做三对照 | 成功穿过控制并命中原候选的机器可见非状态码 marker |
| `vuln_sqli` / 注入类 | 带齐会话与前置参数，测布尔/联合/报错或受控双倍基线延时对照 | 确定性数据回显、可归因语法/结果集差分或可重复时间差（负对照无差分） |
| `vuln_ssrf` / `vuln_xxe_xml` | 在授权实验机起短时回环监听捕获带唯一随机 token 的外连或本地只读探针 | 回环监听器捕获含唯一随机 token 的真实请求，或响应返回受控目标特征 |
| `vuln_file_access` / 反序列化 | 构造无害只读路径或可控安全小对象，核对编码/目录穿越层数 | 返回或日志落盘预期无害特征内容/对象 marker，且负对照不触发 |

### 2. 通用使用与效率规则

- 先读上游候选点定义与运行态配置，不重新扫描全量接口；
- 优先在 `work/session_helper.py` 复用登录态与 CSRF 提取；候选超过 10 个时先轻量快筛分桶，高危优先、单点排障限 5–8 分钟（3 轮变体）；
- 每复现成功 1 项即落盘可执行脚本 `out-{session_id}/repro/<point_id>.py`（验退码 0）并追加 `work/verified_records.jsonl`，最终由 `docs/scripts/emit_dynamic_result.py` 生成唯一 `dynamic_verification_result.json`（空结果保留固定 `no dynamically reproduced audited vulnerability`）。
