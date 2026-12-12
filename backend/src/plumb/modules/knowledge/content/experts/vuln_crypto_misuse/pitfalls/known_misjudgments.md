---
title: "加密误用静态研判九族误判与越权信号"
doc_class: "pitfall"
owner: "vuln_crypto_misuse"
must_read: true
source: {kind: "vault", ref: "本项目 vault/targets/taxonomy 与历史 annex", at: "2026-10-22"}
annex: ["known_misjudgments__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  misjudge_signals:
    - "见弱算法名即判可利用，未核该调用点要原像抗性、碰撞抗性还是扩展"
    - "生成侧不可预测即判验证侧安全，未核有无服务端秘密绑定"
    - "见密钥/签名函数就报硬编码，未核编译期常量还是 per-install CSPRNG"
    - "把未装配、已废弃或被白名单中和的加解密工具当候选"
    - "只查有无验签函数，未查失败/缺失/异常分支是否 fail-open"
    - "把方法签名或参数类型签名当加密签名清点"
    - "证书或加密 API 调用点当纯本地操作，未追到最底层 connect"
    - "混淆或编码墙自行拆，未登记三枚 token 与墙类型"
    - "覆盖矩阵只有分子；0 命中缺阳性对照或作用域写死"
    - "多个 CU、入口、来源跳、消费环境、失败分支或 oracle 通道合并成一个点;请求边界/编码差异未保留"
    - "文中出现可解密、绕过成立、实测请求、还原产物或 confirmed"
    - "covered/refuted/not_applicable 行大量复用通用 generator basis，却无真实方法定位、反向链或等价组条件"
    - "auth_precondition=user/admin/internal 却写 blocking_controls=[] 且 blocking_control_coverage=covered，未定位 filter/interceptor/session 字段或生效范围"
    - "同一组内认证、密钥来源、算法参数或调用分支不同，仍把代表行结论外推到全部成员"
    - "矩阵或报告承认未追踪、未核实认证前提，full_analysis_status 仍写 complete"
  contrast_ref:
    - "experts/vuln_crypto_misuse/methodology/investigation_protocol"
    - "cred_config_hunter"
    - "bypass_tester"
    - "review_attack_validator"
    - "extractor"
---

## 概述

适用:本档(`vuln_crypto_misuse`,`sandbox: read-write`)在 stage `S10`/`S11` 报候选、写覆盖声明或判 status 之前的自查负样本;被指「弱算法名当可利用」「生成侧当验证侧」「有验签当不可跳过」时按对应族处置。不适用:他档误判、真发请求与重放的结论、绕过是否成立。

**自查信号见 frontmatter `misjudge_signals`**（PJ0 与 PJ1–PJ9 对应 §1，覆盖伪造/复制证据/差集和点覆盖对账归 PJ9，其余边界类对应 §2）。判例原文与长表在 annex(默认不读)。

## 下一跳

- [调查规程](../methodology/investigation_protocol.md) —— PJ1–PJ9 判据正源(四问、三问与两构型、覆盖 ①–⑤、三枚 token)。
- [适用性矩阵](../techniques/applicability_matrix.md) —— 取 CU/SR/US 值域、`falsify_by` 与档边界清单时。
- [书架地图](../overview.md) —— 看已落地格子。
- [阅读协议](../common/discipline/reading_protocol.md) —— 读法与申报口径(起草区豁免)。

## 正文

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。
**本档加严**:禁止判可解性或密码分析成立、禁止抄录秘密值(§2)。

记号:A=annex 判例(§1 性质/§2 生成侧/§3 密钥面/§4 装配/§5 验签/§6 同名词/§7 证书 API/§8 墙/§9 覆盖),P=规程篇。命中即回 P 核,核不过即降级;引用走六类前缀(正源 contracts §1)。

### 1. 九族误判(禁止误判 → 合格 → 处置;gz 活形式)

| 族 | 对照与处置 |
|---|---|
| PJ1 弱算法名当可利用 | 禁止见 MD5/SHA1/DES/ECB 即写「可解密、可伪造」;禁止同产品所有 MD5 调用点当一个结论(A§1:同二进制里 token→查表键需原像抗性、另一处 `H(secret‖data)` 才有扩展面)。先答该点要哪种性质:**原像/碰撞/扩展/完整性绑定**(P§4),再定档;答不出 ->「**待运行实例证据**」+`bypass_tester`。处置:降 `warnings` 或「已否证」+性质依据行号 |
| PJ2 生成侧当验证侧 | 禁止token 由 CSPRNG 生成即判安全;反例向:生成侧弱即判可利用(A§2:验证侧只按 `{email, token}` 查库、无服务端秘密绑定 -> 攻击者自写一条即通过,生成侧多强都无关)。生成与验证分别给行号,验证侧只问「有没有只有服务端知道的秘密绑定在这条数据上」 |
| PJ3 硬编码面误判 | 禁止见密钥/签名函数就报 CWE-321(A§3 阴性对照:per-install CSPRNG+服务端存储+HMAC -> 不可伪造);反例向:常量「可能运行时才组装」即放过;禁止只看本版本、不核补丁是否轮换(A§3:静态 key+IV 跨版本仍在)。按 P§3 四问答;**本体登记交 `cred_config_hunter`**(cat:186),本档只登原语后果 |
| PJ4 未装配或已废弃当候选 | 禁止`@Deprecated`、零调用者、未挂进过滤器链/web.xml/DI 的加解密工具记候选(A§4 三例:Deprecated+0 调用者、SSO token 仍需服务端 ticket、反序列化白名单中和加密能力)。给**消费者确证跑过**的行号;给不出 -> `warnings`,禁止当候选 |
| PJ5 只查有无验签 | 禁止见 validate/verify 调用即判「签名已校验」(A§5 五形:`sig != null` 才验、`isSigned()` 为假即返回未签名断言、异常被 `catch` 后跳过第二重校验、只验摘要值、覆盖 Response 还是 Assertion 判错)。走 P§4 三问,失败/缺失/异常三分支各给行号 |
| PJ6 同名词混淆 | 禁止把方法签名或参数类型串、字符串指纹当加密签名清点(A§6:`signature=[Ljava.lang.String;` 从 URL 解析后与元数据比对,双重编码绕过的是**签名解析**、与密码学无关)。CU8 只收「由秘密或密钥产生的完整性值」;其余归他档,禁止计入本族分母 |
| PJ7 证书 API 当纯本地 | 禁止见「证书主机名比对」即判不发请求(A§7:该方法体内 `connection.connect()`+`getServerCertificates()` 对用户 URL 发起 HTTPS)。sink 追到最底层发起调用的方法体,禁止停在中间调用点;出站目标可控部分交 `vuln_ssrf`,校验弱化留本档 |
| PJ8 墙与编码 | 禁止混淆/编码串「读不出就当无加密面」;禁止自行跑解密器或反混淆;禁止只跑阳性对照(A§8:编码器结构指纹须**双向**——阳性=已知编码件必须命中、阴性=已知明文件必须**不**命中;只跑阳性即下结论=缺失陈述;禁止当否证引)。墙 -> 三枚 token+墙类型(P§7);CU9 按指纹与双向对照只判「有无真密码学层」,禁止判可解性 |
| PJ9 覆盖与档位 | 禁止矩阵只有分子、把清单条数当有效面;禁止「grep 未命中」当否证(信号缺失;禁止等于能力不存在);禁止由数字循环生成业务 identity 或者把 baseline-index observation当作全部负样本依据;同一证据支持多行时必须给共享实现位置、分组范围与成员定位。禁止「只不合规」记候选或不记(A§9)。义务正源 P§6/§1A:真实基线行、分母/分子/未覆盖、B/M 身份差集、重复/让渡行三段齐全;0 命中=真实分母逐行复算+阳性对照(同次普查异类 >=1)+作用域写死「本资产无」;任一 row 仅初筛或 identity 不在 B 中即 partial/gap,禁止 achieved;禁止推广 |
| PJ0 独立点合并 | 一个档案合并多个 CU、入口、来源、消费环境、分支或 oracle。按 g5 拆点;对照请求分文件,本地点列触发条件。 |

### 1A. 伪闭合防护(PJ10-PJ13)

| 族 | 信号 | 处置 |
|---|---|---|
| PJ10 批量标签当覆盖 | 数百行共享 `reviewed_grouped/not_applicable` 与 generator basis，无反向链、组条件或成员例外 | 退回 `gap/unresolved`;只换标签不得计入闭合分子 |
| PJ11 认证前提与控制矛盾 | `auth_precondition=user/admin/internal` 但 `blocking_controls=[]`，或控制覆盖写 covered 而无定义/注册/生效范围 | 补真实控制链;证据不足保留 `unclear/partial`，不得补造 |
| PJ12 代表行越界外推 | 组内认证、密钥来源、算法参数或调用分支不同，却全部引用同一结论 | 仅保留可证明等价成员；其余拆组或补差异链 |
| PJ13 报告覆盖与缺口脱节 | 报告存在未追踪单元或 open gap，却在 `analysis_report.md` 宣称 `full_analysis_status=complete` 或未写入 `reconciliation.gaps`/`open_items` | 研究覆盖缺口如实在 `analysis_report.md` 记 `full_analysis_status=partial` 并同步 `reconciliation.gaps` 与 `open_items`；合同产物完整暂存且缺口已登记后，顶层 `Delivery.status` 填 `complete`（禁自封 `achieved`） |

### 2. 档边界类误判(越权 = 交付无效)

`forbidden` kernel 代码级强制,命中即结论作废,禁止以「为了闭环」正当化。

- **自己判密码分析成立**:信号=出现「可解密／可爆破／可扩展／oracle 成立」。-> 归 `bypass_tester`;本档只登记面与构型,一律写「**待运行实例证据**」。
- **自己发请求或重放**:信号=出现 HTTP 码、响应体或抓包,而 TaskPack 未给 lab 实例。-> `network_request`/`execute_in_target`/`self_replay_request` 属 `forbidden`;证明写进 `verification_spec` 交 `dynamic_prober`,重放归 `review_attack_validator`。
- **自己下 `confirmed`**:信号=「已确认/可利用」而证据无 `machine_observed`+复现包引用。-> `confidence` 三值 `low｜med｜high`(contracts:56),纯静态封顶 `med`(活形式技法篇 §4);cat:196(禁止P5) -> 禁止推翻 `machine_observed`、禁止与 `review_falsifier` 对判。
- **自己跑还原/反编译/解密**:信号=引用本档产出的解包物、解密出的串或反混淆源。-> `extractor`/`code_restorer`;只登记三枚 token(正源 contracts §3,禁止自造互替),派单 `[K]`。
- **只写值不写位置**:信号=交付或 annex 出现密钥/IV/salt/证书/token 却没有 `<file:line>` 或配置键。-> 补位置与形态;秘密本体按原值登记,归属 `cred_config_hunter`(cat:186)。

无发现是合法结论但必须附**覆盖缺口**说明与本类 sink 覆盖矩阵(PJ9、P§6)。「已否证」/「待定档」=P§6 结论类;禁止当 status;`status` 五值与 `stop_reason` 六值正源 contracts §3:54-55(详表 P§7)。
