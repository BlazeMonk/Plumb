---
title: "协议认证分母与状态机审计规程"
doc_class: "methodology"
owner: "vuln_protocol_auth"
must_read: true
source: {kind: "manual", ref: "operator 2026-10-28 protocol ownership review", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  not_applies:
    - {kind: "protocol_family", match: "eq:http_only"}
    - {kind: "expert_class", match: "eq:B"}
  prerequisites:
    - "协议入口、监听/网关绑定、还原代码和运行配置可读"
    - "认证模式、服务端策略和身份映射可从源码/配置/运行态定位"
  stop_conditions:
    - "协议入口或服务归属不明 -> partial + open_items"
    - "源码/二进制不可还原 -> blocked 交 code_restorer/extractor"
    - "仅本地/loopback/同主机入口保留分母并登记触发/可达前置；存在未闭合项时报告覆盖 partial + open_items，顶层 Delivery.status=complete"
    - "无法构造触发设计 -> candidate/open，不得编造请求"
  neighbor_boundary: "surface_mapper=入口 | api_extractor=接口 | code_restorer=还原 | arch_analyst=信任拓扑 | vuln_crypto_misuse=密码原语 | auth_auditor=绕过方案 | dynamic_prober=实测 | 本档=协议认证状态候选"
evidence_required:
  - "protocol_entry_ref"
  - "remote_field_write_ref"
  - "server_policy_ref"
  - "security_decision_ref"
  - "verification_consumption_ref"
  - "identity_mapping_ref"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "授权目标的非 HTTP/自定义协议认证状态"}
---

## 正文

### 1. 分母

对每个网络协议入口建立七项清单：

1. 外部入口与内部真实 bind、协议、传输、网关或代理映射；
2. 握手、注册、认证、密钥交换、ticket、回调、任务等阶段；
3. 远端可提供的 capability、feature、auth mode、vendor extension、optional payload 字段;
4. 每个阶段写进服务端状态的字段、偏移、对象或 session 变量；
5. 服务端策略位置及其允许/必需的认证方式、算法、凭据或机器身份；
6. 验签、challenge-response、token 校验、证书链或信任链的调用和返回值消费；
7. 身份字段如何映射为用户、节点、租户、服务、管理员或匿名主体。
8. 身份装配材料来源：远端自报字段、本端配置、本端注册记录、连接绑定对象，以及公开可得的对端证书或接口元数据如何进入身份解析。

同一端口可承载多个协议或 fallback；同一协议也可有 UDP、TCP、TLS、代理或隧道形态。每个可观测入口单独登记，再判断是否同一实现。

### 2. 审计顺序

先从服务端安全决策反查，再从远端输入正推，两侧交叉：

1. 找会产出身份、授权角色、会话、节点身份或控制权的决策函数；
2. 列决策依赖的状态字段、政策配置、验证结果和默认值；
3. 反向追踪每个状态字段的写入来源；
4. 对每个远端可写字段，查它是否会影响验证次数、验证方式、证书要求、签名要求、MFA 要求或错误处理；
5. 正向枚举协议输入中的可选字段和扩展，比较其写入位置与安全决策位置；
6. 检查不同认证模式的 OR/AND、顺序、降级、异常和缺失分支；
7. 检查同一安全语义在每个传输形态中是否复用同一状态机；
8. 检查补丁/版本差异中新增的服务端策略读取、状态初始化和调用点重定向。
9. 把“信任链/签名是否验证”“身份对象是否解析”“自报字段是否仅作展示”分开登记；若同一协议有多个模式，逐个检查它们的组合边界。

### 3. 点拆分

独立字段、独立认证模式、独立失败分支、独立身份映射或独立传输形态都成独立点。同根因的多个传输入口可写 `related_points`，但每个入口仍保留自己的触发、观测和差异。禁止把“协议认证绕过”合并成一个点。

候选必须写清四条代码事实：

- 不可信字段写入哪个服务端状态；
- 安全决策如何消费这个状态；
- 服务端权威策略在哪里；
- 验证结果是否被消费，哪些分支会跳过。

另需登记身份材料来源与映射链：若对端身份由公开可见材料或自报字段映射，必须区分验证、解析、注册三类分支。

非 HTTP 触发不得伪造成 HTTP 请求。可表达的调用要给协议方向、入口、顺序、阶段、必需参数和观测点；不可表达时按共享合同登记 `not_request_triggerable`。

### 4. 覆盖与移交

交付 0 命中时必须说明协议入口分母、已读实现、未覆盖协议和补齐路径。候选只交 `candidate/open/refuted_statically`；运行结果归 `dynamic_prober`，具体控制绕过方案归 `auth_auditor`。密码学原语弱化可与 `vuln_crypto_misuse` 双报，但各自输出不同语义。

`blocking_controls` 中登记实现实际的认证门。若服务端策略存在但被远端状态短路，则写为 `enforcement_scope` 窄或 `blocker_state=not_enforced`，不得直接写 `control_absent`。
