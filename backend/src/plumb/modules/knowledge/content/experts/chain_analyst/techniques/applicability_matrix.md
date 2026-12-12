---
title: "攻击链泛化组合技法与轻量输出矩阵"
doc_class: "technique"
owner: "chain_analyst"
must_read: true
source: {kind: "manual", ref: "条件↔能力组合技法 + 轻量分目录输出契约（2026-12-01）", at: "2026-12-01"}
annex: []
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S15"}
  prerequisites:
    - "validated_vulnerability_registry.csv 的 active/ready 行、dynamic_verification_result.json 与授权运行态可读"
    - "缺失的条件输入登记为具体 gap 和 owner，无关材料不得机械阻塞"
  falsify_by:
    - "complete 链缺少可运行的 chains/<chain_id>/exploit.py 或 chain_summary.md"
    - "两条链共享同一核心根因而重复拆分刷漏洞"
    - "某条 complete 链存在未经实跑验证的纸面跳"
  failure_modes:
    - "死板套固定链路模板而忽略实际利用条件"
    - "把静态路径当运行路径或把前端效果混入后端链"
    - "同一绕过配同类端点批量刷链或拆出中间跳凑数"
  evidence_required:
    - "end_to_end_exploit_script"
    - "runtime_verified_marker"
    - "chain_index_and_summary"
validity: {as_of: "2026-12-01", review_by: "2027-06-01", target_range: "动态已验漏洞、已验绕过、真实材料与授权运行态"}
---

## 概述

本矩阵提供跨语言、跨框架的“原语能力 → 利用条件消解”启发对照与轻量分目录输出契约：复用 `dynamic_prober` 的 `repro_script_path`，自由拼装多跳端到端利用脚本并实跑闭环。

## 正文

### 1. 目标导向消费者与自由条件消解

从最终目标（优先未授权 RCE）反推每条已验执行原语的缺失前提，再把全部已验原语与候选消费者建立适用边。检查访问链、派发链、请求形态、目标绑定、环境版本、后续控制和参数获取。binding state 使用 `runtime_verified`、`statically_supported`、`proposed`、`incompatible`、`unknown`；只有 `runtime_verified` 支撑 `complete`。全部组合边与端到端攻击链的当前 runtime 验证均在 `chain_analyst` 内部完成闭环，不再回调或转发给 `dynamic_prober`。

### 2. 常见条件 ↔ 能力消解启发（非封闭列表，自由组合）

| 需消解的利用条件（`exploitation_conditions`） | 可自由匹配的已验能力 / 材料方向 | 脚本内衔接方式 |
|---|---|---|
| `requires_auth: user/admin` | 路由/鉴权绕过、SQLi/文件读泄露凭据或会话密钥、默认/硬编码账号、未授权密码重置或令牌伪造 | 先调前置原语拿有效 Cookie/JWT/API Key 或走绕过路径，再携态触发执行原语 |
| `network_scope: local_only` / 内网限制 | SSRF（GET/POST）、代理转发/协议桥、内部回调触发 | 通过 SSRF 或可控代理把目标请求打入 `127.0.0.1`/内网端口并回收执行结果 |
| `requires_csrf_token` / Nonce / Origin | `csrf_control_resolution` 通用通道（同会话预抓取、泄露点提取、请求形态/边界差异） | 在 `exploit.py` 内先自动抓取有效 token 或走已验消解形态再发载荷 |
| `requires_specific_token` / 签名密钥 | 文件读/配置读/环境变量读/数据库读/硬编码材料 | 提取真实密钥或动态生成有效签名/Token 后注入请求头或参数 |
| `requires_existing_resource` / 文件落地 | 文件写/上传/归档解压覆盖/配置或作业写入 | 先调用写入或创建原语落盘受控内容，再触发加载或执行原语 |
| 工程卡点（报错/无回显/轻度过滤） | 主动查源码、生效配置与运行容器日志定位根因，调用正常辅助接口建态，或切换无害侧信道盲测（临时文件/日志/回环回调） | 在 `exploit.py` 内封装完整前处理、编码变体与非状态码 marker 校验，不因首包报错机械放弃 |

### 3. 轻量分目录输出结构（不膨胀、无过程废料）

```text
out-{session_id}/
├── chain_index.csv                  # 17 列机器索引（无链时仅表头）
├── attack_chain_report.md           # 极简总览（无链写 no-chain；有链列汇总表与子目录指针）
└── chains/                          # 仅当存在实跑通过的独立完整链时创建
    └── <chain_id>/
        ├── exploit.py               # 完整端到端一键利用脚本（实跑退码 0，输出无害 marker）
        └── chain_summary.md         # 简短利用说明（<=1 页：前提、每跳衔接、复现命令、marker、ev:）
```

- **复用单点脚本**：直接吸收 `dynamic_prober` 的 `repro_script_path` 代码逻辑，在 `chains/<chain_id>/exploit.py` 中串联成完整无交互端到端脚本；
- **`chain_index.csv` 固定 17 列**：`chain_id,family_id,secondary_families,auth_mode,chain_status,entry_point,prerequisites,materials_collected,material_usages,final_effect,owner_experts,step_scripts,evidence_refs,runtime_binding_refs,missing_capability,missing_reason,notes`，其中 `step_scripts` 填 `["chains/<chain_id>/exploit.py"]`；
- 交付前统一运行 `docs/scripts/emit_chain_delivery.py` 自动检查脚本非空、去重防刷漏洞并生成索引与总览。
