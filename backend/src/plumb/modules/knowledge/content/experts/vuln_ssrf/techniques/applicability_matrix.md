---
title: "出站面技法矩阵（sink 形态 × 可控度 × 回显）"
doc_class: "technique"
owner: "vuln_ssrf"
must_read: true
source: {kind: "external", ref: "cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html（检索 2026-10-17，置信度 中；逐招落点 annex §3）· taxonomy:227-248 · contracts:54,56,80-83 · catalog:65,160,178,197 · 短名与判例 annex §0", at: "2026-10-17"}
annex: ["applicability_matrix__payload_forms.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  prerequisites:
    - "workdir 可 grep（ro）＋台账本类行可读；规程篇 §1–§4 已走完（可控度、校验四查、protocol 面在手）"
  falsify_by: "A 轴 6 族全 0 命中且附阳性对照与作用域 -> 整篇不适用，走「无发现＋覆盖缺口」；或命中行全落 L3/L5（逐行给行号）-> 只剩 §3 登记义务；或 scheme 面被库与类型收窄且四查全过 -> 逐招写不适用机制；或墙不可读 -> blocked"
  failure_modes:
    - "L3/L5 未判就选招：把「有 URL 字段」当「host 可控」，或把配置常量 baseUrl 当注入面"
    - "protocol 面按输入串判：见 `file://` 字样就报可读盘，禁止查库支持面与 handler 注册点"
    - "把沉默当缺席（错误族四类不列）；越权（发请求、自封 confirmed、判绕过成立、跑还原工具）"
evidence_required:
  - "sink_row_ref（A 族＋B 级双标，file:line 或 config_key）"
  - "echo_tier（C 判级；静态不可判者写「待运行实例证据」＋移交档名）"
  - "technique_pick（选中招＋命中信号＋前置证据行号）"
  - "coverage_matrix_row（§3 行式；未覆盖格含谁能补）"
validity: {as_of: "2026-10-17", review_by: "2027-04-17", target_range: "任意含出站请求面的目标（Web/API/网关/固件内嵌）；逐客户端库与部署形态不预设，进程内无网络栈者出站面先天关"}
---

## 概述

适用:本档(`vuln_ssrf`,`本地可写`)已定某行的可控度与校验面,要按格**选招或证伪某招**(stage `S10`/`S11`)。不适用:面上清点与覆盖矩阵义务、污点回溯与校验四查、protocol 面登记与交验设计(均在规程篇)、发出观测(`dynamic_prober`)、重放(`review_attack_validator`)、绕过三态(`bypass_tester`)、链(`chain_analyst`)、脚本(`poc_author`)。

## 下一跳

- [清点与覆盖矩阵规程](../methodology/investigation_protocol.md) —— 清点、二阶四问、校验四查、覆盖义务、protocol 面与交验、终态(本篇前置与登记义务活形式)。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 选招后写结论前自查误判族时。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

### 1. 三轴值域(先 B 后 C;载荷与判例 annex §1–§2)

**A sink 形态 6 族**(族清单单一活形式):**URL 取回型、原始套接字型、协议专用客户端型、资源绑定型、配置与仓库驱动型、网关转发型**(本档折算:母本签名表 6 行 taxonomy:227-234 归 1 族+判例补 5 形态;annex §1)。

**B 可控度 5 级**(值域·定义·逐级证据形态活形式在本节):**L1 全 URL 可控**(含 scheme)/**L2 host:port 可控而 scheme 与 path 硬编码**/**L3 只有 path・query・body 可控而 host 取常量** -> 禁止本档/**L4 间接可控**(先落 DB 或配置、另一路径消费;必走规程篇 §1 二阶四问,禁止与 L1 同级)/**L5 完全不可控**(内部地址为硬编码常量;有端点覆盖常量即回 L2 以上判,规程篇 annex §7.3)。**逐级证据形态**=L1 目标串整条来自输入的构造行原文/L2 硬编码 scheme·path 的字面量行+可控 host:port 的被拼段/L3 host 来源行(常量或 config getter)+输入落 path·query·body 的行/L4 存值行+消费点行+触发方式(走四问)/L5 常量值行或其文件偏移+「全库无端点覆盖该常量」的 grep 证据。

**C 出站可观测面 4 级**:**全回显**(远端响应体或错误详情回观测面)/**半盲**(布尔、状态码或错误族文本可区分)/**纯盲**(只有时间差或无差异)/**带外**(回连监听器;出站 TLS 时观测形态是握手字节)。判不出 ->「**待运行实例证据**」+移交 `dynamic_prober`,禁止默认「全回显」。

### 2. 判别表(六招;**external**=OWASP,检索 2026-10-17、置信度 中;annex §3)

每点绑定一个出站面与scheme;`request.burp` 给入站请求和出站lab collector。存储、调度或代理前置未闭合时写 `stateful` 或 `not_request_triggerable`。
| 招 | 适用信号 | 前置 | `falsify_by` 证不适用 | `failure_modes` 失败长相 |
|---|---|---|---|---|
| scheme 走私面 | A=URL 取回/资源绑定;scheme 位或整串可控(L1) | protocol 面三件齐 | 库只支持 http/https 且有转型证据;无自定义 handler 注册点 -> 逐 scheme 给拒因 | 见 `file://` 字样即报,禁止查库支持面 |
| 解析与表示法变形面 | 有 blocklist 且按**原始串**匹配(规程篇 §2 二查) | 校验函数与库版本、比对对象是串还是输出值、解析点行号、A/AAAA 全查否 | **external** 库不属暴露面;比对解析后规范值且逐记录判公网 | 有黑名单当已挡;只测点分十进制;只查单条 A |
| 校验对象错位面 | 未显式关闭重定向;或校验侧与取用侧各调一次解析 | 关闭项 API 名行号或缺省说明、两处解析调用行号 | 抓到显式关闭项(规程篇 annex §8.4);两侧传递同一解析结果对象 | 没看到跟随代码即当不跟随;只比字符串相等即判一致 |
| 目标协议匹配面 | A=原始套接字/专用客户端;目标非 HTTP 内部服务 | 出站与目标协议各自指认、原始字节写入点行号 | 出站为 HTTP 文本而目标拒 verb 行 -> 干净协议注入不可达 | 由端口可达推协议可注入;HTTP 客户端当原始套接字 |
| 元数据与凭据面 | L1/L2 且元数据段未被拦;目标为云部署形态 | 段覆盖核对结果、部署形态证据(env 引用或配方) | **external** 最小应阻清单逐段命中;或取值须先 PUT 取 token 而本面只读 GET | 用「本地实例无元数据服务」否证;只查单一厂商端点 |
| 网络路径与观测面 | C=带外或纯盲/半盲;出站经代理或有 egress 策略 | 代理 `config_key` 与可否被同入口改写、egress 声明行、监听点占位、错误族四类可区分性、超时与重试 | 出口策略逐段覆盖内部段与元数据段且有配置证据;或超时下界大于观测窗 | 见代理即判不可达内网;代理可改写而不登记新面;单次超时当目标不存在 |

### 3. 覆盖矩阵行式与 gate 断言形态（g2 活形式）

义务 **①–⑤ 活形式在规程篇 §3**(含等价关系与 0 命中两件套),本篇;禁止另写分母公式;行式样例 annex §2。**每行 = A 族+B 级+C 判级+结论三值(候选/已否证/待定档)+选中招或未走原因**。

按 `check_kind` 分两类可核项(供 `exit_gate.items` cite):`evidence_ref` 类=`sink_row_ref` 有 `file:line`/`taint_path` 含消费点与校验点两跳/`check_point_ref` 有行号或「grep 0 命中」声明/protocol 面三件齐;`manual` 类=五义务逐条自答/0 命中附阳性对照与作用域写死/未覆盖格逐项「谁能补」/交验四必答齐(规程篇 §4)/0 处越权痕迹。

### 4. 档边界(禁止越权)

**枚举、定级、选招、登记 protocol 面、写 `verification_spec`** = `[本]`;**发出观测** = `dynamic_prober`(contracts:80);**`confirmed`** 须 `machine_observed`+repro = `review_attack_validator`(catalog:178);**绕过三态** `bypassed｜not_bypassed｜control_absent` = `bypass_tester`;禁止自证(contracts:81、catalog:197);**升级链** = `chain_analyst`(contracts:82);**脚本固化** = `poc_author`(contracts:83)。
- 本档只登记绕过**面**与残余控制,禁止推翻 `machine_observed`、禁止与 `review_falsifier` 对判(研究档层,catalog §5.2);**纯静态置信;禁止超 `med`**(catalog:65)。
- **还原类工具**(`javap -c -p`/GoReSym/de4dot/`unsquashfs`/`binwalk -eM`/按 FS 类型选)= `extractor`/`code_restorer`;本档只登记三枚 token(详表规程篇 §5、正源 contracts:54,禁止互替),派单归 `[K]`。
