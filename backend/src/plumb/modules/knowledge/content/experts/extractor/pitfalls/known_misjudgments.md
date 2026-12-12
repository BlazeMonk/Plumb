---
title: "提取误判：毁证、假阴性与越权"
doc_class: "pitfall"
owner: "extractor"
must_read: true
source: {kind: "retro", ref: "判例逐字见规程篇 annex「毁证判例」「编码与假阴性」「提取优先序」段 · exec-env:115,123-125 · core-rules:80 · re-guide:93,161,185 · bsm:585-587 · plb:205 · contracts:54,56,69,70,127 · catalog:122,159,171 · AGENTS.md:11,16,31,36-37,44,49,59", at: "2026-10-18"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S4"}
  misjudge_signals:
    - "提取物上权限位、属主、时间戳或链接拓扑「整齐得可疑」，却没做过原件复核"
    - "「此件无 X」查不到阳性对照，或阴性只有一条腿（就一个工具没输出）"
    - "结论只引反编译/解包视图，查不到原件坐标"
    - "工具是按文件后缀挑的，且输出为空时没回看结构证据"
    - "递归解包器 rc=0 就收工，嵌套边界没逐个点名"
    - "拿手动解包安装器的树当运行形态，缺生成期密钥/配置/服务却没写进差量"
    - "把上游标「理论路径、尚无先例」的解密链写成可行判据"
    - "整盘/容器拖取含宿主OS、用户数据或无关日志，却缺服务入口、后端代码或生成配置"
    - "修复重派后报告仍把权威输出绑定到旧会话，却当作本档交付"
    - "前端-only资源、系统库或无关服务文件无归属依据仍计入后端制品"
    - "出现 `achieved` 自封、绕过成立、`confirmed`、字符串解密、撞字典或发请求任一项"
    - "最终结构化回复把可等待事件写成 `host_control_wait` 等未在 Delivery 契约中登记的字段名"
  contrast_ref:
    - "experts/extractor/methodology/investigation_protocol"
    - "experts/extractor/techniques/applicability_matrix"
    - "code_restorer"
    - "cred_config_hunter"
    - "dynamic_prober"
---

## 概述

适用:本档交付落笔前的自查、被评审指出「提取物当原状」「解不出当没有」「产物当原件」「整盘拖取」「范围混入」「越权」时的对照。不适用:混淆还原(`code_restorer`)、真跑触发(`dynamic_prober`)、绕过成立与 `confirmed`(`bypass_tester`/`review_attack_validator`)的误判——那些族的活形式在各自档,本篇只写**边界处的误判**(§3)。

四节:交付前自检(gz)/十族误判/与姊妹档的分界误判/越权六禁。族名=语义名(**本档未自造字母数字码**)。

## 下一跳

- [提取规程](../methodology/investigation_protocol.md) —— 十族误判的正源判据:来源范围、五项合格线、七面、三枚标记与后端分母口径。
- [载体族与逐族证伪](../techniques/applicability_matrix.md) —— 后缀当封装、报完成当解完两族的招级证伪列。
- [本库书架地图](../overview.md) —— 看已落地格子。
- [基座阅读协议](../common/discipline/reading_protocol.md) —— 读法与申报口径。

## 正文

### 1. 交付前逐条自检(gz;活形式)

`gz` 断言逐字=「交付前逐条自检，未覆盖即 partial/blocked，禁止自封 achieved」(`AGENTS.md:16`)。按序问,任一条 unmet -> 降 `partial`/`blocked` 并写明缺什么(`AGENTS.md:49`):

① 分母有数字、逐件有结论,且每一件都证明归属目标 Web 服务后端?② 每条 `ar:` 五项齐(规程篇 §2)?③ 原件哈希与七面是提取**前**固定的?④ 产物只落本档 `out-{session_id}/`、原件未被改写?⑤ 每处「没有」都有阳性对照+第二条阴性腿(规程篇 §6)?⑥ 运行期才能证的面都写了「**待运行实例证据**」+移交档名?⑦ 撞墙的都带墙型与三枚标记之一?⑧ 范围清单列出纳入/排除、归属依据与覆盖缺口?⑨ 运行时来源是 `[K]` 供给只读快照/挂载,产物只写本档相对 `out-{session_id}/`,且没有混入无关文件?

「无发现是合法结论但必须附**覆盖缺口**说明」;禁止以推测填充(`AGENTS.md:59`)。本档 gate=`g1`/`g2`(规程篇)+`g3`(技法篇)+本条 `gz`;g1-g3 未过即 `partial`/`blocked`。

### 2. 十族误判(族名=语义名;正反对照逐字见规程篇 annex)

| 族 | 症状(可观察) | 为什么错 | 处置 |
|---|---|---|---|
| 毁证当原状 | 提取物上权限位是 `0754`、属主是提取者、时间戳同一秒、链接全变普通文件 | 那是提取环节改的,禁止目标原状;上游判例的报错串**完全不指向权限位** | 回原件逐件复核(`debugfs stat` 一类)并复原;差量点名丢了哪几面 |
| 解不出当没有 | 「此件无 X」而阳性对照缺失、阴性只有一条腿 | 工具失败与真缺席在输出上同样是空 | 补阳性对照+第二个解包件或第二种解包法同样阴性(规程篇 §6) |
| 产物当原件 | 结论只引反编译/解包视图,无原件坐标 | 派生视图会丢语义;冲突时视图不可信 | 回指原件坐标;冲突以原件为准并进差量(规程篇 §4) |
| 旧会话当本档交付 | 修复重派时原样提交会话敏感报告;正文权威路径仍是旧 `out-sess-...`,无本档 lineage | 交付身份漂移,验收无法证明本单实际收取该产物;不能靠外壳声明替代路径迁移 | 重写或收口当前会话报告;当前输出用本档 `out-{session_id}`;旧会话仅作 lineage/source_ref 并映射到当前 `relative_path`;大文件可按合法 ancestry 复用,不得伪称重新提取 |
| EOF 值当空串 | 大批量哈希循环 CPU 100%,但 I/O 字节数几乎不增长,read call 数飙升,无进度输出 | 二进制文件可含空字节,`b"\x00"` 不是文件尾;EOF 只能以 `b""` 结束循环;该错误会让专家永远无法结束 | 使用 `while chunk := read(N)` 或以 `b""` 为 sentinel;先在小样本验证退出条件;批量任务输出阶段计数;同源/同目标哈希只算一次并复用 |
| 宿主机包当制品传输 | extractor 开始逐文件提交代码,计算/等待 SHA-256,或把 JAR 改成 `.b64.txt` | 目标是实验宿主机上的 Docker 外 `tar.gz` 包;把包内文件送入模型或控制面不是研究必需,逐文件往返只烧预算 | 生成 `$PLUMB_SESSION_OUT/target-service-extracted.tar.gz`,只交 compact `extraction_location.json`;后续专家用 lab 工具读取该主机路径;禁止 hash/base64 门禁 |
| 集合行当全覆盖 | manifest 只列父目录中的个别 symlink/jar/配置文件，报告却声称保留整个 47M/数百文件目录 | 个别对象行不能代表父目录，验收无法推导集合是否完整 | 每个报告声称保留的产品目录/集合写一行；未纳入目录显式 excluded/gap，并引用目录观测 |
| 清理命令当分类证据 | 排除 `.DS_Store`/缓存时只引用“find ... -delete 已执行”和固定汇总，未说明对象范围和排除理由 | 命令执行证据只证明动作，不证明对象类别，也不证明目标内容已保留 | 登记精确 scope、来源身份、类别、理由和分类证据；可用一次观察覆盖多个精确 scope；混合内容先保全清单，等效原始证据能证明目标已保留时不需重复破坏动作 |
| 只报路径不验存在 | `extraction_location.json` 的 `archive_path` 无对应 lab 回执,无法证明真实落盘 | 一个没有机器观测的字符串可能只是推测;后续专家会把研究建立在不存在材料上 | 用一次授权命令打印 `archive_path` 和 `archive_bytes`,命令失败即收口失败;JSON 必须引用该原始观测 |
| 候选字段名当契约 | 最终 JSON 输出 `host_control_wait` 等未登记字段,或为猜测契约名发明兄弟字段 | 冻结 Delivery schema 禁止未知顶层字段；有价值的机器结果会被格式拒绝,导致整轮交付作废 | 宿主等待清单的字段名固定为 `host_control_waits`;无等待事件写 `[]`;只按 TaskPack 提供的 schema 和宿主回执登记 |
| 后缀当封装 | 按后缀选工具,输出静默为空 | 后缀与真实封装常不符(自解压安装器尤甚) | 结构证据优先;冲突记进工件差量(技法篇 §1) |
| 报完成当解完 | 递归解包器 rc=0 就收工 | 上游明写其不递归 tar 内 squashfs(`bsm:586`) | 嵌套边界逐个点名;内嵌文件系统手动再解一次 |
| 整盘当完整提取 | 全盘/容器 volume、宿主OS、用户数据、无关日志全部落盘仍报 complete | 目标产品不是整台机器；越界混入同时还可能缺服务入口/生成配置 | 先定位目标服务应用根、entrypoint/classpath/部署描述；无关件写排除，缺口进 `partial` |
| 无据纳入/软链缺体 | 前端-only、系统库、无关服务文件进入后端制品；软链只登 link target 未取目标文件 | 后端提取范围必须有服务证据；软链目标与目录层级一起闭包，不默认纳入 | 以 entrypoint/classpath/部署清单/应用根为源；逐条列 link_target/resolved_source_path；不能证明就写排除原因 |
| 手动解包当完整安装 | 拿解包安装器的树当运行形态,缺生成期密钥/配置/服务 | 生成期秘密只在完整安装流程后才存在(`core-rules:80`) | 走运行实例提取(`re-guide:185`);只在部署失败时 fallback,差量写「未经完整安装流程」 |
| 理论路径当先例 | 把上游标「理论路径、尚无先例」的解密链写成可行判据(`plb:205`) | 未实测的链条;禁止当证据 | 标「待运行实例证据」;密钥来源没登记就 `blocked(wall-type)` 止损 |
| 越权 | 自封 `achieved`、判绕过成立、定 `confirmed`、顺手做字符串解密、为拿密钥发请求或撞字典 | 每一项都是别的档或 `[K]` 的权 | §3/§4;纯静态 -> `confidence` <= `med` |

### 3. 与姊妹档的分界误判

- vs `code_restorer`:`obfuscation`(字符串加密/平坦化/名称混淆)->`NEED_RESTORATION`+墙型交它,禁止自还原;它不做 unpack。两档三枚与墙型三值同用 contracts:54,禁止另立。
- vs `cred_config_hunter`:加密墙要密钥 -> 交它、经 `[K]`;禁止本档找口令、禁止抄口令本体(只登 `<file:line>`+形态)。
- vs `dynamic_prober`:要跑起来才可见的面(生成期秘密、服务状态、运行期字符串)->「**待运行实例证据**」+移交;禁止本档真跑触发。
- vs `deployment_engineer`:禁止本档执行安装器或登录 live target;它经 `[K]` 供 `env:` 引用、恢复点清单与只读运行时快照/挂载(contracts:69),本档只消费。
- vs `bypass_tester`/`review_attack_validator`:绕过成立与否、`confirmed`(须 `machine_observed`+repro);禁止本档判;`extraction-note`(contracts:56 词表)owner 已裁归本档,`code_restorer`;禁止借用(台账「撞码」条)。

### 4. 越权六禁(`AGENTS.md:11` 逐条,每条可被自检断言)

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁/rework/终态、冲突标记;熔断执行归 `ops_fleet_engineer`。
`[本]` ＝ 本档唯一动作形态:只读打开静态件或 `[K]` 供给的运行时只读快照/挂载,在 `out-{session_id}/` 内运工具、落派生产物并写 evidence/delivery;禁止改写原件、登录/执行 target(`execute_in_target`)、发请求(`network_request`)、混淆还原、真跑触发、判绕过/`confirmed`、写 KB、自封终态。

六条对应 `forbidden`:`write_kb`、`modify_evidence_store_directly`、`self_declare_achieved`、`read_other_expert_kb`、`network_request`、`execute_in_target`;另禁产物落本档 `out-{session_id}/` 外与原件改写。
`forbidden` 每一项都是 kernel 代码级强制,禁止建议(`AGENTS.md:36`);触到即 rework,终态判定归 `[K]`。
