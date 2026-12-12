---
title: "沙箱差集研判误判自查：七族信号与正反对照"
doc_class: "pitfall"
owner: "vuln_sandbox_app"
must_read: true
source: {kind: "external", ref: "本项目官方/历史判例与 contracts/catalog", at: "2026-10-22"}
annex: ["known_misjudgments__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  misjudge_signals:
    - "见求值器或模板引擎存在就报差集候选，未先定位边界声明"
    - "见沙箱库名（rhino-sandbox/groovy-sandbox/vm2 一类）就认定有可控求值入口"
    - "把官方自陈「非安全边界」的组件当边界，报 by-design bypass 为漏洞"
    - "名单存在即当生效：未查执行位置、未访问形态、全限定名、最小集"
    - "配置键存在即当生效：漏默认值、fail-open 默认、启动参数抬高、运行期才建立的策略"
    - "把抛错／无输出／HTTP 200 当「面已关闭」或当「已绕过」"
    - "把 by-design 执行或运行环境层机制（容器/seccomp/setuid/SecurityManager/wasm）写成本档逃逸"
    - "凭记忆写 CVE 或沙箱名；把上游库 CVE 当产品缺陷"
    - "多个调用点、边界声明、策略阶段或逃逸族合并成一点；候选与激活基线/无害对照不同形"
    - "文中出现 confirmed、绕过成立、实测请求、还原产物或 bypass-trace"
  contrast_ref:
    - "experts/vuln_sandbox_app/methodology/investigation_protocol"
    - "experts/vuln_sandbox_app/techniques/applicability_matrix"
    - "dynamic_prober"
    - "review_attack_validator"
    - "bypass_tester"
    - "vuln_sandbox_runtime"
    - "vuln_code_exec"
    - "intel_scout"
---

## 概述

适用:本档(`vuln_sandbox_app`,`本地可写`)在 `S10`/`S11` 报候选、填差集矩阵或判 status 前的自查负样本;被指「求值器当边界」「沙箱库当入口」「库自陈非边界没查」「名单写了当生效」「by-design 当逃逸」时按对应族处置。不适用:他档误判、真发请求与重放的结论、绕过是否成立的裁决。信号见 frontmatter 十条(1–8 对应 §1 ①–⑧,其余对应 §2);判例在 annex(默认不读)。

## 下一跳

- [调查规程](../methodology/investigation_protocol.md) —— ①②④⑦族判据正源(四件、矩阵、0 命中两件套、status)。
- [适用性矩阵](../techniques/applicability_matrix.md) —— ③⑤⑥族的十四逃逸族、边界取证四问与逐招 `falsify_by`。
- [书架地图](../overview.md) · [阅读协议](../common/discipline/reading_protocol.md) —— 已落地格子;annex 纪律(起草区 `link_pending_init` 豁免)。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

记号 A=annex(§1 官方定性/§2 名单与装配/§3 沉默与误报/§4 by-design 与层归属/§5 external),P=规程篇,T=技法篇;命中即回对应篇核,核不过即降级。注意:①–⑦ 是**档内局部族序**,跨档;禁止裸引。

### 1. 七族误判(怎么知道在踩 → 合格 → 处置)

| 族 | 可观察信号 | 正反对照与处置 |
|---|---|---|
| ① 求值器当边界 | 候选只有 `eval`/`render`/`evaluate` 调用点,无策略装配点行号 | 禁止「制品里有 Groovy／Nashorn／模板引擎」就报差集。先答 P§3②;**0 声明->`无边界声明` 态**->属 `vuln_code_exec` 候选,本档只双类申报 |
| ② 沙箱库存在当入口 | 结论只有依赖名或 jar 名,无「谁把用户字节交给它」的行号 | 禁止「沙箱库在 lib 里」->有可控求值面(A§2)。先穷尽入口来源(配置项/适配器/公式字段/上传或已存储脚本),0 命中->P§4 两件套;「脚本能跑」;禁止当「有面」(预解析结构可使求值窗口不可达,A§2) |
| ③ 库自陈非边界当边界 | 引了沙箱名却没引官方对边界的定性 | 禁止把编译期 AST 限制、语言级受限执行、进程内 JS 隔离机制、已弃维护的 Node 沙箱库当安全边界(A§1,**external**:官方原句「not a sandbox and not a security boundary」「not a security mechanism」等三句)。这类 bypass 属 **by-design**->禁止报差集,要报须给**厂商自建边界**(A§1) |
| ④ 名单存在当生效 | 只引名单常量或守卫类,无「谁在求值路径上调用它」 | 禁止见 filter/guard 类就判已防护、禁止见配置键就判生效(可能 fail-open)、禁止只在配置文件里找策略(策略可在启动时以代码建立)、禁止只查生产配置(A§2 四判例)。追**实际调用点**与**运行时是否建立**(启动注册代码/系统属性/启动参数);判不出->「**待运行实例证据**」+`dynamic_prober` |
| ⑤ 单一写法验证 | 只试一种拼写或编码;或在客户端已规范化的串上判否 | 禁止名单拦住点形就判无绕过(斜杠形差、Unicode 转义先于词法解码、大小写、拼接分段,A§2 四判例)。编码错位是独立族(T§1),逐形态给行号;**阳性对照须同工具链**(A§3);禁止用目录名关键字断言「无第三方」,须反向查库指纹(A§3) |
| ⑥ 沉默与状态码误读 | 结论以「报错／无输出／HTTP 200」收尾,无错误分类 | 禁止抛错当无面也当命中(三种抛错语义不同,A§3);禁止200 当写入成功;禁止无 marker 当未执行(命名空间下产物宿主不可见而命令已执行)。预分三形态(守卫抛错/名单未装配/结构不可达),marker 与产出才算证据(T§5②);取指纹须真发请求->`dynamic_prober` |
| ⑦ by-design 与层归属 | 结论写「设计上就能跑脚本」,或引容器/seccomp/setuid 层证据 | 禁止admin 跑脚本 stage 当逃逸(A§4 三标准);禁止忽略**增益判据**(母本 模式库:423:admin 本就是 root->增益 0,低权进程->增益 !=0);禁止结论没写「突破了哪条声明」(A§4「无 bypass 组件」判据);禁止运行环境层机制写进本档表->`vuln_sandbox_runtime`;禁止不查「产品自身加固」反证(母本 enforcement/05:96)。结论句式=「声明边界 X 与差集 Y」+re-activation 条件(A§4) |
| ⑧ 独立点合并 | 一个点同时覆盖多个调用点、边界声明、策略阶段、逃逸族或差集成员;候选请求与对照不同形 | 按 g7 拆点;候选、激活基线、无害对照分文件,本地点列全部触发条件。 |

### 2. 档边界与;禁止越权清单(单一活形式;P§1、T§4 指回此处)

`forbidden`(AGENTS.md:11)kernel 代码级强制,命中即结论作废,禁止以「为了闭环」正当化。**信号 → 归属**:

- 出现 HTTP 码/响应体/请求日志而 TaskPack 未给 lab -> `dynamic_prober`;重放 -> `review_attack_validator`。证明只写进 `verification_spec`(T§5)。
- 出现「已确认／可利用／绕过成功」而无 `machine_observed`+复现引用 -> `confidence` 三值 `low｜med｜high`,**纯静态封顶 `med`**(contracts:56、catalog:65);绕过三态 `bypassed｜not_bypassed｜control_absent` 归 `bypass_tester`(contracts:81),禁止产 `bypass-trace`(g3)、禁止「控制缺失」记成「绕过成功」。
- 主体属他档 -> `vuln_sandbox_runtime`(运行环境层)/`vuln_code_exec`(sink 能否执行代码)/`vuln_server_injection`(注入字符集)/`vuln_object_injection`(属性绑定)/`vuln_deserialization`(线格式)/`chain_analyst`(组合)/`poc_author`(固化)/`intel_scout`(上游库 CVE 核验,禁止凭记忆写 CVE,A§5)。
- 引用解包物/反编译产物 -> `extractor`/`code_restorer`;只登记三枚 token(contracts:54,禁止自造、禁止互替):`NEED_RESTORATION`(+墙类型 `packing｜encryption｜obfuscation`)、`NEED_EXTRACTION`、`NEED_SECOND_MEANS`,派单 `[K]`。同位置双类->各自申报、kernel 标冲突、`conductor` 仲裁(cat§3.2);禁止自判归属。

### 3. 收束(gz 活形式)

无发现是合法结论,但必须附**覆盖缺口**说明;本类形态=**本类 sink 覆盖矩阵**(P§2/P§4)。禁止把「已否证／待定档」当 `Delivery.status`:五值与 `stop_reason` 六值正源 contracts §3(P§5)。禁止用「邻档会兜」替代覆盖登记——`retro_adversary` 是「**T 类**判负 100% 复核、其余抽查」(catalog:148),本档判负不必然全量复核。gz:逐条自检,unmet -> `partial`/`blocked` 并写缺什么。
