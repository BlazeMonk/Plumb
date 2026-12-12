---
title: "硬编码凭据交付前误判自查"
doc_class: "pitfall"
owner: "cred_config_hunter"
must_read: true
source: {kind: "retro", ref: "历史判例见 annex · 本项目 expert_io_contracts.md §4.1/cred_config_hunter · expert_module_catalog.md §3.1/cred-config-hunter", at: "2026-10-22"}
annex: ["known_misjudgments__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S8"}
  misjudge_signals:
    - "CSV 只有 password，缺 username、token、证书、密钥库、连接串、业务凭据或用户名"
    - "只做密码/token 键名正向扫描，未从连接、认证、签名/加密、云 SDK、证书装载等消费调用反查参数来源"
    - "值缺失、脱敏、截断、被替换成占位符或另行启用"
    - "credential_kind 仅写 secret，未区分硬编码类型"
    - "账号与口令、证书与私钥、keystore 与密码未绑定"
    - "二进制、密库、systemd、初始化 SQL、镜像层、残留文件或 runtime 快照未入分母"
    - "deploy/compose/研究自建凭据混进产品清单"
    - "注释模板、空值、角色名、权限常量直接当 secret"
    - "string/grep 阴性当无硬编码，缺阳性对照或作用域"
    - "没有 scan_index.csv 或成员级候选清单，直接对本包/归档做 getnames+逐成员全量读取"
    - "只报位置不留原值，或记录我方 lab 凭据"
    - "出现可绕过、可利用、可登录、severity 之类越权结论"
  contrast_ref:
    - "experts/cred_config_hunter/methodology/investigation_protocol"
    - "experts/cred_config_hunter/techniques/applicability_matrix"
    - "common/discipline/evidence_externalization"
    - "extractor"
    - "dynamic_prober"
    - "auth_auditor"
    - "bypass_tester"
    - "review_attack_validator"
---

## 概述

交付前逐行自查。任何漏项先补证；补不了就登记缺口，不能用“差不多”或“没有password key”替代。

## 下一跳

- [清单规程](../methodology/investigation_protocol.md)：分母、表头与报告结构。
- [取证矩阵](../techniques/applicability_matrix.md)：八类载体、类型判断与移交规则。
- [书架地图](../overview.md)：本库结构。
- [证据外置纪律](../common/discipline/evidence_externalization.md)：目标/lab 凭据处理边界。

## 正文

`[K]` ＝ kernel/wrapper：派单、输入装配、门禁判定、终态与冲突标记。
`[本]` ＝ cred_config_hunter：只读解析与登记；不执行目标、不解包、不联网、不写知识库、不自记终态。

| 误判 | 识别信号 | 修复要求 |
|---|---|---|
| 凭据清单漏类型或主体 | 没有 username、账号对、业务/默认帐号、token、证书、keystore、连接串、license、云凭据等类型计数；只扫 password/token 键名，未反查消费调用参数源 | 重算六域分母，并从连接、认证、签名/加密、队列、缓存、云 SDK、license 校验、证书装载与包管理调用回溯赋值点；所有具名/公共/成对材料均入 CSV，`credential_kind` 精确到枚举 |
| 值失完整 | `credential_value` 为空白、星号、`<redacted>`、截断、或写入 `excluded_lab_or_host_secret` 用作目标凭据 | 目标 secret 按原值/可逆编码；目标用户名也不得脱敏；仅我方 lab/宿主/研究自建值可被过滤 |
| 类型不明 | `hardcoded_type` 或 `origin_state` 缺失、全部用 unknown，或把 config 常量当 factory | 追生成点、多实例或替换脚本；不能定则为 `factory_constant`，不能作 `runtime_generated`，否则写 unknown 原因 |
| 初始口令与后门混为一谈 | 把受“首次登录强制改密”约束的文档化初始管理员口令与隐藏后门/不可轮换签名密钥混列，误导下游拼假 `unauth_rce` | 在 `notes` 与报告摘要明确区分 `rotatable_initial_credential`（正常首登改密即失效）与持久不可轮换秘密/未文档化后门 |
| 账号/密钥关系断裂 | `username`、`password`、私钥、公钥、证书、keystore、别名、连接串散落但未绑定 | 用 `related_entry_id` 成对绑定；`subject` 记录用户、host、tenant、CN、服务名或用途 |
| 二进制层零结论 | `strings` 阴性或技术语为 0，密库/证书/镜像/包 DB 未清点 | 登记 `NEED_EXTRACTION` 或 `NEED_RESTORATION`；按矩阵查资源/符号/PEM/密库/包记录；不得把调查缺深写成零命中 |
| 外部/研究凭据混入 | docker-compose 未随包、部署环境字段、README 用 `simple-password`、"labtoken"、"psql" 默认账号或 Postgres 临时值 | 判 `deployment_injected`、`research_created` 或 `host_or_lab_unrelated`；目标件、包内 hash 才还原值，研究/lab 原值不落盘 |
| 占位符/空值误判 | `${url}`、`########`、`###PASSWORD###`、空字符串、角色名、key 名、权限常量被记为 secret | 保留候选行，填 `template_placeholder` 或 `empty_or_unset`；notes 写真实来源证据，而不是粗略剔除 |
| runtime/manufact 装配混淆 | `enabled` 没有调用点/unit/config 证据；只用位置推断 | `load_state` 逐级记录 `declared -> packaged -> referenced -> enabled`；配置调用点或生成点不明写 `undetermined` + 缺口 |
| 负结论无对照 | 无分母、阳性对照、未覆盖差集或作用域 | 每类载体写枚举数/扫描数/未读原因；同批提取至少一种候选/可恢复构造作为阳性对照；只写“本资产内无” |
| 越权结论 | 产品存在 secret 直接写“可登录”“可绕过”“高危” | 本档只写 identity/type/value/location/origin/consumer；流程、绕过、validation、评级、利用和修复动作归对应专家 |
| 关键词驱动重复解压 | 对每个关键词运行一次 `zipgrep`，导致同一 JAR 被重复解压 10 次以上并长期占用 lab 资源 | 用 Python `zipfile` 对每个 JAR/page 只读一次，合并正则并落 `scan_index.csv`；超过 5 分钟的阶段分片或 partial |
| 无索引整包全量读取 | 在没有 `work/scan_index.csv` 或成员级候选清单时打开大 `.tar.gz/.zip/.jar`，用 `getnames()` 后对全部 member 逐项 `extractfile(...).read()`；命令无阶段产物、无耗时与下一阶段计划 | 立即停止该 lab 阶段；回到 accepted `extraction_manifest.csv`/material index，先建候选清单并只精确读取选定 member；该误判自身写入 `open_items`，不作为继续持锁扫描的理由 |
| 核心缺件阶段误交空壳研究结果 | 核心目标载体完全不可得（无法展开有效清点），却强行拼凑 `partial + findings + artifact_refs` 外送 | 仅核心载体完全不可得时才交 `blocked` 空产物并写精确缺件；若可读载体已完成系统清点而仅存在个别加密层/运行时待确认缺口，应完整暂存两份产物并登记 `state=gap`/`open_items`，顶层 `Delivery.status="complete"` |
| Delivery 字段漂移 | 顶层键、表头或 `artifact_refs` 与当前 TaskPack 不一致；用 `artifact_regs`、旧会话 ID 或目录指针代替 staging 记录 | 交付前逐字复核 current Contract；生成产物后用本轮 `plumb_artifact_submit` 回执进行 mapping，不用自我描述替代 |
