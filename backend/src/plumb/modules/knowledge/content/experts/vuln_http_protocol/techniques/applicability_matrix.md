---
title: "解析差技法判别表（环境×可控度×层对）"
doc_class: "technique"
owner: "vuln_http_protocol"
must_read: true
source: {kind: "vault", ref: "vault《请求走私笔记》md:7,134-135,192 · 母本仓《uri-confusion》md:31-38,71-72,268-292 · 《rfc-semantic》md:247-266 · 《unauth-rce-pattern-library》md:172-196 · 判例与载荷原文 annex §1–§4 · catalog:21,65,105,141 · contracts:54,56,123 · AGENTS.md:11", at: "2026-10-18"}
annex: ["applicability_matrix__source_excerpts.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  prerequisites:
    - "规程篇 §2 六格已清点、§3 四件合格线已走完"
    - "解析栈 ro 可读；层对已枚举"
    - "deny-by-default -> 变体是否生效非本档输入"
  falsify_by: "任一即整篇不适用：① A＝**托管框架容器**且无自注册路径型 filter 与自研反代层（uri-confusion §0.2:38）-> 只登六格 0 命中＋阳性对照；② C＝单层且无中间层配置 -> 解析差先天不成立；③ 只命中标准件自身解析缺陷 -> 禁止当产品 0-day，版本情报转 `sca_analyst`／`intel_scout`；④ 墙不可读 -> `blocked`＋`NEED_RESTORATION`"
  failure_modes:
    - "沉默当缺席：某格 grep 0 就写「无差异」，缺作用域与阳性对照"
    - "把配置层穿越当 parser 层穿越（Alias/rewrite 类）"
    - "只证一层：写了后端怎么解析，没写前端怎么解析"
    - "越权：发请求、重放、自封 confirmed、判绕过三态、跑还原工具"
evidence_required:
  - "family_cell＋sink_row_ref（招归属＋解析点行）"
  - "env_axis（A 轴判据行）"
  - "controllability（B 轴＋依据行）"
  - "layer_pair（C 轴两侧各一行原文）"
  - "falsify_or_gap（证伪行或未覆盖格）"
  - "verification_spec（§5 四必答）"
validity: {as_of: "2026-10-18", review_by: "2027-04-18", target_range: "含 HTTP 入站面的目标（自研／反代／托管框架＋自注册 filter／含缓存层），不预设栈；无入站面者先天不适用"}
---

## 概述

适用:本档(`vuln_http_protocol`,`本地可写`)已有规程篇 §2 的六格清点,要为某格**选招或证伪某招**(stage `S10`/`S11`)。不适用:清点与一条的合格线(规程篇)、判走私成立与绕过三态(`bypass_tester`)、发请求与重放(`dynamic_prober`/`review_attack_validator`)、链组合(`chain_analyst`)。本篇按 A×B×C 三轴定格选招。

## 下一跳

- [调查规程](../methodology/investigation_protocol.md) —— 取六格清单、四件合格线与分母定义时(本篇前置)。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 招被指「绕过与路由互斥」时。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律与申报口径。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

### 1. 三轴值域(先 C 后 A)

**A 解析环境 3 值**:**自研 httpd**(自研二进制解析 request-line 与头)|**标准 httpd × 自研配置**(Apache/nginx/lighttpd 类)|**托管框架容器**(Tomcat/Spring/Django/FastAPI 类)。
**B 输入可控度 3 值**:**字节级**(行终止符、头序、编码态可写)|**字段值级**(只解析后 header/参数可控)|**路径段级**(只 path 段可控)。
**C 层对 3 值**:**单层**|**两层**(反代×应用)|**三层**(TLS×HTTP/2×应用或 httpd×CGI×框架)。**C=单层 -> 解析差先天不成立**,只剩缓存 key 与 authority 单侧问题。

uri-confusion §0.2:38 短结论条与**例外句**(自注册 filter/自研反代层仍触发)逐字在 annex §1;注意:§0.2 触发信号码属**该方法论文本地编号**,跨档;禁止裸引。

### 2. 判别表(六招对六格;判例 annex §2–§4)

`request.burp` 必须逐字节保留行终止符、头序、空行和长度字段; smuggling 每点至少 `request_01` 恶意前缀与 `request_02` 后续合法请求。HTTP/2 写清楚伪首部与分帧语义。
| 招(格) | 适用信号 | 前置 | `falsify_by` | `failure_modes` |
|---|---|---|---|---|
| **帧边界双读**(帧边界) | A=自研 httpd 或标准件+自研中间层 | C>=两层;`Content-Length`/`Transfer-Encoding` 各有读取点行;TE 优先级实现可定位(rfc-semantic §3.4) | 两层同一取值点|框架统一 framing 无自研中间层|C=单层 | 见「同名头重复」即报走私而无两侧读取点|四模式 `CL-CL`/`CL-TE`/`TE-CL`/`TE-TE`(vault:7)当已证结论 |
| **归一化错序**(URI 归一化) | 解码与归一化分属不同层 | 两侧解码与归一化函数各有行;filter 侧与路由侧非同一份串 | 两侧取同一已解码已归一化串(uri-confusion §1.2:71-72 两序表,annex §1)|托管容器无自注册 filter | 只写「双重解码」不判哪层解码哪层比较|`%2f` 在源码即当成立 |
| **转发头信任链**(authority 与转发头) | 后端读规程篇 §2 authority 格清单里的头做归属或放行 | 读取点行+allowlist 比较行+反代侧处置(strip-then-set/append/不动) | **三态**(annex §3):反代强制覆盖且后端只信反代->真门|未剥离或 append->仍可注入|直接监听公网且读该头->假门 | 见读取点即报可绕过而未判剥离|配置有 `HTTP_HOST $host` 当否证(annex §4) |
| **缓存 key 语义差分**(缓存 key) | 有缓存层且 key 由请求构造;一层归一化、另一层用原始 | key 构造点行+`Vary` 清单+缓存层归属 | 无缓存层(C=单层且无代理缓存配置)|key 与 path/host 无关 | 「用了缓存」即当投毒面|禁止IIS 哈希表判例(rfc-semantic §2.5)当本产品结论 |
| **协议切换面**(协议切换) | 有 `Upgrade: websocket`、h2c 或 HTTP/2 终止转 HTTP/1.1 | 切换点行+切换后谁解析+`:authority`/`:path`→`Host`/request-line 映射行 | 单协议版本无 upgrade 通路|切换后同一份归一化串 | 「支持 WebSocket」即当走私面|禁止用 HTTP/1.1 判据推 HTTP/2 伪首部(uri-confusion §2.13:270-273) |
| **取值序差分**(帧边界×URI 归一化) | 同名头或参数多次出现,两层取值序不同(首/末) | 两侧取值点行+当 list 还是单值的证据 | 两侧同一取值函数|重复即 400(须有拒绝分支行) | 只报「支持重复参数」不判序|禁止越界判污染后果(归 `vuln_object_injection`) |

### 3. gate 可断言分型(供 `exit_gate.items` cite)

`check_kind`:`evidence_ref` 核 frontmatter `evidence_required` 六项各带行号或「待运行实例证据」+移交档名;`manual` 核六格逐格 met/unmet+理由、0 命中带**作用域写死**+**阳性对照**(异类命中 >=1)、四必答齐、无 `confirmed`/绕过三态/实测请求字样。分母与三段=规程篇 §4(单一活形式)禁止另立。

### 4. 档边界(禁止越权,越权=交付无效)

`forbidden`(AGENTS.md:11)kernel 强制,命中即作废:`network_request`/`execute_in_target`/`self_replay_request`/`cross_class_verdict`/`write_kb`。清点/定位/选招/写 `verification_spec` = `[本]`。**判走私成立与绕过三态** `bypassed/not_bypassed/control_absent` = `bypass_tester`(自证亦须重放,catalog §5.3);**发请求**=`dynamic_prober`;**`confirmed`**(须 `machine_observed`+repro)与重放=`review_attack_validator`(catalog P2:21);**链组合**=`chain_analyst`;**脚本固化**=`poc_author`;**还原/反编译/解包工具**=`extractor`/`code_restorer`(三枚 token 值域=规程篇 §5)。**纯静态 `confidence` <= `med`**(catalog:65,141;三值 `low｜med｜high`=contracts:56);需实测一律「**待运行实例证据**」+移交档名,静态推断;禁止冒充实测。

### 5. `verification_spec` 四必答(活形式;g4)

① **逐字节请求原样**:入口(`api_extractor` 行)+行终止符/头序/编码态写死+「探针**原样发出**变体、禁止客户端路径归一化」(annex §4:curl 折叠 `..` 使否证假成立)。
② **预期差异**:两层各应看到什么+可观测面,**body 指纹优先于状态码**(annex §4 `LEN` 鉴别器:同一目标 14/146/817 分属不同门)。
③ **对照**:良性同形+规程篇 §4 阳性对照面。
④ **留给对方定的**:两层是否真读到不同值、反代是否真剥离、缓存是否真按该 key 存——须真执行者一律「**待运行实例证据**」+移交 `dynamic_prober`,禁止本档下结论。
