---
title: "路由绕过技法矩阵（门匹配族 × 可控段 × 派发环境）"
doc_class: "technique"
owner: "vuln_route_bypass"
must_read: false
source: {kind: "manual", ref: "母本 auth-filter-uri-mismatch:125-138,150-158 · uri-confusion:91-312,471-487 · web-server-config:127-160 · contracts §3,§4.5:123,135 · 全表 annex §9", at: "2026-10-17"}
annex: ["applicability_matrix__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  prerequisites:
    - "已完成 Wave 0/1 建账：全量上下文清单、门卫与派发映射行、两侧 URI 视图、反代配置与逐条原样豁免清单"
  falsify_by: "门读视图 ≡ 派发读视图（同一取值 API）且门 pattern 集 ⊇ 派发集（给口径与空差集重算）-> 十二招整族不适用，走「无发现＋覆盖缺口」；门为全局兜底且豁免逐项带锚定 -> 只剩登记义务；墙不可读 -> blocked＋NEED_RESTORATION"
  failure_modes:
    - "只证「门被跳过」不证「派发仍命中」（两腿缺一＝沉默，不是绕过）"
    - "「能开门」当「能带路」；缺阴性对照的 0 当否证"
    - "grep 到路径字符串代替差集；未穷举声明源"
evidence_required:
  - "sink_row_ref(门行＋派发映射行，缺一即 g1 unmet)"
  - "view_pair 或 set_diff(取值 API 行＋时机差；或差集成员逐条＋口径)"
  - "technique_pick(招号＋命中信号＋前置，或 falsify_by 原文行)"
  - "verification_spec(基线/变体或差集成员/marker/留给对方项)"
  - "coverage_matrix_row(17 列机器矩阵行，概念九列见规程篇 §4)"
validity: {as_of: "2026-10-17", review_by: "2027-04-17", target_range: "有 HTTP/反代派发面与多层门·映射声明的目标；门与派发同读一份视图且门为全局兜底零豁免者先天关；无入站派发面者不在范围"}
---

## 概述

适用:本档(`vuln_route_bypass`,`sandbox: read-write`)已有全量上下文账本、门行、派发映射行、两侧 URI 视图与豁免清单,要**选招或证伪某招不适用**(`S10`/`S11`)。不适用:分母·矩阵·status(规程篇)、证据形态与越权(踩坑篇)、发请求与重放、绕过三态、链组合与脚本固化(各档见 §4)。

十二招按**失配来源**分两族,同一格只落一族:**①–④ 换一种请求形态或抽象视图，门才失配**;**⑤–⑫ 字符串/字段原样不动、两层 scope 或 route 集合已不同**。它们是语言中立方法族，不是固定 payload 清单，也不是某一个框架的专有效果。§1 值域、§2 两腿判据、§3 gate 形态、§4 边界为**单一活形式**。

对「raw/decoded/normalized 视图差」或「免验 scope × 派发层规范化」类问题，不要只把 payload 归到某一招。先在 `method_family_catalog.md` 建立 Access plane 与 Dispatch plane 的语义错配，再从十二个方法族中选择相符的一族，或标记“本族不适用，理由是...”。

## 下一跳

- [清点规程](../methodology/investigation_protocol.md) —— 还没有门行与派发映射行、或要落矩阵与 status 时(前置)。
- [中间件解析语义速查](middleware_uri_semantics.md) —— 快速核对标准容器/反代/框架默认 URI 规范化行为。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 被指「门跳过当绕过成立」「止损当否证」时。
- 基座阅读协议：`common/discipline/reading_protocol` —— 读法与申报口径。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档允许在授权实验节点通过 `plumb_lab_run` 执行只读摸排、归档内配置读取及内置打包/预检脚本（中间与交付文件限写 `$PLUMB_SESSION_WORK` / `$PLUMB_SESSION_OUT`）；**严格禁止向目标发送攻击或探测请求、禁止自行重放、禁止修改目标或共享环境、禁止反编译第三方标准容器源码、禁止写 KB、禁止自封终态或下跨类裁决**。

### 1. 三轴值域（语言中立；框架函数只作为证据形态）

**A 门匹配函数族六值**:`子串｜定长段前缀｜字节精确｜正则/glob｜路径/前缀语义｜可配置 matcher`——决定哪招可能适用;门与派发用**不同函数**=双重差异=高危。**B 可控段三值**:`全 request-target 可控｜仅路径尾段可控｜仅 header/query 可控`;注意:**`;` 与 `%3b` 不同轴**(实测前者成立、后者落 404)-> 禁止合并计数。**C 派发环境四值**:`标准路由框架｜自研/native 服务｜前置网关/反代＋后端两层｜规则型防护或网关层`——容器可能在**门前**归一化并拒异常段。**第一道闸 = A × C**:门为 `正则`/`精确` 且 C 已归一化 -> ①–④ 多半不适用,只剩 ⑨⑩。

### 2. 判别表(十二招四列;**每格只留决定性一项**,其余判例按需查 `annex/applicability_matrix__case_law.md`)

每点绑定一个门 matcher 与一个独立请求变体；三形态 `.burp` 验证桩与 `g4` 对齐：**`request_01.burp` 写受保护路径无凭据直连对照，`request_02.burp` 写绕过候选形态，`request_03.burp` 写不触发绕过/同域阴性对照**（在 `audit_draft.json` 的 `candidates[].requests` 提供 3 条即可自动生成）。dispatcher/forward 前提缺失时标 `stateful`/`not_request_triggerable`，不得合并成通用变体表。
| 招 | 适用信号 | 前置 | `falsify_by` | `failure_modes` |
|---|---|---|---|---|
| ① 末斜杠/尾点/空段 `//` | A=`正则`·`glob`·末尾斜杠;门不以分隔符结尾 | 门与尾部**不同形**两行 | 门前已规范化;派发无 handler → 404 互斥 | 404 当绕过 |
| ② 相对段/编码点段 `..`·`%2e%2e` | A 读**未规范化/未解码原始路径**配前缀或递归通配免验（免验前缀后追加 `..`/`%2e%2e` 在原始视图下**仍命中放行**，派发规范化后落受保护路由） | 两侧取值调用行+前缀/通配免验项各一 | 门前先完整 decode+normalize，或容器显式拒绝点段/编码点段 | 误以“前缀锚定边界”否证；只查字面归一化即关族；「能开门」当「能带路」 |
| ③ 分号/matrix 双向截断 | **双向**：① 门截断/派发保留（免验前缀+参数+受保护路径）；② **门保留原始参数（不剥 `;`）+ 派发剥离参数**（受保护路径+参数+免验后缀/模式） | 门侧参数处理行+免验项+派发层参数剥离语义 | 门前先拒 `;`/`%3b` 或两侧剥离语义完全一致 | 误以“门卫不剥 `;`”判安全；无**阴性对照**即结论 |
| ④ 大小写/全角/overlong/反斜杠 | A=`正则` 未声明不敏感 | 门模式串+标志行(`(?i)`) | 两侧同敏感;容器拒 overlong;落 catch-all | 「没写 `i`」判可绕;catch-all 响应当 handler |
| ⑤ route-type/扩展派发 | 有**扩展名、action-type 或 handler-type 映射**而门按前缀声明 | 映射行+门 path+容器级约束清单 | 容器级约束覆盖该扩展名=**假 PUBLIC** | 「未标 authentication」当可达;只看应用侧规则文件 |
| ⑥ 动词覆盖/预检提前 return | 免检集含 GET/HEAD/TRACE/OPTIONS | 免检集**逐字**行+开关默认态 | 非白名单动词被拒;该动词无副作用 handler | 「OPTIONS 200」当绕过;`Allow` 头当动词面 |
| ⑦ dispatcher FORWARD/INCLUDE | 门映射**未声明** `dispatcher` | 缺声明行**+**>=1 处调用点行 | 他 filter 已声明;全库 0 处 forward;目标另有门 | 凭「未声明」报候选不找入口 |
| ⑧ 反代门与 `location` 优先级 | 门在反代层且同前缀多形态,或 `alias`·`try_files`·`rewrite` 参与派发 | 反代配置行+后端视图来源行+子请求清单 | 后端第二道门覆盖同一集;前缀不经应用入口 | 「反代放行」当「后端无门」 |
| ⑨ 覆盖面差集(门集 × 派发集) | 派发有**不被任何门覆盖**的成员,或重写产生路由表没有的路径 | 两侧全集口径+差集逐条+「重写路径已回填」声明 | 门为全局兜底零豁免;差集项也无 handler | 漏「类级前缀＋方法级路径」 |
| ⑩ 默认放行与豁免未锚定 | 豁免用**未锚定** `endsWith`·`contains` | 判定行+**是否锚定**+全清单+开关默认值 | token 全带锚定;缺属性走**默认拒绝**分支 | 「有豁免清单」当「可拼接」;漏「缺属性 -> public」框架姿态 |
| ⑪ 静态与调试端点旁路 | 静态/文档/健康端点放行且可落动态派发 | 放行清单行+「能否落动态 handler」+调试端点映射行 | 放行精确匹配且无穿越语义;调试端点无动态 handler 消费路径；同主机、loopback 或未发布只登记可达前置 | 目录列表/状态页当执行面 |
| ⑫ 规则型防护层盲区(WAF) | 规则读的面与 handler **不是同一份** | 规则输入面清单+handler 取值 API 行 | handler 只读规则覆盖那份;门后另有握手门 | 「规则看不见」当「可达」;注意:**只登记面;禁止判成立**(三态归 `bypass_tester`) |

**两腿判据**(活形式,踩坑篇指此处;母本原文见 annex):任一招成立须**同时**确认 a 门 matcher 失配+b 派发仍路由到该 handler。缺一 -> **待定档**。

### 3. gate 可断言形态（g4 活形式）

招①–④ 交 `view_pair`(两侧取值 API 行+时机差函数名或 grep 0 命中),招⑤–⑫ 交 `set_diff`(差集成员逐条+两侧枚举口径)——两条都属规程篇 §1 `sink_row_ref` 双侧要求(g1/g2)。`verification_spec` 四必答正源规程篇 §1(g4);每招要么给命中信号+前置、要么给 `falsify_by` 原文行;「待运行实例证据」带移交档名。

### 4. 档边界(越权即交付无效;通用红线见 `pitfalls/known_misjudgments.md`)

清点门与派发、定位视图差与差集、选招、写 `verification_spec` = `[本]`;**发请求** = `dynamic_prober`;**`confirmed`+重放** = `review_attack_validator`;**绕过三态** `bypassed/not_bypassed/control_absent` = `bypass_tester`(自证亦须重放,catalog §5.3);禁止本档出裁决;链组合 = `chain_analyst`;脚本固化 = `poc_author`;还原工具 = `extractor`/`code_restorer`(三枚 token 正源 contracts §3)。消费方一律引 contracts §4.5:123,135 **原集合** 禁止扩充。**纯静态 confidence <= `med`**(catalog §3:65)。
