---
title: "代码执行技法矩阵（命令面 A1/A2＋引擎面 A3–A6）"
doc_class: "technique"
owner: "vuln_code_exec"
must_read: false
source: {kind: "vault", ref: "vault 02-Java框架漏洞/Strut2 RCE.md:196,253,262,266（个人笔记，置信度 观察；决定性判据仅「黑名单式沙箱须查逃生口」1 条，§3 就地标注）· 内部 sink-taxonomy:73-87,203-213,546,551 · rce-pattern-library:157-165,381 · media-parsing:44-95 · fast-stoploss:72-90 · catalog:65,141,165,170 · contracts §3,§4.1:81 · annex §1–§10", at: "2026-10-17"}
annex: ["applicability_matrix__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  prerequisites:
    - "已按规程篇 §2 走完清点，有 sink 原文行与解释器类型；deny-by-default -> 载荷真实解析与回显非本档输入"
  falsify_by: "6 族全 0 命中且规程篇 §3⑤ 两件套齐 -> 整篇不适用；引擎归属三证据全 0 -> 记「未识别引擎」禁止「无引擎」；C2 只缩小调用语义，不否证 A1 候选；只有入口/参数对可执行选择器、脚本体或实参无控制时才可排除"
  failure_modes:
    - "未定 C 值就选招；拦截器存在当有效（只登黑名单名，不给允许集）"
    - "把 by-design 管理能力当作未授权 exploitability；权限/宿主身份不是 capability 筛除条件"
    - "报错文本当引擎归属；在位当有求值入口；配置键当二进制强制；lore 跨版本或跨产品套用；自研 DSL 当已知表达式语言"
    - "越权：发请求、自行重放、自封 confirmed、判绕过成立、链打通、跑还原工具"
evidence_required:
  - "sink_row_ref"
  - "interpreter_and_call_form"
  - "taint_path"
  - "technique_pick"
  - "engine_attribution"
  - "eval_entry_ref"
  - "interceptor_ref"
  - "verification_spec"
validity: {as_of: "2026-10-17", review_by: "2027-04-17", target_range: "含解释器调用面／表达式语言／模板引擎／JNDI lookup／脚本引擎的目标，不预设语言与框架版本；native 溢出属 vuln_mem_primitive"}
---

## 概述

适用:本档(E 类,`sandbox: read-write`)已拿到 sink 原文行与污点路径,要为 A1–A6 六族选招、给证伪或设计 `verification_spec`(stage `S10`/`S11`)。不适用:清点、能力四问与 `status`(规程篇)、发请求重放、绕过裁决、链组合、脚本固化。静态 `confidence` 封顶 `med`(正源规程篇 §1)-> 禁止自升。

## 下一跳

- [清点与能力四问规程](../methodology/investigation_protocol.md) —— 缺分母、格清单、入口/参数/执行原语/触发条件或 `status`/三枚 token 时(先读)。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 被指「argv 当 shell」「黑名单当净化」「报错文本当引擎」时。
- [书架地图](../overview.md) —— 看已落地格子。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律(`link_pending_init` 豁免)。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

### 1. 三轴值域(单一活形式;分母=规程篇 §2)

**A sink 族 6 值**:A1 OS 命令行|A2 代码求值(`eval` 类)|A3 表达式语言|A4 模板(全表 annex §1)|A5 JNDI 远程加载(需出站与 collector)|A6 脚本引擎。
**B 可控度 4 级**:B1 污点直达(未收窄)|B2 规范化后(编码层)|B3 外层包裹(`shellquote()`/引号内)|B4 常量实参 -> `transitive-reach ≠ taint-reach`。
**C 执行环境 4 值**:C1 shell-string 调用(`sh -c` 类)|C2 argv 参数分离(`execve` 类,禁止重解析)|C3 引擎内拦截器在位(四分见 §3)|C4 受限上下文(restricted mode/只读 rootfs)。判不出 -> 读 exec 原语本体(annex §2);不可定 ->「**待运行实例证据**」+`dynamic_prober`,禁止默认 C1/C2。

### 2. 判别表(9 招,四列齐;判例 annex §2–§10)

`request.burp` 必须携带该点真实入口、内容类型、编码后载荷与至少两个独立载体;无 HTTP 入口写 `native` 或 `binary`。C3/C4 或出站条件不满足时,不得用一条通用 POST 充当完整触发条件。
| 招 | 族×B×C | 前置 | `falsify_by`=证本招不适用 | `failure_modes` |
|---|---|---|---|---|
| 命令面载体与运行时 action(`;`/`|`/反引号/`$()`，或 job/pipeline/restore plugin descriptor) | A1×B1×C1 | 实参直接进 shell 串，或由调度/作业/工单/插件 descriptor 写入后由 loader/scheduler 再读出 | 入口/参数不能写入会被读取执行的 shell 串或 descriptor；外层净化已证实将 shell 元字符完整无害化 | 未复述调度器/加载器读侧;shell 命令过短或仅 ctx 字段 | unquoted var 即报注入;单载体即否证(须 >=2 独立载体);展开当重解析;无回显当未执行 | public action descriptor 但 loader 不执行 |
| 结构化命令/运行时 action(`ProcessBuilder`/`execve`/action class/job/script selector) | A1×B1–B3×C2 | 用户输入、上传或持久配置控制可执行选择器、命令类、脚本文件、job action 或至少一个实参 | 入口到执行原语没有可控选择器/实参；参数只进入只读日志或完全被常量替换 | 把 C2 误当排除;把 admin/login 当排除;只写 command 类名而不追踪实参;未说明选择器/脚本装载来源 | unquoted var 即报命令注入;宿主 harness 权限当目标进程权限 | 用户只能提交系统完全不消费的备注字段 |
| 控制字符 gap(<0x20) | A1/A4 黑名单拦截器 | 逐字符列**允许集**找 0x0a/0x09/0x0d gap | 允许集覆盖 <0x20 全段且逐一转义 | 抄黑名单名当已拦;**函数名**当净化 |
| 驱动 URL/连接串钩子(`INIT`/`RUNSCRIPT`) | A2/A3 字段透传 | 读点对非空输入原样 `return`|随包驱动含该钩子|厂商代码 **0 命中** | 读点有白名单或前缀补齐|驱动不在随包清单(压缩件 grep 必假 0) | 只看字段名就定;文档化功能写成组件 CVE |
| delegate/外部程序拼接(媒体/文档/图像) | A1×B1 | 文件名/路径/元数据进命令行 | C2 且路径经 `realpath` 或后缀白名单|伪协议被拦**且**大小写变体同拦 | policy 黑名单当穷尽;上游 CVE 记成本产品发现 |
| 编码与规范化差异载体 | A1/A2 跨 B1↔B2 | 编码层(Best-Fit/overlong/URL-decode 缺失)且层间语义不一致 | 单字节且 charset-aware|收窄到 `[0-9.]`(须两侧行号) | 复刻通过当数据流成立;忽略解码层 |
| 表达式逃逸(SpEL/OGNL/JEXL/MVEL) | A3×B1 | 归属已定(§3)|入口原文行|入参可控 | C3 在位**且**给该族禁用集证据(版本级);或入口/参数对求值体不可控 |同主机、loopback、Unix socket、未发布或需认证只能登记为触发/授权前置,禁止当证伪 | 自研补丁当已修全;Struts 1 lore 套 Struts 2 系列 |
| 模板执行原语(Freemarker/Jinja2/Velocity) | A4×B1 | **用户片段进模板体**(须给来源行) | 开发者自撰且无用户片段|引擎认错|大小写与严格度合该版本 | 见模板文件就报 SSTI;`#SET` lore 套到大小写敏感的 2.x |
| JNDI 远程加载(LDAP/RMI/JMX) | A5×B1 | lookup 串用户可控|出站与 JDK 版本留对方定 | lookup 串为常量或仅内部固定名|无出站栈(C4)-> 只登记**面** 禁止写「不可注入」 | 一次回连当 `confirmed`;沉默当否证;出站条件写成产品属性 |
| 脚本引擎沙箱外求值(Nashorn/GraalJS/Rhino/Groovy) | A6,C3 在位或在疑 | **先穷尽 eval 入口**(脚本/computed field/配置/参数) | 白名单沙箱且反射与 `Class.forName` 同被禁|配置声明与二进制强制一致 | 沙箱库在位当无面;配置键当二进制行为;入口未穷尽就研究逃逸 |

### 3. 引擎归属与拦截器刻画

**归属只认三种证据**(禁止报错文本):① 制品全量字串命中(压缩件规程篇 §4(d))+**阳性 CONTROL**;② 类名/包名命中;③ `META-INF/services` 或注册代码。三证据全 0 -> `partial`+`open_items`「引擎未识别」;禁止归入已知族或 `refuted`(annex §6)。
**拦截器四分**:黑名单式|白名单式|SecurityManager/沙箱库|配置开关;黑名单式另须查**逃生口**=不在名单内的可达对象与其返回类型(vault 判例 annex §7.3,置信度 `观察`)。有效性**随版本变**,自研补丁须**枚举禁用集** 禁止以「有补丁」结案(annex §10)。

### 4. 证据行式与 gate 形态(gate cite 用;g4 活形式;g6 活形式)

- `evidence_ref`:**ER1** `sink_row_ref`=sink 原文行+族标 A1–A6+语言+`file:line`,grep 可复现;**ER2** `interpreter_and_call_form`=解释器类型+C1/C2+被拼变量(引擎面附归属证据);**ER3** `taint_path`=含 B 级那一跳;**ER4** 覆盖矩阵行按规程篇 §3 义务①–⑤。(规程篇 §2 引用)
- `manual`:**MN1** 能力四问齐(规程篇 §5)缺一即 `partial`;**MN2** `verification_spec` 交 `dynamic_prober`(观测面+>=2 独立载体);**MN3** 拦截器按允许字符集判而非按名,无净化则记「grep 净化 0 命中」;**MN4** `falsify_by` 已执行并给结论(含「不适用」)。
- 命中 `failure_modes` 未显式处置 -> gz unmet 禁止自封 `achieved`。

### 5. 加严与移交

禁止判绕过成立(`bypass_tester`)|禁止载荷与反弹面(`poc_author`)|禁止链组合(`chain_analyst`)。C3/C4 或出站判不出 ->「**待运行实例证据**」+`dynamic_prober`(探针式:算术差分/错误族文本/带外回连);入口未穷尽/引擎未识别 -> `partial`+`open_items`;grep 与解包皆不可行 -> 登记三枚 token(规程篇 §7)。
