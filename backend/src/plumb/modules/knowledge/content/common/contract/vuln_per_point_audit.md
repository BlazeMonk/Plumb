---
title: "vuln_* 逐点审计契约（每个点一套完整档案）"
owner: "common"
doc_class: "rule"
must_read: false
source: {kind: "manual", ref: "运营者裁定：漏洞类专家按接口或漏洞点拆分交付；每点必须有完整审计报告、Burp 风格请求、完整触发链与不可直接触发时的利用条件；2026-10-28 裁定：输出目录按 {session_id} 后缀隔离；2026-11-10 追加：全部静态 vuln_* 审计必须真实消费基线并显式交付 sink→source reverse_trace、接口/非接口覆盖差集与顶层结论块", at: "2026-11-10"}
evidence_required: ["dl:", "ev:", "ar:"]
validity: {as_of: "2026-11-10", review_by: "2027-04-28"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "prefix:vuln_"}
  not_applies: []
  enforcement:
    - "kernel_gate:out-{session_id}/points 按点拆分，多接口合并即 fail"
    - "kernel_gate:每点六件齐备，缺件即 partial/fail"
    - "forbidden:self_replay_request"
---

## 概述

适用：全部 `vuln_*` 专家。目标：把每个接口、函数或二进制入口的候选漏洞拆成独立、可移交的完整档案；不同点禁止合并。每个点必须同时登记会阻断利用的安全控制（blocking controls），供 `auth_auditor`、`bypass_tester` 与 `dynamic_prober` 构造对照与绕过验证。静态专家只构造和推演请求，不发送请求，不宣称 `confirmed` 或可利用。

静态审计的入口分母必须来自 kernel 注入的 `context/product_material_index/static_baselines.json`：先读取 accepted `interface_inventory` 基线，再按条目/接口/符号分配审计范围。accepted `interface_inventory` 行是唯一必需的机器分母来源；`attack_surface` 行只是可选语义补充，不得因缺少独立 `attack_surface` 行而把接口面整体判为 unresolved。源码检索只用于追踪已映射基线条目，不得从全库关键词搜索直接开始，也不得把未映射到基线的历史经验当作当前产品审计点。覆盖身份必须保留真实 baseline identifier，并用 B/M 身份差集报告遗漏、越界、伪造、重复与让渡；行数相同不能代替身份相等。所有 `vuln_*` 静态专家必须从本类 sink 反向追溯到真实入口或给出 `unreachable|blocked|static_unknown` 证据，再交付正向 source-to-sink 链作为证据摘要。反向链不得停在 handler、facade、注解、DAO、command factory、service facade、event/job/plugin dispatcher、template/expression engine 或其他框架中介；没有反向链的零候选/覆盖结论只能 partial。同一注册文件/source_path/组件/路由族只是弱分组线索：负结论必须绑定该 identity 自己的具体 handler/action 轨迹，不得继承组级结论；命中本类 sink 的成员必须拆例外点。访问控制只登记为 `auth_precondition`/`blocking_controls`，不是否证依据；source→sink 存在时保持 candidate 交给后续可达性、绕过和动态验证。
同理，same-host/loopback/local-only/Unix socket/无网关映射仅登记为可达性和触发前置，不是排除依据；不得为了外部 ingress 口径把这些入口从分母删除。这些前置必须逐点写到 `trigger_preconditions`、`auth_precondition`、`blocking_controls` 和非接口 ledger，供后续链路专家组合利用。

## 下一跳

- [../contract/delivery_schema_usage.md](../contract/delivery_schema_usage.md) —— Delivery 与 findings 字段归属
- [../contract/vuln_static_audit_gate.md](../contract/vuln_static_audit_gate.md) —— 新工单的 ``vuln-static-audit/v1`` 跨制品机器合同
- [../contract/product_final_output.md](../contract/product_final_output.md) —— `out-{session_id}/` 可写路径与 Markdown/CSV 纪律
- `dynamic_prober` / `review_attack_validator` —— 运行实例证据与重放；`poc_author` —— 已验证链的脚本固化

## 正文

**1. 点编号与目录**

`point_id` 必须稳定且可追溯到代码；由接口 ID 或入口函数、HTTP 方法/路径或 native 符号、source/sink 位置和同源变体序号组成。每点单独写入：

```text
out-{session_id}/points/<point_id>/
├── audit_report.md
├── request.burp
├── trigger.md
├── chain.md
├── expected_response.md
└── point.json
```

多步动作使用 `request_01.burp`、`request_02.burp`，并在 `point.json` 的 `burp_request_file` 中列出全部文件。禁止把两个接口、两个 sink 或同接口两个独立变体合并成一个目录；同一接口的同一 sink 可按变体拆分并在报告中声明关系。

每个 `analysis_report.md` 顶部必须输出统一结论块，包含 `vulnerability_found: yes|no|partial`、`vulnerability_count`、`confirmed_vulnerability_count: 0`、`full_analysis_status: complete|partial|blocked`、`interface_analysis_status`、`interface_denominator`、`interface_closed_count`、`non_interface_surface_analysis_status` 和 `top_gaps`。专家 frontmatter 若声明 `static_audit_coverage.unit=method_family|semantic_unit`，结论块还必须包含 `semantic_unit_analysis_status`、`semantic_unit_denominator`、`semantic_unit_closed_count`，以专家目录冻结的 semantic catalog 为覆盖主体。`full_analysis_status=complete` 只有在工单绑定的 coverage policy、非接口 surface ledger、专家类别矩阵和 reverse_trace 证据均闭合且无 baseline gap 时允许。`interface_identity` 专家使用 accepted baseline 的真实接口身份集合；`method_family|semantic_unit` 专家把 accepted 接口 anchor 作为 provenance，不把接口清单当作覆盖分母。结论块中的 `interface_denominator`/`interface_closed_count` 只按该 anchor 身份复算，`semantic_unit_denominator`/`semantic_unit_closed_count` 才按专家自有目录复算；不要把接口清单总行数写成 interface denominator。非接口面（自定义端口/协议、scheduler/job、queue、本地 IPC/socket、agent callback、容器或 bridge 内部链）必须进入专家类别/语义清单，不得为了凑完整而从分母删除。每个 `audit_report.md` 还必须携带**专家类别覆盖附录**：按对应 E 档方法论的语义单元/类别矩阵逐项声明分子、分母、B/C/等效分类值、证据引用、处置和未覆盖理由；或引用同一任务中已验收且 host 可读取的 class-coverage 制品。仅有本点结论或路由级未覆盖列表不能代替类别矩阵。

**2. audit_report.md 固定章节**

标题写 `# <point_id> — <专家类> audit report`，以下十节按序全写；无内容写「无」和原因：

```text
## 1. Point identity
## 2. Vulnerability mechanism
## 3. Source-to-sink trigger path and reverse trace
## 4. Auth and access preconditions with blocking controls
## 5. Complete trigger chain
## 6. Simulated Burp request
## 7. Expected response delta
## 8. Counterexample and negative control
## 9. Exploitation requirements when not directly request-triggerable
## 10. Follow-up and provisional status
```

第 1 节必须先列出本点对应的 `interface_inventory_refs`（key、identifier、路径/符号和 evidence/artifact ref），并说明为什么该点属于这些基线条目；若本轮注入了 accepted `attack_surface`，可额外登记 `attack_surface_refs` 作为语义补充。无法映射时写 `unmapped_baseline_gap` 与缺失的上游材料；这种点只能是 `open` 或 `gap`，不得升格为候选结论。第 4 节必须给阻塞点表，行语义见下文“阻塞点字段”。第 6 节可以引用 `request.burp`，但报告必须说明每个动态字段为什么这样取值。第 10 节写 `candidate|refuted|open`、下一专家和缺口，禁止自封 `confirmed`。

**3. request.burp 纯净请求格式**

`request.burp` 是可直接粘贴 Burp 的原始请求，不是 Markdown 代码块。HTTP 点输出请求行、必要头、空行和完整正文；`Content-Length` 写真实计算值，无法确定时写 `<calculated-content-length>` 并在 `trigger.md` 说明。多步链每个请求一个文件。非 HTTP 入口若无近似交易外请求则该文件写`not_request_triggerable`加入口符号、调用约定和必需字节/参数，禁止编造 HTTP 请求。

**4. trigger.md**

必填字段：

```text
trigger_style: request|stateful|race|native|binary|not_request_triggerable
trigger_preconditions:
request_sequence:
environment_requirements:
authorization_requirements:
side_effect_requirements:
state_setup:
```

`request` 表示单次请求可到达 sink；`stateful` 表示必须先建业务状态；`race` 表示并发窗口；`native` 表示进程内调用；`binary` 表示本地输入文件或载荷；`not_request_triggerable` 表示无交易外请求可达。处理机读取、竞争条件或本地输入时，不得把一条参考 HTTP 请求说成充分触发条件。

**5. chain.md**

按行完整映射：`entry_point`、`source_input`、`sanitizer_or_bypass`、`controlled_data_path`、`sink`、`execution_context`、`observable_side_effect`、`downstream_impact_boundary`、`next_expert_or_verification`。每字段写成 `field: evidence | explanation`，并补一行 `blocking_controls: evidence | control mechanism / scope / state`。缺少位置证据时写 `unknown`，不得推断填充。没有阻塞点的点写 `blocking_controls: none` 并给静态覆盖理由。末尾写 `confirmed: false`、`machine_observed: absent`、`status: candidate|refuted|open`。

链文件还必须显式追加反向对象：

```json
reverse_trace: {
  "stop_state": "entry|unreachable|blocked|static_unknown",
  "hops": [
    {"location":"<file:line>","action":"<该跳的真实动作或控制>"}
  ]
}
```

`reverse_trace` 从本类 sink 开始反向排列。`entry` 必须能映射回 accepted baseline；`blocked` 需要覆盖 scope 与拒绝态/等价安全语义；`unreachable` 需要调用图或常量证据；`static_unknown` 明确缺口和补证 owner。正向链和反向链终态必须一致。

**6. expected_response.md**

按序写：URL 与方法、原始请求、正常对照、非恶意对照、预期响应差、噪声与已知误报、候选性说明。预期差只能来自静态代码逻辑、公开文档或历史情报；不得把响应差写成已发生事实。

**7. point.json**

每点一个 JSON 对象，固定字段：

```json
{
  "point_id": "<stable_id>",
  "expert_id": "<expert_directory_name>",
  "kind": "vuln-<class>",
  "interface": {"id":"<interface_id>","method":"<method>","path_or_symbol":"<path_or_symbol>","location":"<file:line>"},
  "baselines": {
    "interface_inventory_ref": {"key":"<materials_index_key>","identifier":"<method|path|symbol>","evidence_refs":[]},
    "attack_surface_ref": {"key":"<materials_index_key>","identifier":"<component|entry|surface_id>","evidence_refs":[]},
    "unmapped_reason": ""
  },
  "baseline_coverage": "covered|partial|unclear",
  "unreached_baseline_entries": [],
  "source": {"location":"<file:line>","input_form":"<param|header|body|path|cookie|native_input>"},
  "sink": {"location":"<file:line>","type":"<expert-defined-sink-type>"},
  "reverse_trace": {"stop_state":"entry|unreachable|blocked|static_unknown","hops":[{"location":"<file:line>","action":"<semantic>"}]},
  "trigger_style": "request|stateful|race|native|binary|not_request_triggerable",
  "auth_precondition": "anonymous|user|admin|internal|local",
  "blocking_controls": [
    {
      "control_id": "<source_expert_id>.<point_id>.C001",
      "layer": "uri_routing|authentication_login|session_token|crypto|business_code|framework_middleware|runtime|unknown",
      "control_type": "<semantic_control_type>",
      "location": "<file:line or config_key>",
      "control_mechanism": "<what the control validates or normalizes>",
      "blocks": "<what this control blocks>",
      "enforcement_scope": "<routes, methods, tenants, roles or inputs covered>",
      "blocker_state": "enforced|conditional|not_enforced|unclear",
      "evidence_refs": [],
      "runtime_facts_needed": []
    }
  ],
  "blocking_control_coverage": "covered|partial|unclear",
  "burp_request_file": ["request.burp"],
  "trigger_file": "trigger.md",
  "chain_file": "chain.md",
  "expected_response_file": "expected_response.md",
  "evidence_refs": [],
  "coverage_status": "candidate|refuted|open",
  "state": "included|gap|excluded"
}
```

`baselines`、`baseline_coverage` 和 `reverse_trace` 是强制字段。每个点至少映射一个 `interface_inventory_ref`；`attack_surface_ref` 仅在 accepted `attack_surface` 材料存在时登记。`unmapped_reason` 仅用于登记真实上游基线缺口，写它时 `status` 不得高于 `open`。`unreached_baseline_entries` 必须列出 `{baseline_key,identifier,reason,next_owner}` 形式的真实基线身份，记录本轮未深入或未完成追踪的条目，供 Lead 计算总覆盖缺口；没有缺口时可给 `[]`，禁止泛化说明。`blocking_controls` 是强制字段。候选若被控制阻断，`blocker_state=enforced`；注释、日志或未消费的校验返回值不能算 enforced。任何疑似控制先读注册顺序、规范化流程和返回值消费路径；证据不足写 `unclear`。确实没有静态阻塞点时输出空数组，并令 `blocking_control_coverage=covered`。`evidence_refs` 至少一条，被 excluded 的空点除外。同类多命中必须继续登记；0 命中交付覆盖声明并写明分母，禁止伪造空点。
