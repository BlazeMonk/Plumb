# dynamic_prober 观察总览

动态验证专家针对 TaskPack assigned 的静态审计候选与 `method-family probe`，在当前授权实例上主动解决非卡点障碍并执行三对照复现。Final Delivery 唯一控制面文件为 `out-{session_id}/dynamic_verification_result.json`（复现脚本独立落盘在实验机 `out-{session_id}/repro/` 并由 `repro_script_path` 引用）。

## 必读正文（7 篇）

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) — 轻量动态验证、非卡点排障与单文件收口规程
2. [methodology/csrf_control_verification.md](methodology/csrf_control_verification.md) — CSRF/请求伪造控制的通用消解验证通道
3. [methodology/engine_runtime_stage_verification.md](methodology/engine_runtime_stage_verification.md) — 脚本引擎与运行时阶段验证
4. [methodology/media_decoder_verification.md](methodology/media_decoder_verification.md) — 媒体/二进制解码器单点验证
5. [methodology/native_exploit_stage_verification.md](methodology/native_exploit_stage_verification.md) — Native 利用阶段验证
6. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) — 跨语言动态验证技法与非状态码 marker 矩阵
7. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) — 动态验证通用误判与踩坑自查

## 核心边界

- 泛化覆盖 TaskPack assigned 的任意 `vuln_*` 静态审计专家候选与 `method-family probe`；只访问授权白名单目标。
- 中间请求、响应、日志与排障脚本留在私有 `work/` 或证据面，不作为 Final Delivery 提交。
- `verified_vulnerabilities[]` 只登记真实复现的 `exists` 事实（含 `repro_script_path` 与 `exploitation_conditions`）；无复现时返回空数组与固定 `no dynamically reproduced audited vulnerability`。
