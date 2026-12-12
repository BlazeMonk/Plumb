---
title: "服务边界、载体族判别、运行时只读提取与逐族证伪"
doc_class: "technique"
owner: "extractor"
must_read: true
source: {kind: "manual", ref: "contracts:54,56,70,127 · catalog:122,159,171 · AGENTS.md:10,15-16,18,31,42 · re-guide:66-75,89-93,148,161,185,278,294,314 · bsm:585-587 · plb:205 · exec-env:115,123-125 · core-rules:80（逐字见规程篇 annex）", at: "2026-10-18"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S4"}
  prerequisites:
    - "载体件只读可达，原件哈希已按规程篇 §3 固定"
    - "工具清单由 `[K]` 装配（`AGENTS.md:42`）"
  falsify_by: "任一成立即本矩阵对该件不适用：① 族判不出（magic 与结构头都读不到）-> 只交结构观察＋`NEED_EXTRACTION`；② 所需工具不在 `[K]` 清单内 -> partial＋缺件类型；③ 墙型 `obfuscation` -> 归 `code_restorer`；④ 所需面只能运行期取 ->「待运行实例证据」移交 `dynamic_prober`。"
  failure_modes:
    - "按后缀选解包器；后缀与真实封装不符时静默出空目录，被当「里面没有」"
    - "递归解包在嵌套边界停下却报成功（上游 `FE-1` 步的历史踩坑）"
    - "把扁平 `cp` 出的提取物当权限或链接拓扑证据"
    - "熵判据不分尺度就写「加密」"
evidence_required:
  - "族判别依据（magic/结构头及后缀冲突）"
  - "工具选择理由＋换工具触发条件（规程篇 §2③，即 g1）"
  - "阳性对照结果＋0 命中作用域串"
  - "来源类型(static或 kernel 供给 runtime snapshot)与目标服务归属/排除证据"
  - "保真度面差量"
validity: {as_of: "2026-10-18", review_by: "2026-12-18", target_range: "可证归属目标 Web 服务后端的静态或 kernel 供给只读运行时快照/挂载；禁止整盘拖取、live target、真跑触面"}
---

## 概述

适用:先证明**载体件归属目标 Web 服务后端**,再判它属哪族、`[K]` 清单内落哪个工具、以及怎么证明这个落点对该件不成立。不适用:混淆还原(墙 `obfuscation`,`code_restorer`)、真跑触发(`dynamic_prober`)、判绕过(`bypass_tester`)、`confirmed`(`review_attack_validator`)、漏洞判定(`AGENTS.md:31`);工件合格线与登记口径的活形式在规程篇 §2/§5,本篇;禁止另立。

六节:服务根与双路来源/载体七族与工具落点/墙型处置投影/逐族证伪/保真度面复核/交接面。

## 下一跳

- [提取规程](../methodology/investigation_protocol.md) —— 工件五项合格线、七面定义、三枚标记与分母口径的正源。
- [已记录的提取误判](../pitfalls/known_misjudgments.md) —— 把「解不出来」写成「里面没有」之前先自查。
- [本库书架地图](../overview.md) —— 看已落地格子。
- [基座阅读协议](../common/discipline/reading_protocol.md) —— 读法与申报口径。

## 正文

### 1. 载体七族与工具落点(禁止认领 gate)

本档 gate=`g1`+`g2`+`g3`+`gz`。本篇是 **g3 路线来源**:完整后端覆盖证明与无关件排除。族名=语义名(**本档未自造字母数字码**)。判别**结构证据优先于后缀**;落点只在 `[K]` 清单内取。

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁/rework/终态、冲突标记;熔断执行归 `ops_fleet_engineer`。
`[本]` ＝ 本档唯一动作形态:只读打开静态件或 `[K]` 供给的运行时只读快照/挂载,在 `out-{session_id}/` 内运工具、落派生产物并写 evidence/delivery;禁止改写原件、登录/执行 target(`execute_in_target`)、发请求(`network_request`)、混淆还原、真跑触发、判绕过/`confirmed`、写 KB、自封终态。

**先定服务根,再选工具**:静态件=安装包/归档/镜像/源码包;runtime=`[K]` 供给的只读快照/容器层/挂载/镜像导出。用 entrypoint、classpath、部署清单或应用根证明归属;宿主 OS、用户数据、无关日志/服务、前端-only资源一律写排除。

**运行时优先,静态仅补缺**:runtime 可用先闭包 service/symlink/dependency;全闭且无 `gap` -> 不跑 static;runtime 不可得、链路断或仍有缺口 -> 对缺件 static 回填,禁止静态优先或双路重复。

| 载体族 | 判别依据 | 清单内落点 | 主要保真风险 |
|---|---|---|---|
| 归档容器 | 归档 magic+条目表 | 通用解包器;自解压安装器;禁止当普通归档(re-guide:185) | 层级、链接拓扑 |
| 磁盘与文件系统镜像 | 分区表+superblock | 按文件系统类型选工具;`debugfs` 族(exec-env:124) | **权限位**、属主、特殊节点 |
| 容器镜像 | 镜像清单+layer 归档 | 逐 layer 落盘,禁止先铺平再看 upper | 层级归属、whiteout |
| 固件与分区封装 | 区段表+内嵌文件系统头 | `binwalk -eM`+内嵌 squashfs 手动 `unsquashfs`(bsm:585-586) | 嵌套边界、压缩内层 |
| 托管程序集 | CLI/JVM 元数据头 | Java 生态工具为主(:148,161);JNI `.so` 才走 native 反编译器(:93);失败兜底 `javap -c`(:314) | 大小写折叠、输出目录 |
| native 可执行 | `ELF`/`Mach-O`/`PE` 头+架构端序 | 统一 native 反编译入口(:89,91);Go 件强制符号恢复工具(:278);单函数触发治 OOM(:294) | provider 覆盖(:66,75) |
| Web 资源包 | 打包清单+chunk 边界 | 结构化解析,禁止美化输出当源码 | 派生视图地位(规程篇 §4) |

### 2. 墙型三值 × 处置(活形式在规程篇 §5,这里是投影)

| 墙型 | 本档处置 | 停止与登记 |
|---|---|---|
| `packing` | 递归解包;每个嵌套边界点名 | 内层没开 -> partial+`NEED_EXTRACTION` |
| `encryption` | 只在**密钥来源已登记**时解 | `加密墙=blocked(wall-type) 止损`(contracts:70 逐字);禁止猜口令、禁止撞字典;密钥线索归 `cred_config_hunter`(规程篇 §5) |
| `obfuscation` | 禁止处置 | `NEED_RESTORATION`+墙型;其输入逐字=「提取后工件 + 混淆信号」(contracts:127) |

熵判据只登记**归属**:上游用 `entropy 7.5+` 判加密(`bsm:587`)-> 禁止自算阈值,只把熵读数**与所用尺度**(0–1 或 0–8)写进差量。加密固件的理论路径(bootloader 取密钥 → 对称解密 → 解包文件系统)上游明标**理论路径、尚无先例**(`plb:205`)-> 禁止写成可行判据,只作「密钥来源可登记项」的形态示例,并标「**待运行实例证据**」。

### 3. 逐族证伪(`falsify_by` 的落点)

证伪=证明**此落点对该件不成立**,禁止用「试了没结果」充数:

- 归档容器:条目表可读但内容 0 命中 -> 同命令先跑已知非空归档(阳性对照),出结果才算阴性(规程篇 §6)。
- 磁盘/文件系统镜像:superblock 可读但整树为空 -> 逐件 `debugfs stat` 复核,确认不是提取环节过滤掉了件。
- 容器镜像:铺平后找不到某文件 -> 逐 layer 复查,可能在上层被 whiteout 遮掉。
- 固件与分区封装:`binwalk -eM` 报完成 -> 禁止直接信;上游明写其不递归 tar 内 squashfs(`bsm:586`)-> 内嵌 squashfs 手动再解并记进差量。
- 托管程序集:反编译器失败 -> 兜底字节码视图(`re-guide:314`),禁止把「反编译失败」写成「无可分析内容」。
- native 可执行:架构/端序不在本机 provider 覆盖内 -> 登记 provider 缺口(`re-guide:66,75`),禁止用别的架构输出冒充。Web 资源包:还原输出只能当派生视图,证伪=回指原件坐标(规程篇 §4)。

### 4. 保真度面复核(七面活形式在规程篇 §3,这里只按族点名必查面)

- 磁盘/文件系统镜像、固件内嵌文件系统:权限位(**八进制原形**)+属主属组+特殊节点,逐件复核后才可用于权限结论;上游判例的报错串**完全不指向权限位**(`exec-env:123-125`)。
- 归档容器、托管程序集:链接拓扑+大小写折叠(转换器 `--caseinsensitivefs` 开关即此面,`re-guide:161`);输出目录一律指 `out-{session_id}/`,禁止指回原件树。
- 任意族的回传通道:编码与换行(CRLF/LF 差异会造假阴性,`exec-env:115`)。
- 生成期秘密:禁止靠手动解包得到——只在完整安装流程后存在(`core-rules:80`);缺件进差量,禁止值落库。

### 5. 工件的交接面

消费方只三个:`static`/`sca`/`arch`(contracts:70 原集合,禁止扩充)。交接一律 `ar:` 引用+三元(规程篇 §4),禁止转贴字节。

- 给 `code_restorer`:提取后工件+混淆信号;禁止顺手做字符串解密(那是它的活)。
- 给 `sca_analyst`:已打开到可枚举层的工件;外壳在内层未解 -> 它只能记 `NEED_EXTRACTION`,禁止让它猜组件清单。
- 给 `arch_analyst`:结构清单(组件、目录树、边界);禁止替它做组件分类。给 `dynamic_prober`:运行期才可见的面一律「**待运行实例证据**」移交,禁止本档真跑触发。
- 「无发现是合法结论但必须附**覆盖缺口**说明」:缺口跟着工件一起走,禁止只交成功件。
