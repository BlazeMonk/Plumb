---
title: "重定向访问验收"
doc_class: "methodology"
owner: "deployment_engineer"
must_read: false
source: {kind: "manual", ref: "redirect signal classification for protocol-aware deployment acceptance", at: "2026-11-23"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:deployment_engineer"}
  prerequisites:
    - "目标产品已有真实 HTTP(S) 入口，或部署诊断正在观察入口回包"
evidence_required: ["redirect_observation", "redirect_classification", "follow_up_access_validation_or_open_item"]
validity: {as_of: "2026-11-23", review_by: "2027-05-01"}
---

## 目的

`301/302/303/307/308` 重定向是入口回包的一种证据，不是部署成功或失败的结论。部署准出不得因为一个 `302` 直接失败，也不得因为 `302` 存在直接成功。本档定义通用分层验收：先记录协议事实，再按产品语义分类，最后用访问契约决定运行态结论。

本规则适用于任何 Web/API/SSO/入口网关产品，不依赖产品名、默认路径或状态码白名单。

## 1. 协议事实层

无论最终分类是什么，先记录：

1. 原始请求 URL、方法、认证上下文；
2. 初始响应状态码；
3. `Location` 原值；
4. 解析后的绝对/相对目标；
5. 是否跟随、跟随跳数、总超时；
6. 最终响应状态码与语义证据；
7. 是否命中跳转上限、循环、无效目标或跨授权边界目标。

固定 readiness probe 不自动跟随重定向；它只在状态码不匹配预期时报告该 probe 未通过。这个失败的准确含义是“readiness assertion 未通过”，不是“产品部署失败”。若部署验收需要使用固定 probe，合同可显式把预期状态声明为产品入口实际语义（例如重定向本身），并另行完成目标语义验证。

## 2. 产品语义分类

分类必须依据目标产品事实、官方入口文档、配置、实际响应内容或身份流程，不得仅凭 URL 含 `login/setup/error` 猜测：

| 分类 | 判定含义 | 部署验收倾向 |
|---|---|---|
| `expected_login` | 未认证请求被送到产品真实登录页/登录流程 | 访问待确认，不判部署失败 |
| `expected_entry` | 入口按产品合同重定向到预期入口/首页/网关路径 | 需验证目标可得产品语义 |
| `expected_sso` | 入口被送到官方声明的 SSO/身份提供方 | 需验证 SSO 流程闭环，不携带无关凭据 |
| `setup_required` | 被送到首启安装/初始化向导 | 初始化未完成，ready 前必须闭环 |
| `error_destination` | 被送到错误页、错误实例或不可用上游 | 阻塞受影响入口，登记精确原因 |
| `invalid_target` | 缺 Location、目标非法、循环或未经授权跨界 | 登记配置或探测缺口，禁止直接归因产品未启动 |
| `unknown` | 语义证据不足 | 保持待定并补做有界证据，不伪装成结论 |

重定向是访问契约观察，不是载体兼容性事实。已被证据分类为 `expected_login` 的登录页跳转，不得单独推翻此前的兼容性结论；除非重定向分类与载体语义矛盾，或出现新的具体载体缺陷，否则保留环境兼容性状态，等待访问契约闭环。


## 3. 验收规则

- `expected_login` 只有在有效身份执行成功、会话被产品接受、或受保护最小操作成功后，`deployment_result.json.login_verified` 才能 true。只看到登录页不是 ready，也不是部署失败。
- `expected_entry` / `expected_sso` 需验证目标可达且为目标产品语义。若 SSO 未经授权，记录 `authentication_state=pending` 或 open item，不转发生产凭据。
- `setup_required` 不能写 ready；部署专家应按官方 bootstrap/initializer 恢复初始化，而非反复重启入口进程。
- `error_destination` / `invalid_target` 不是环境死亡结论；先核对 listener、发布映射、转发链、配置与日志，定位唯一阻断点。
- 状态断言失败与运行态失败必须分开登记：probe 未通过是观察事实，`runtime_status` 由初始化、依赖、入口、访问、fatal 证据共同决定。
- 不为了验收把 host/playbook 或固定探针的预期码硬改成 302；预期码必须来自产品访问合同。

## 4. 交付字段

重定向分类只保存在部署过程 observation 中；出现 `301/302/303/307/308` 时必须先完成该分类，例如：

```json
{
  "redirect": {
    "initial_status": 302,
    "location": "/login",
    "resolved_url": "http://authorized-origin/login",
    "followed": true,
    "final_status": 200,
    "classification": "expected_login",
    "classification_evidence_refs": ["evidence-1"],
    "authentication_state": "authenticated|challenged|pending|not_established",
    "probe_assertion_result": "passed|failed|not_applicable"
  }
}
```

该对象只说明访问过程分类，不是部署交付字段，不进入 `deployment_result.json`。最终仍只交付固定 8 个结论字段，由 Lead 用其中地址和凭据完成一次真实登录复核。

## 5. 误判禁止

- 禁止把单个 302 写成部署失败；
- 禁止把登录页重定向写成认证成功；
- 禁止把安装向导重定向写成 ready；
- 禁止把固定 probe 的状态码断言失败写成服务死亡；
- 禁止对 `307/308` 任意重放可能有副作用的请求；
- 禁止跨授权 origin 转发凭据；
- 禁止为满足探针调整目标拓扑或把服务改到 host network。
