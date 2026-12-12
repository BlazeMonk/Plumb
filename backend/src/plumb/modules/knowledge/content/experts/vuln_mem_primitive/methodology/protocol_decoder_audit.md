---
title: "网络协议解码器内存原语审计"
doc_class: "methodology"
owner: "vuln_mem_primitive"
must_read: true
source: {kind: "external", ref: "public technical reports reviewed 2026-10-28; generalized root-cause patterns only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
    - {kind: "artifact_signal", match: "eq:wire_protocol_or_transport_decoder"}
  not_applies:
    - {kind: "artifact_signal", match: "eq:media_file_only"}
  prerequisites:
    - "解码器、状态机、缓冲区布局和网络入口可恢复"
    - "至少能识别帧、记录、片断、计数或握手状态字段"
  stop_conditions:
    - "上游协议库未修改且缺陷属于已知组件 CVE -> sca_analyst/intel_scout 收口"
    - "无法定位 decode/reassembly 状态结构与目标 sink -> partial，禁止只报协议名"
    - "只能构造服务重启或耗尽 -> 不入内存原语，转业务影响评估"
  neighbor_boundary: "surface_mapper=网络入口 | api_extractor=协议合同 | vuln_protocol_auth=认证状态 | dynamic_prober=真实帧触发 | vuln_rop_chain=控制流利用 | 本档止于静态原语条件"
evidence_required:
  - "wire_entry_ref"
  - "decoder_and_state_object_ref"
  - "source_field_to_buffer_ref"
  - "fixed_bound_and_real_copy_length_ref"
  - "repeat_and_state_reset_evidence"
  - "primitive_capability_or_gap"
  - "verification_spec"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "产品控制的传输/握手/应用协议解析层和自研协议重组；外部可达性仅是利用前置，不裁剪静态分母"}
---

## 正文

### 1. 解码器分母

每个产品控制协议入口列出：协议识别点、传输变体、绑定位置（含 loopback、同主机容器网络、Unix socket、IPC）、预认证门、状态机对象、解码循环、重组缓冲区和异常清理。握手 cookie、挑战、TLS 完成或认证成功只说明流程可达，不等于缓冲区边界安全。

loopback-only、local-only、同主机、Unix socket、IPC 或无网关映射的入口不得从静态分母删除；这些属性只写入可达性/触发前置（例如 `trigger_preconditions`、`auth_precondition`、`blocking_controls`），后续由 `dynamic_prober`、`chain_analyst` 或部署/链路专家组合可达性与绕过。

### 2. 字段到缓冲区表

对帧、记录、消息、片断和扩展逐项回答：

- 声明总长、记录长、片断长、偏移、序号、计数和指针宽度；
- 解析推进使用哪个长度，重组累计使用哪个长度；
- 每条记录实际贡献到重组集合的是片断大小、整帧大小，还是链表节点大小；
- 目的地是栈、堆、静态区还是长生命周期 scratch buffer；
- 边界来源是输入字段、缓冲区剩余量还是独立配置；
- 检查发生在复制前、复制后还是仅异常路径；
- 超限时的清理路径是否复用已损坏状态。

同一消息号连续写入、多记录覆盖、重复片断、乱序片断、零长片断和超长单个片断都独立登记。

### 3. 状态不变量

候选前核对四条不变量：

1. 累计片断长度小于等于声明总长，且实际拷贝字节同样小于等于总长；
2. 重组集合的每条链表节点只贡献其字段声明的字节数；
3. 固定 scratch、ticket、证书、扩展、会话或重试缓冲区每次进入前完整初始化；
4. 最大记录数、片断数、偏移与计数运算在整数升级、回绕和重复触发下保持原界。

同一状态机被 UDP、TCP、TLS、代理升级或 fallback 复用时，每个入口保留独立触发设计，但 `related_points` 互指。

### 4. 原语收口

候选必须给偏移、长度、内容的静态表达式与可重复触发条件，按五面归类并只静态标注 `unproved/crash/controlled-write/control-flow` 中已证状态。堆布局、函数指针、ROP 或进程执行路径移交 `vuln_rop_chain`/`vuln_code_exec`。无法证明实际输入可达时写 `partial`，不得用公开报告或补丁差异替代本目标代码证据。
