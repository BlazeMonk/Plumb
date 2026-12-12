---
title: "代码与命令执行通用误判与踩坑自查"
doc_class: "pitfall"
owner: "vuln_code_exec"
must_read: true
source: {kind: "manual", ref: "跨语言静态审计 trace 复盘沉淀（2026-12-01）", at: "2026-12-01"}
annex: ["known_misjudgments__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "in:[S10,S11]"}
  misjudge_signals:
    - "只扫残缺的还原源码目录，漏掉运行环境活跃模块中的核心脚本/命令执行入口，交出 18/18 unresolved"
    - "先花大量轮次手拼 17 列 CSV 与 reconciliation 报表，没剩时间追踪真实 source→sink 污点链"
    - "把登录态、admin 角色、CSRF 或内网 bind 当作代码执行候选的 refuted/not_applicable 理由"
    - "未用 package_static_audit.py 一键打包，手工序列化导致 baseline anchor 错配、计数漂移或输出非法 JSON"
    - "只凭扩展名或字面串判断模板/表达式引擎，缺失引擎版本、方言与净化器三证据"
    - "stateful 候选只交单条空 GET，或 request.burp 缺失 controlled_inputs 声明的定位字段"
    - "未发动态验证却自封 confirmed/achieved，或把静态分析拖到超时仍无结构化交付"
    - "命中首个候选后早停吞掉同类其他一方调用点，或仅凭三方库源码判表达式/模板/脚本为 not_applicable"
    - "18 个语义单元大面积复制同一 row_locator 与同一组 evidence_refs 刷表，或把 class_state 错填为 condition_blocked/null"
  contrast_ref:
    - "experts/vuln_code_exec/methodology/investigation_protocol"
    - "experts/vuln_code_exec/methodology/semantic_sink_coverage"
---

## 概述

交付前必核：**是否通过 `code_exec_recon.py` 分离一方/三方并全量穷尽调用点（禁早停、禁拿三方库判负、禁 18 行刷表）、绝不拿认证筛候选、`class_state` 严守 6 枚举、`package_static_audit.py` 打包 + `--preflight-out` 0 错。**

## 正文

### 通用踩坑与修正表（跨语言 / 跨框架 / 跨产品）

| 踩坑类型 | 典型表现 | 根因与危害 | 通用修正动作 |
|---|---|---|---|
| **1. 只扫残缺还原目录** | 仅在 `restored_code/src` 里 grep，漏掉运行态活跃模块与配置 | 大体积产品高危入口常在未还原包或配置中，导致 `0 candidate` | Wave 0 跑 `code_exec_recon.py` 对齐接口分片+源码+提取目录；命中未还原活跃模块时在 `$W/` 靶向拆解 |
| **2. 命中首点早停吞同类** | 在某单元（如脚本/表达式/命令）找到 1 个入口即收工，不再查同类的持久化/工作流/REST 调用点 | 丢掉高危异步或未受外层 Filter 覆盖的执行路径 | 按 `W1-1` 一方调用点台账逐一清点，Wave 2 5 路正交穷尽，同单元多个独立入口**全部独立拆点**挂入 `point_ids` |
| **3. 仅看三方库误判 `not_applicable`** | 在依赖包里看到表达式/模板/脚本引擎类，未在第一方代码搜 Builder/Evaluator 调用方就写“无 HTTP 入口” | 漏掉第一方封装在 REST/RPC/后台任务里的真实求值链 | 依赖在位时必查 `recon/clusters_index.json` 的 `first_party` 命中及所有包装器调用方，逐一实证后才可下负结论 |
| **4. 18 行刷表与 `class_state` 枚举越界** | 18 行复制同一 `row_locator`/同一组 `evidence_refs`，或填 `condition_blocked`/`null` 等非法 `class_state` | 浅层漏报或触发 `expert.class_state_domain` 直接 `partial` 返工 | 每行引用本簇独立清点证据；`class_state` 只用 6 合法值（`not_applicable` 固定配 `other`），打包后必跑 `--preflight-out` 0 错 |
| **5. 拿权限门槛否决候选** | `class_reason` 写“requires auth / admin only / CSRF”并标 `refuted` | 抹掉可与下游路由/越权串联的高危 RCE | 外部可控输入可达执行原语即保留 `candidate`，认证/角色/CSRF/内网 bind 一律记 `auth_precondition`/`blocking_controls` |
| **6. 引擎归属缺三证据** | 仅凭后缀猜脚本/模板/表达式引擎，缺版本、方言或拦截器落点 | 漏查沙箱逃生口并触发 `g6` 门禁打回 | `script_eval`/`template_injection`/`expression_eval` 必齐 `execution_identity`（依赖/SPI 版本、方言、拦截器落点） |
| **7. 伪造或残缺验证请求** | `request.burp` 缺 `controlled_inputs` 定位字段、`stateful` 仅 1 条请求或 `trigger.md` 留 `TBD` | 下游无法重放且触发 L0 拦截 | 必填定位字段须原样出现在对应 HTTP 区域；`stateful` 必配 `request_01.burp`+`request_02.burp` |
| **8. 手拼多文件/跨工单错引/越界自封** | 手写 CSV/JSON、复用旧工单 `host-observation-*`、对大包发 `archive_extract` 或静态自封 `achieved` | 连环返工或触发 `prerequisite_blocked` | 统一用 `package_static_audit.py` + `--preflight-out`；只引本工单观测；静态固定 `confirmed=false`、顶层 `status="complete"` |
| **9. 单文件台账膨胀或强制截断丢点** | 把 5 簇上千行全塞进数 MB 单文件致超时，或强行把总表截断到 30 KB 导致抽样漏掉关键调用点，或往 `out/` 写几十 MB 中间 `.jsonl` | 巨表拖垮单轮时长，强制截断则漏掉高危候选 | **按簇分片零截断**：Wave 0 输出 5 份去重分簇清单 `recon/cluster_w2_1..5.json`，Wave 1 分片写 `w1_sink_w2_1..5.md`，Wave 2 各读本簇分片，严禁写 `$PLUMB_SESSION_OUT/` 中间文件 |
