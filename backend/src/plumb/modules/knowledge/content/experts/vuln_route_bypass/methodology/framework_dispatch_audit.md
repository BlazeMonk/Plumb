---
title: "框架嵌套派发与生命周期鉴权审计"
doc_class: "methodology"
owner: "vuln_route_bypass"
must_read: false
source: {kind: "external", ref: "public technical reports reviewed 2026-10-28; generalized root-cause patterns only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
    - {kind: "artifact_signal", match: "eq:nested_page_form_or_component_dispatch"}
  not_applies:
    - {kind: "dispatch_shape", match: "eq:single_direct_route_map"}
  prerequisites:
    - "框架身份、版本与页面/表单/组件元数据可从源码、模板、配置或二进制恢复"
    - "根节点、嵌套目标和目标校验回调能定位"
  stop_conditions:
    - "嵌套目标最终由同一全局门强制覆盖 -> 记覆盖证据"
    - "框架元数据无法恢复 -> NEED_EXTRACTION/partial，禁止按端口或名称猜测"
    - "仅理论存在历史框架风险而无目标代码映射 -> 不入候选"
  neighbor_boundary: "vuln_admin_surface=面存在与生命周期状态 | auth_auditor=认证控制方案 | bypass_tester=运行验证 | dynamic_prober=实测 | code_restorer=还原 | 本档=嵌套派发图与校验调用错配"
evidence_required:
  - "framework_identity_and_metadata_ref"
  - "dispatch_graph"
  - "root_entry_ref"
  - "nested_target_ref"
  - "validation_callback_ref"
  - "lifecycle_state_ref"
  - "control_pair_design"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "存在 page-in-page、form、event、component、service token 或生命周期向导派发的目标"}
---

## 正文

### 1. 派发图

先承认框架的真实分母，再建图：

```text
外部入口
└ 根 page/handler/component
  └ 派发 token：page/form/event/component/service
    └ 嵌套目标
      └ 可调用方法、保存、导入、恢复、配置或状态迁移操作
```

每个节点写元数据来源与解析函数。派发 token 的分隔结构、顺序、缺失分支和错误跳转必须逐字段登记；不要把整串 token 当一个普通 GET 参数。

### 2. 校验位置

每条边必须回答：

1. 根节点执行哪个校验回调；
2. 嵌套目标是否执行自己的校验回调；
3. 该回调是认证、角色、生命周期状态还是浏览器兼容检查；
4. 回调失败时是拒绝、重定向、异常还是被外层吞掉；
5. 子 form、事件或组件是否还能在外层回调失败后继续执行；
6. 全局门、路由声明安全配置与目标回调是否覆盖同一集合。

只证明根节点可公开、不证明嵌套目标仍被派发，不能进入候选。

### 3. 生命周期面

初始化、安装向导、管理员引导、license 激活、迁移、导入导出、备份恢复和升级确认页面，即使已经完成初始化也必须保留在分母中。对每页记录：

- 完成标志读取位置；
- 校验发生在派发边还是目标回调；
- 目标回调被跳过时状态标志是否仍被消费；
- 重跑流程能否修改管理员、账号、角色、配置或服务状态。

禁止只因页面名称属于 setup、wizard、首次安装或历史功能就判不可达。

### 4. 对照

每条候选至少三组设计：直接访问受保护目标、仅访问公开根节点、公开根节点+嵌套目标派发。补丁研究时再加兄弟目标矩阵：不改变根入口，替换 page/form/component/method/lifecycle 阶段，确认新修补是否覆盖每个目标。每条点按既有 route bypass 六件套交付。
