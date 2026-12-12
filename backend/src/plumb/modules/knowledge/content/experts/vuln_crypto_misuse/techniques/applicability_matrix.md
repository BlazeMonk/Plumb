---
title: "加密误用技法矩阵（CU 族 × 秘密来源 × 消费环境）"
doc_class: "technique"
owner: "vuln_crypto_misuse"
must_read: true
source: {kind: "vault", ref: "contracts §3:54-56,§4.1:80,§4.5:123,140 · catalog:65,107,141,168,176,§4:190,§5.2:196 · taxonomy:374-398,558 · abb 与判例 file:line 见 annex 头「路径基准」段", at: "2026-10-18"}
annex: ["applicability_matrix__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  prerequisites:
    - "workdir 可 grep（ro）＋台账本类行可读；规程篇已走完清点与回溯"
  falsify_by: "CU1–CU9 全 0 命中且附阳性对照与作用域 -> 整篇不适用，走「无发现」＋覆盖缺口说明；或秘密来源全为 per-install CSPRNG 且验签算法固定＋fail-close（逐条给行号）-> 只剩 §3 登记义务；或墙不可读 -> blocked＋NEED_RESTORATION"
  failure_modes:
    - "见弱算法名即报可利用，未核该调用点要的密码学性质（原像／碰撞／扩展）"
    - "把生成侧安全当验证侧安全；把「有验签」当「不可跳过」"
    - "越权：判可解性、发请求、自下 confirmed、跑还原工具"
evidence_required:
  - "sink_row_ref（CU 族＋SR 轴，file:line 或 config_key）"
  - "verdict_tier（§3 三值；静态不可判写「待运行实例证据」＋移交档名）"
  - "technique_pick（选中招＋命中信号＋前置证据）"
  - "coverage_matrix_row（§3 行式；未覆盖格含谁能补）"
  - "verification_spec（规程篇 §5 四必答，交 dynamic_prober）"
validity: {as_of: "2026-10-18", review_by: "2027-04-18", target_range: "任意含加密 API 调用面或 TLS/证书配置的制品（Web/API/固件内嵌）；逐语言不预设签名库，纯离线制品的传输格先天关"}
---

## 概述

适用:本档(`vuln_crypto_misuse`,`sandbox: read-write`)已按规程篇走完清点与回溯、要为某格**选招或证伪某招**(stage `S10`/`S11`)。不适用:清点合格线与覆盖义务(规程篇)、行为验证(`dynamic_prober`)、`confirmed` 重放(`review_attack_validator`)、绕过成立(`bypass_tester`)、链与脚本、还原。本篇按 CU×SR×US 定格选招。

## 下一跳

- [调查规程](../methodology/investigation_protocol.md) —— 合格线、覆盖 ①–⑤ 与三枚 token 的正源(本篇前置)。
- [已记录的误判](../pitfalls/known_misjudgments.md) —— 被指「弱算法名当可利用」「生成侧当验证侧」时。
- [书架地图](../overview.md) —— 看已落地格子。
- [阅读协议](../common/discipline/reading_protocol.md) —— annex 纪律与申报口径(起草区豁免)。

## 正文

### 1. 三轴值域(格子清单=此三轴)

**CU 九格**:**CU1** 弱/弃用算法与块模式(ECB/DES/RC4)|**CU2** 机密性模式缺完整性(CBC/CTR 无 MAC、padding 可区分、可塑性)|**CU3** IV/nonce 来源不当|**CU4** 密钥来源与生命周期(常量、占位符未替换、无轮换)|**CU5** KDF 与摘要(无 salt/salt 常量、低迭代)|**CU6** 非 CSPRNG 进安全决策|**CU7** 证书与 TLS 校验弱化(trust-all、hostname 不校验、`setVerify` 弱化、默认 truststore)|**CU8** 签名与完整性验证缺陷(alg 混淆与 `none`、跳过/fail-open、覆盖范围、扩展构型、非 MAC 原语当 MAC、编码规范化差)|**CU9** 加密与编码混用(base64/hex/XOR/自研 decryptor 当加密)。**秘密本体登记让渡 `cred_config_hunter`**。
**SR 来源四值**:**SR1** 制品内编译期常量(可离线提取)|**SR2** 出厂占位符、部署期未生成|**SR3** 运行期派生(per-install CSPRNG=阴性对照;或 KDF 自低熵输入)|**SR4** 攻击者可控片段(报文头 IV、`alg`、`kid`、padding、进签名原文的参数)。
**US 四值**:**US1** 会话与身份验证|**US2** 制品与更新链(固件签名、license、备份包)|**US3** 传输层 TLS|**US4** 存储与字段级(DB 列、口令摘要、密钥库)。
注意:CU/SR/US 三码为**本档折算**,上游无此名(annex 头「路径基准」段已就地声明);禁止跨档裸引。

### 2. 判别表

| 招 | 适用信号 | 前置 | `falsify_by` | `failure_modes` |
|---|---|---|---|---|
| 弱原语定点 | CU1/CU2:cipher 串含 `ECB`/`DES`/`RC4`;裸摘要承担完整性 | 实例化原文行 | 实为 AEAD(GCM/Poly1305);或摘要只当校验和 | 见 `MD5` 就报;配置**可选值**当实际用 |
| IV/nonce 来源 | CU3:IV 由常量/全零数组/密钥本身构造,或取自报文头 | IV 定义行 | 每消息随机生成且唯一性有据 | 「没见 IV 参数」当安全;IV 与 key 同常量只报一条 |
| 密钥来源与轮换 | CU4:SR1/SR2 命中,或部署后无生成逻辑 | 来源跳到定义行或「grep 0 命中」 | 运行期 CSPRNG+服务端存储+HMAC | 见生成函数就报硬编码;补丁后未复核轮换 |
| KDF 与摘要用途 | CU5:口令存储用裸 MD5/SHA1、salt 常量、迭代偏低、`PBKDF2WithHmacSHA1` | 核该点要原像抗性还是完整性 | 摘要只作查表键/文件名 | 弱摘要一律记可利用,未核用途 |
| PRNG 熵源 | CU6:非 CSPRNG 产物进安全决策(弱侧签名表=规程篇 §3③,禁止两处漂移) | 追产物到 token/密钥/nonce 落点 | 实为 `SecureRandom`/`secrets`/`UUID.randomUUID()` | 未见生成函数即判「无该面」 |
| TLS 与证书校验 | CU7:trust-all TrustManager、`InsecureSkipVerify`/`rejectUnauthorized:false`/`InsecureIgnoreHostKey`、hostname 返常量真 | 调用点+**是否装配** | 严格比对实现存在,且该客户端不在业务路径 | 库示例或未装配工具类当生产配置 |
| 验签 fail-open | CU8-a:验签在 `if(sig!=null)` 内、`isSigned()` 为假即消费、异常 `catch` 后继续、返回值未用 | 失败与缺失分支行号 | fail-close 且算法固定取自配置(pin) | 「有验签函数」即判安全;只查声明不查调用点 |
| 自制 MAC 与编码差 | CU8-b:`H(secret‖data)` 自制摘要 MAC、非 MAC 原语(bcrypt)当签名、验签原文取自解码前 | secret 相对位置+解码/归一时序 | 用库 HMAC 且 secret 不入可拼接原文;后缀构型 | 前后缀不分列即下「可扩展」;方法签名当加密签名 |
| 编码当加密 | CU9:`base64`/hex/XOR/自研 `decrypt(int,int)` 当「加密」 | 编码器结构指纹+双向对照 | 另有 AEAD/HMAC 保护完整性 | 只跑阳性对照即下「无该面」;混淆墙自行拆(->三枚 token) |
| oracle 面登记 | CU2/CU4/CU8 交叠:padding 可分、`equals` 布尔、时间差 | 可区分面行号 | 无任何观察面上的可区分差异;认证、同主机、loopback 或未发布只登记为触发/授权前置 | 禁止越权判可解/可爆/可扩展;写「**待运行实例证据**」+`bypass_tester` |

### 3. 覆盖矩阵与结论档（g3 投影）

义务 ①–⑤ 活形式在规程篇 §6;本篇给**格清单与行式**:行=真实基线行映射 CU×SR 命中，列=US+结论档。行式必须包含:`baseline_key|baseline_identifier|method/path_or_symbol|CU#|SR#|US#|file:line/config_key|判定档|依据行号|evidence_refs|point_ids|laterality|谁能补`（样板 annex）。

结论三值=规程篇 §6③ 的**候选/warnings/已否证**。已否证必须由真实基线行或共享实现分组证据支撑，并给分组范围、成员定位、阴性控制与 `falsify_by`;不能只用 baseline-index observation、数字循环生成、全库关键词未命中或“总数从 600 到 600”充数。无轴值的入口写“不适用/未观察到的具体原因”，不得伪造 CU/SR/US。与全局 `coverage_matrix.csv`、point 矩阵、`unreached_baseline_entries` 用同一 identifier 对账;身份集合、差集、重复与让渡行由 `coverage_reconciliation.json` 记录。

缺任一格说明=g3 unmet。
`check_kind` 分型(供 gate cite):`evidence_ref`=五项 `evidence_required` 各带 `file:line`/`config_key` 或「**待运行实例证据**」+移交档名;`manual`=g1–gz 逐条 met/unmet+理由,0 命中带阳性对照与作用域写死;`schema`=覆盖声明字段齐(基线来源、真实身份、行级依据、未覆盖清单、差集与原因)。

### 4. 逐点请求与拆分(g5 活形式)

按实际入口与边界构造;候选、两类对照分文件。本地点列输入、密钥、开关、执行与权限。独立 CU、入口、SR、US、分支或 oracle 拆点。

### 5. 档边界与移交(活形式)

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁判定、rework 与终态、冲突台账标记(仲裁交 `conductor` 按 cat§3.2)、熔断**执行**(权在 `ops_fleet_engineer`,cat§4:190)。
`[本]` ＝ 本档唯一动作形态:只读观测 + 写 evidence/delivery 字段;禁止执行、禁止发请求、禁止自行重放、禁止解包写盘、禁止跑还原或反编译工具、禁止写 KB、禁止自记终态、禁止下跨类裁决。

- 清点/定位/选招/`verification_spec`=`[本]`;**发请求与行为验证**=`dynamic_prober`;**`confirmed`**(须 `machine_observed`+repro)=`review_attack_validator`;**判绕过成立**=`bypass_tester`;**链组合**=`chain_analyst`;**脚本固化**=`poc_author`;**还原/反编译/解包**=`extractor`/`code_restorer`。
- 需二次手段只登记三枚 token(值域规程篇 §7),派单 `[K]`。**纯静态 `confidence` <= `med`**(cat:65,141);消费方引 contracts §4.5:123 原集合(禁止扩充);裁决优先级 cat:196(禁止P5);同族分界活形式在规程篇 §8。
