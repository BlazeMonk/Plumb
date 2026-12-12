---
title: "认证失败终止与派发语义审计"
doc_class: "methodology"
owner: "auth_auditor"
must_read: true
source: {kind: "external", ref: "public controller and framework documentation reviewed 2026-10-28; generalized root-cause patterns only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:auth_auditor"}
    - {kind: "artifact_signal", match: "eq:redirect_on_auth_failure_or_lifecycle_termination_api"}
  not_applies:
    - {kind: "artifact_signal", match: "eq:stateless_reject_without_later_handler_or_filter_execution"}
  prerequisites:
    - "认证检查点、失败响应、页面生命周期、过滤器链和受保护分支可定位"
    - "同一入口能构造正常认证、坏身份与候选变体三组请求"
  stop_conditions:
    - "失败动作抛异常、同步终止当前执行且后续过滤器不运行 -> 记排除证据"
    - "框架生命周期无法还原 -> partial，禁止只凭状态码推理"
    - "候选不能触发受保护服务端功能 -> candidate/inconclusive，不判绕过"
  neighbor_boundary: "vuln_route_bypass=路由解析差异 | bypass_tester=执行验证与三态 | dynamic_prober=行为实测 | 本档=目标专属终止语义绕过方案"
evidence_required:
  - "auth_check_ref"
  - "failure_action_call_ref"
  - "framework_termination_semantics_evidence"
  - "remaining_branch_filter_or_event_refs"
  - "protected_function_ref"
  - "control_triplet_design"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "使用重定向、异步终止、过滤器链或页面事件派发的后端框架"}
---

## 正文

### 1. 分母

对每个认证失败出口建立动作表：

```text
未通过校验
│ redirect / abort / throw / end / completeRequest / return / filter-chain stop
├ 是否抛出并回退当前调用栈
├ 是否终止当前 handler、页面/控制器事件、后续过滤器
└ 受保护分支是否仍运行
```

重定向辅助函数必须单独查：有些 API 有“是否终止当前响应/页面”的布尔或配置参数；参数不同时，语义完全不同。不能把函数名当作终止事实。

### 2. 框架语义证据

每条失败动作回答：

1. 该 API 是同步终止还是仅写响应头；
2. 当前方法返回后，外层框架是否继续调用后续事件；
3. 过滤器、中间件、拦截器和异常处理器是否重启执行；
4. 位置视图、模板渲染、数据绑定或 JSON 序列化是否仍发生；
5. `return` 停止的是当前方法，还是整个请求生命周期；
6. 异步请求、异常补偿、重定向后的 fallback 是否吞掉终止信号。

结论必须引用目标内框架文档、源码、依赖版本或反编译实现；禁止只写“看起来会结束”。

### 3. 方案构造

候选方案不得依赖浏览器不跟随跳转，因为服务端代码是否继续执行与客户端无关。三组对照固定：

1. baseline：正常登录访问受保护功能；
2. negative_control：同入口坏身份，仅改变身份材料；
3. candidate：保留失败动作触发的响应特征，同时驱动一个可观测的受保护服务端副作用。

可观测信号使用管理配置写入、对象查询、文件落点、日志行或内部调用结果，不以 `302/200/403` 单独判定。请求若包含后续表单字段、分派参数或状态键，必须证明这些输入确实被继续执行的生命周期消费。

### 4. 排除与移交

无命中时登记失败动作、终止 API、调用参数和后续执行点；三类都能证明停止即可排除。候选只写绕过方案与请求序列；实际是否 `bypassed` 由 `bypass_tester` 判定，动态证据由 `dynamic_prober` 采集。
