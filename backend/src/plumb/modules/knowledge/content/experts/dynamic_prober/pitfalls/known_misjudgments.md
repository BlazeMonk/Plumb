---
title: "dynamic_prober 轻量验证误判自查"
doc_class: "pitfall"
owner: "dynamic_prober"
must_read: true
source: {kind: "manual", ref: "dynamic-verifier/v2 + obstacle-solving pitfalls", at: "2026-12-01"}
constraints:
  applies_to: [{kind: "expert_class", match: "eq:A"}, {kind: "stage", match: "eq:S11"}]
  misjudge_signals:
    - "把 CSRF/anti-CSRF/request-forgery 控制拦截当作终点"
    - "首包 400/401/403/302 或缺少登录/前置对象就直接判漏洞不存在"
    - "仅凭 302/403/404/500 状态码差异就把候选写成 exists"
    - "未实测复现脚本或未核对 repro_script_path 存在性就直接交付"
    - "控制面交付附带 CSV、大报告、runlog 或脚本正文导致交付膨胀或格式打回"
    - "把 inconclusive 写成 exists，或把空数组外推为产品整体无漏洞"
    - "测 Web/HTTP 候选前先通读媒体解码/原生二进制/JS 引擎等异构栈文档，或分段翻读 emit_dynamic_result.py 源码"
    - "遇到有据证实 404/未挂载的候选死磕至 0 产物退出，不写 non_positive_outcomes.jsonl 也不跑 emit_dynamic_result.py"
    - "把登录、抓 CSRF、三态发包和日志回查拆成几十次零散单条 curl"
    - "在 authenticated_baseline 自身为 302/404 且候选已脱离未认证登录壳时，未展开验证已知接口清单就直接将 vuln_route_bypass 规则判为 refuted"
  contrast_ref:
    - "experts/dynamic_prober/methodology/investigation_protocol"
    - "experts/dynamic_prober/methodology/csrf_control_verification"
---

## 概述

交付前只核五件事：**非卡点障碍是否真排查过、每个 `exists` 是否有非状态码 marker 与三对照、每条 `repro_script_path` 是否真实跑通、是否标清 `exploitation_conditions`、控制面是否只交唯一紧凑的 `dynamic_verification_result.json`。**

## 正文

### 通用误判与修正表（跨语言 / 跨框架 / 跨产品）

| 误判类型 | 典型表现 | 通用修正动作 |
|---|---|---|
| CSRF 变终点 | 把 CSRF/anti-CSRF/request-forgery 控制拦截当作终点，直接判 blocked 或 `not_exists` | 按 `csrf_control_verification` 动态提取有效 token 或测试通用消解通道，继续在授权 lab 实测，并在成功后于 `exploitation_conditions` 标注条件 |
| 控制拍脑 | 不测三对照或只看 403/302/404/500 状态码差就凭推测判 `exists` 或 `bypassed` | 必须完成 `baseline`/`candidate`/`negative` 同 principal 三对照并取得非状态码 marker；无 marker 一律不进 `verified_vulnerabilities[]`，禁声明 `bypassed` |
| 控制日志失真 | 未保留原始请求/响应/脚本输出证据，或把未跑通的假脚本路径写进 JSON | 原始交互走证据 API 保留 `ev:` ID，实跑 `out/repro/<point_id>.py` 验证退码 0，交付前跑 `emit_dynamic_result.py` 校验文件存在性 |
| **首包即放弃** | 静态示意请求因缺登录、缺前置对象 ID、端口/前缀偏差或无回显而失败，便直接放弃 | 主动用 `work/session_helper.py` 建态、补对象、对准生效端口/路径、或切换无害侧信道盲测（临时文件/日志/回环回调），单点最多 3 轮变体 |
| **路由绕过遇 500/400 误判 `not_exists`** | `baseline`/`negative` 均被鉴权门拦截（登录跳转/401/403），`candidate` 返回后端 `500`/`400` 异常，未查日志、未修正参数即草率判 `not_exists` | `candidate` 跳过鉴权门返回后端异常恰是**已穿门触达受保护 handler 的高价值信号**！严禁单包即判不存在：立即查服务端/容器日志堆栈确认命中的受保护类，对照源码修正合法只读参数重放，或用同一方法族验证同受保护域内另一只读业务端点，拿到真实非状态码业务响应或归因日志 marker 后再下结论 |
| **示例靶标失效直接证伪路由规则（`vuln_route_bypass` 专项）** | 静态附带的示例端点本身依赖前置向导状态或未挂载（`authenticated_baseline` 自身也是 302 空体或 404），`candidate_transformed` 已明显脱离 `unauthenticated_direct` 登录壳，却因未见 200 直接将整条 `route_bypass_method` 判为 `refuted` | 严禁把“示例 URL 自身不可达/缺前置状态”等同于“整条路由变换规则无效”！只要 `candidate_transformed` 已脱离未认证登录壳且 `authenticated_baseline` 自身为 302/404，必须按 `route_bypass_method` 在 `$PLUMB_SESSION_WORK/` 编写受控探测脚本，对 `RouteRegistry` 中跨前缀与组件类型的已知受保护接口做只读分批验证并产出可访问接口列表；证实打通 `>=1` 个受保护接口（具非状态码证据）即判 `exists` |
| **忽略利用条件** | 需登录、仅本地 `127.0.0.1` 或需特定 Token 才触发的真洞被直接丢弃，或交付时不标前提 | 凡满足合理前置可复现的真洞均保留为 `exists`，在 `exploitation_conditions` 如实列出触发条件 |
| **交付膨胀或越界** | 向控制面附带 CSV、大报告、runlog 或脚本正文；或擅自扩大/静默扣减 assigned 分母；或把空结果写成产品无漏洞 | 控制面唯一交付 `dynamic_verification_result.json`；脚本留实验机 `out/repro/`；缺 assigned 输入记 limitation；空数组固定写 `no dynamically reproduced audited vulnerability` |
| **开局读异构栈或脚本源码** | 测 Web/HTTP 候选前先读完媒体解码/原生二进制/JS 引擎文档或逐段读 `emit_dynamic_result.py` 源码 | 开局只读 `taskpack.json`、`inputs/_port_manifest.json`、`deployment_result.json` 与本批 `point.json` 即进入探测；异构栈文档（`media_decoder`/`engine_runtime`/`native_exploit`）仅在目标技术栈命中时按需加载，输入格式跑 `emit_dynamic_result.py --print-schema` 一次获取 |
| **遇 404/未挂载死磕至 0 产物退出** | 有据证实某候选路由 404/未挂载或认证通道暂不可用后反复空耗，既不写 `non_positive_outcomes.jsonl` 也不跑 `emit_dynamic_result.py`，0 文件退回 `partial` | 单点有据排障 2–3 轮确认未挂载/不可复现/缺条件后，立即写入 `$PLUMB_SESSION_WORK/non_positive_outcomes.jsonl`（`condition_blocked`/`not_reproduced`/`refuted`），**必跑 `emit_dynamic_result.py` 生成并提交 `dynamic_verification_result.json`** 正常结单推进后续候选（仅核心实例整体不可达才报 `runtime_prerequisite_gaps`） |
| **零散单条 `curl` 拆分探测** | 将登录、抓 CSRF Token、基线/候选/阴性三对照、服务端日志回查拆成几十次零散命令 | 统一封装进 `$PLUMB_SESSION_WORK/probe_<point_id>.py`（复用 `session_helper.py`），1–2 次 `plumb_lab_run` 完成单点完整三态验证与日志归因 |
