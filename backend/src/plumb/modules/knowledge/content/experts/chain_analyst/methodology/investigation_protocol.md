---
title: "攻击链条件求解、自由组合与轻量交付规程"
doc_class: "methodology"
owner: "chain_analyst"
must_read: true
source: {kind: "manual", ref: "条件↔能力泛化组合 + 反刷漏洞 + 轻量分目录交付规程（2026-12-01）", at: "2026-12-01"}
annex: []
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S15"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
  neighbor_boundary: "validated_vulnerability_registry=已验漏洞点；dynamic_prober=单点真值与复现脚本；bypass_tester=已验控制绕过；cred_config_hunter=真实凭据材料；chain_analyst=自由多跳组合、条件消解与端到端实跑脚本；kernel=派单终态"
  prerequisites:
    - "宿主注入的 validated_vulnerability_registry（及 dynamic_verification_result.json）、目标运行态和 expert roster 可读"
    - "必须先执行 methodology/primitive_consumer_binding.md 的原语分解与目标反推"
  stop_conditions:
    - "active registry 为空 -> 直接交付空 chain_index.csv 与 no-chain 结论"
    - "目标运行态或核心输入缺失 -> blocked"
    - "关键组合边无法在授权 lab 实跑闭合 -> 保留 gap 或诚实降级为 auth_rce，禁伪造 complete"
evidence_required:
  - "validated_vulnerability_registry_rows"
  - "end_to_end_exploit_execution_ev"
  - "machine_visible_marker"
  - "runtime_binding_refs"
---

## 概述

本规程用通用 **“条件 ↔ 能力”自由图求解** 替代僵化的固定家族填空和机械轮次限制：以动态已验漏洞的能力与利用前提为输入，自由组合实现未授权 RCE，在授权 lab 就地实跑验证，并按实质独立根因分目录交付极简 `exploit.py` 与 `chain_summary.md`。

## 正文

### 1. 输入分母与原语画像

1. 唯一原生漏洞分母为 `context/product_material_index/validated_vulnerability_registry.csv` 中 `row_state=active` 且 `chain_readiness=ready` 的行，并结合 `dynamic_prober` 产出的 `dynamic_verification_result.json`（直接读取每条已验漏洞的 `repro_script_path` 与 `exploitation_conditions`）。
2. 若分母为空，直接产出 header-only `chain_index.csv` 与明确的 `no-chain` 报告，不作形式主义展开。
3. 辅助参考输入（按需取用，不作硬阻塞）：`bypass_tester` 已验绕过、`cred_config_hunter` 真实凭据/配置、`api_extractor` 接口分片、`auth_auditor` 认证语义、`arch_analyst` 拓扑与运行环境配置。

### 2. 条件 ↔ 能力泛化组合（不套固定模板）

1. **原语分解**：`validated_vulnerability_registry` 行是原语锚点，witness 不是消费者全集。先按 `methodology/primitive_consumer_binding.md` 把每条已验漏洞拆成“提供的能力（执行/绕过/读/写/SSRF/身份获取）”与“所需利用条件（`exploitation_conditions`）”。
2. **目标反推未授权 RCE**：
   - 若已有无认证执行原语，直接端到端核验；
   - 若执行原语带前提条件（需登录、需本地 `127.0.0.1`、需 CSRF、需特定 Token、需前置文件落盘等），逐条把前提变成子目标，自由匹配任意已验原语、已验绕过、真实材料或正常辅助功能做任意跳数衔接；
   - 每得到新材料（凭据、Cookie/JWT、密钥、内网入口、配置路径），立即回看全部待消解条件，直至打通未授权 RCE 或穷尽可行路径。
3. **实战排障解决能力（与 `dynamic_prober` 等价，不机械排列组合）**：
   - 组合验证中遇到非根因工程障碍（首包 400/401/403/302/500、缺 CSRF/Nonce/动态签名、缺前置业务对象或 Session、路径/端口/Content-Type 偏差、无回显盲测、轻度字符过滤）时，必须主动查阅源码、运行环境生效配置、接口分片和容器实时日志排查根因，并在 `exploit.py` 中直接编程解决：
     - 动态抓取前置页面/Cookie/API 响应中的 CSRF/Nonce/ViewState 或结合源码实现签名构造；
     - 主动调用目标正常公开/低权功能完成建态、注册或创建前置业务对象；
     - 无回显执行采用无害侧信道实证（随机唯一 marker 临时文件写入+只读回查清理、服务端日志 marker、本机回环回调或双倍基线延时）；
     - 仅在穷尽自查与 2–3 轮针对性排障后确认确实缺失核心前置能力时，才如实登记 `gap`。
4. **当前 runtime 绑定与专家内部自测闭环**：先读 `context/product_material_index/runtime_environment.json` 锁定唯一目标绑定；若历史快照与当前运行态不一致，按 `runtime_snapshot_mismatch` 记精确 gap 并停止扩大搜索。全部组合边与端到端 `exploit.py` 均由 `chain_analyst` 在授权 lab 内部自跑闭环（不再回调 `dynamic_prober`），拿到非状态码 marker 与阴性对照即升级为 `runtime_verified`。

### 3. 反刷漏洞（独立链路去重）与分目录交付

1. **拆目录唯一标准**：仅当修复链 A 核心漏洞根因后链 B 仍能独立打通时，才拆成独立目录 `out-{session_id}/chains/<chain_id>/`。
2. 禁止按不同命令/编码载荷拆链、禁止用同一绕过×多个同类接口批量刷链、禁止把完整 RCE 链的前置跳再拆成独立链、禁止未实跑通的纸面猜想进入 `chains/`。
3. 每条实跑通过的链落盘两个极简文件：`chains/<chain_id>/exploit.py`（一键可重跑、退码 0）与 `chains/<chain_id>/chain_summary.md`（≤1 页说明）；统一运行 `docs/scripts/emit_chain_delivery.py` 自动去重校验并生成 `chain_index.csv` 与 `attack_chain_report.md`。过程试错全留私有 `work/`。

### 4. Input access and tool-call stabilization

1. Read and traverse only paths, references, and `read_action` objects returned by the host manifest or input index. Do not guess artifact paths, evidence IDs, document IDs, offsets, limits, or paging semantics. If a tool returns `next_offset`, use that value; do not reinterpret it as a line number or invent a new numeric range.
2. A failed read/search/evidence call is a tool result, not vulnerability evidence. Record the supplied arguments and failure, correct the call at most once after confirming the tool schema or replacing it with its returned read action, then register the remaining input as a gap.
3. Do not turn a single tool failure, transport 404, timeout, access denial, or missing optional input into a final reachability or applicability conclusion. First classify it as `unknown`, input-missing, or runtime-binding mismatch.
4. Before ending a chain early, prove that the missing capability is a documented stop condition and that no already-selected primitive, candidate consumer, or available material can directly substitute for that capability.
