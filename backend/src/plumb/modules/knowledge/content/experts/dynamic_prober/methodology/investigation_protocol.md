---
title: "动态验证轻量收口与排障规程"
doc_class: "methodology"
owner: "dynamic_prober"
must_read: true
source: {kind: "manual", ref: "dynamic-verifier/v2 lightweight handoff + flexible obstacle resolution", at: "2026-12-01"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S11"}
    - {kind: "stage", match: "eq:S12"}
    - {kind: "stage", match: "eq:S15"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
  neighbor_boundary: "static experts=candidate definitions | dynamic_prober=runtime reproduction facts & repro scripts | chain_analyst=chain construction | kernel=status"
  prerequisites:
    - "TaskPack assigned dynamic denominator"
    - "authorized lab target and environment fingerprint"
    - "accepted static artifact(s) or explicit zero-candidate deliverable"
  stop_conditions:
    - "target/fingerprint mismatch -> inconclusive, no exists entry"
    - "missing assigned input -> scope limitation, no silent reduction"
    - "no baseline/candidate/negative or no non-status marker -> no exists entry"
evidence_required:
  - "baseline/candidate/negative ev: for any exists claim"
  - "target_ref and environment fingerprint"
  - "machine-visible positive marker and verified repro_script_path"
validity: {as_of: "2026-12-01", review_by: "2027-06-01", target_range: "assigned dynamic candidates"}
---

## 概述

本规程定义轻量、高泛化、高效率的动态验证流程：控制面只交唯一 JSON（`out-{session_id}/dynamic_verification_result.json`），复现脚本落盘于实验机 `out-{session_id}/repro/<point_id>.py` 并标清 `exploitation_conditions`。遇到 CSRF、认证、前置状态、本地绑定或无回显等非卡点障碍时必须主动排障，不草率放弃真实漏洞。

## 正文

### 1. 分母读取与方法族展开

1. 以 TaskPack assigned 列表为准（支持全部 `vuln_*` 静态审计专家）。缺失 assigned 来源时保留 limitation，不得替未派发类别猜结果。
2. 对路由绕过等方法族移交：每个 method ID 是一个独立验证单元，上游 `unresolved` 方法族作为运行态待判定单元展开，输出按 `scope_of_verdict=method_family` 判定；缺少 admin/CSRF 不是 no-credential 路由绕过验证的合法阻塞。
3. 核对授权 `target_ref`、实例指纹与网络白名单；严禁越权访问非授权目标。

### 2. 高效验证与 7 类非卡点主动排障

1. **开局先建统一状态/凭证辅助模块**：若目标环境存在统一的会话初始化、认证态或防伪令牌（Token/Nonce）获取机制，开局即在 `$PLUMB_SESSION_WORK/session_helper.py` 封装一次可复用的登录、Cookie/JWT 续期与防伪请求头/参数令牌自动提取函数，供后续全部候选点的 `authenticated_baseline`、探测脚本与复现脚本统一导入调用，避免重复手写解析或漏带令牌造成假阴性。
2. **大批量先快筛再深挖**：候选超过 10 个时先轻量批测分桶，按高危影响优先逐个攻克；单候选排障限时约 5–8 分钟（最多 3 轮变体），避免死磕单个死点拖垮全局。
3. **非卡点障碍通关动作**：首包 400/401/403/302/404/500 不等于漏洞不存在，须依次排查：① 抓最新 CSRF/Nonce/Referer；② 用授权测试账号或合法注册建登录态；③ 创建或查询前置业务对象 ID；④ 核对运行态实际端口、context path 与请求体格式；⑤ 仅绑本地/内网时在授权实验机本机或容器侧验证；⑥ 无回显时改用唯一随机 marker 临时文件（验后清理）、日志 marker、回环回调或双倍基线延时对照；⑦ 结合 sink 净化器做针对性编码变体。
4. **严格三对照与非状态码证据**：对每个候选构造 `baseline`、`candidate`、`negative` 三对照；`exists` 必须具备机器可见阳性 marker 与至少一条非状态码证据（响应内容 marker、逐 handler 签名、服务端 trace、日志或状态变化）。禁止把 302、404、500 或通用转发页当作独立充分证据。

### 2.1 横切面路由规则展开验证（仅当 `source_expert_id == "vuln_route_bypass"` 或含 `route_bypass_method` 时触发）

本节仅适用于 `vuln_route_bypass` 产出的路由变换规则候选；`vuln_code_exec`、`vuln_deserialization`、`vuln_sqli` 等单点 Sink 候选完全保持既有点对点验证流程不变。

1. **目标升级（规则级而非单示例点级）**：将验证目标从“单测静态盲选的示例 URL 是否返回 200”升级为“验证该 `route_bypass_method` 转换规则是否成立，并枚举其在该授权实例上实际可打通的受保护接口清单”。
2. **基线有效性预检（防止死靶标误判 `refuted`）**：对静态示例路径先检查三态关系：
   - `unauthenticated_direct`（未认证直连原路径）；
   - `authenticated_baseline`（通过 `session_helper.py` 携带有效登录态直连原路径）；
   - `candidate_transformed`（应用路由混淆规则后的未认证路径）。
   - **硬性判据**：若 `candidate_transformed` 的响应特征已明显脱离 `unauthenticated_direct`（例如未认证直连返回登录壳/重定向/401/403，而混淆路径进入内层跳转、后端 400/500 异常或露出后端处理响应），说明外层访问控制门卫已被穿过。此时若 `authenticated_baseline` 自身也是 302（空体或依赖前置向导状态）或 404（仅说明静态示例端点需要前置状态或未挂载），**严禁直接判为 `refuted` 或 `not_reproduced`**，必须立即进入下文“基于接口清单的规则展开验证”。
3. **自主编写轻量规则探测脚本并分批覆盖已知接口清单（RouteRegistry）**：
   - 不预置死板的固定路径拼接模板；根据当前候选的 `route_bypass_method`（`access_plane_semantics`、`dispatch_plane_semantics`、`request_transformation`、`derivation_rule`），在 `$PLUMB_SESSION_WORK/` 下自主编写针对性 Python 探测脚本（如 `probe_route_<point_id>.py`）。
   - 读取上游 RouteRegistry（优先 `inputs/route_registry/interface_location.json` 指向的分片 `interfaces_*.csv`，兼容 `inputs/route_registry/network_interfaces.csv` 或 `route_registry.json`；未挂载时回退使用候选 `baselines` 与运行态已确认上下文前缀）中的受保护接口集合，按不同挂载前缀与组件类型分类抽样/分批覆盖。
   - 在授权实验机本地对目标实例执行受控批量探测：严格限制并发与单请求超时，优先使用无破坏性的只读/探测方法（如 `GET`、`OPTIONS`、`HEAD` 或轻量只读参数探测），禁止对未知状态修改接口发破坏性写请求。
   - 逐接口比对“未认证直连响应”与“混淆后请求响应”（状态码、响应体长度/哈希、关键响应头如 `Allow`/`Content-Type`、是否脱离登录壳并出现真实业务响应、服务端方法声明或后端日志处理痕迹）。
4. **结构化交付《每类路由混淆可访问接口列表》（遵守单文件控制面契约）**：
   - 控制面仍只交付唯一 `out-{session_id}/dynamic_verification_result.json`（不向控制面附交 CSV 或长报告）。
   - 按每条 `route_bypass_method` 将结构化结果写入实验机 `out-{session_id}/repro/<point_id>_accessible_endpoints.json`，并通过 `plumb_lab_run` 输出紧凑结构化摘要沉淀为可引用的 `host-observation-...` 证据收据，明确区分三组清单：
     1. `accessible_endpoints`：已确认可通过该规则访问并具备非状态码可归因证据的接口（含原始路径、混淆后实际请求路径、HTTP 方法、直连响应 vs 混淆响应对比、非状态码证据/marker）；
     2. `outer_gate_passed_inner_blocked`：已穿过外层访问控制门卫、但被内层二次状态或权限拦截的接口；
     3. `not_applicable_scopes`：该规则不生效的前缀或接口范围。
   - **判定与下游沉淀**：只要该路由混淆规则在已知受保护接口集合中以非状态码可归因证据证实打通了至少 1 个受保护接口，该候选即判定为 `exists`（`scope_of_verdict=method_family`），将代表性可稳定重放的验证脚本固化为 `out-{session_id}/repro/<point_id>.py`（退码 0），在 `verified_vulnerabilities[].summary` 中摘要写明可访问接口数量、代表性高价值路径及 `<point_id>_accessible_endpoints.json` 路径，供下游 `chain_analyst` 直接挑选高价值接口做组合利用。仅当跨多个活跃前缀/组件类型的受保护接口均未穿过外层门卫并取得反证时，才记为 `refuted` / `not_reproduced`。

### 3. 逐点落盘与极简收口

1. 每复现成功 1 个漏洞，立即把可一键重跑且验证退出码为 0 的独立脚本写入 `out-{session_id}/repro/<point_id>.py`，并将包含 `source_expert_id`、`point_id`、`repro_script_path`、`exploitation_conditions`、`marker`、`evidence_refs`、`summary` 的记录追加到 `work/verified_records.jsonl`。
2. 全部验证完成（或超大批量分段收口、将剩余 `(source_expert_id, point_id)` 记入 `open_items`）后，运行 `docs/scripts/emit_dynamic_result.py` 机器校验复现脚本存在性并生成唯一交付文件 `out-{session_id}/dynamic_verification_result.json`（空结果保持 `verified_vulnerabilities: []` 与固定 `message: "no dynamically reproduced audited vulnerability"`）。
3. 原始请求、响应、日志走证据面保留 `ev:` ID；不创建额外 Final Delivery 文件，不把静态阅读改写成运行态结论，不把空结果解释成全产品安全。
