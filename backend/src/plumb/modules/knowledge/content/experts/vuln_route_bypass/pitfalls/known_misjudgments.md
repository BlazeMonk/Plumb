---
title: "路由绕过通用误判与踩坑自查"
doc_class: "pitfall"
owner: "vuln_route_bypass"
must_read: true
source: {kind: "manual", ref: "跨语言路由绕过 trace 复盘沉淀（2026-12-08）", at: "2026-12-08"}
annex: ["known_misjudgments__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "in:[S10,S11]"}
  misjudge_signals:
    - "未跑 docs/scripts/route_surface_recon.py 就仅扫磁盘，漏掉 JAR/WAR/ZIP 归档内拦截器误报 0 洞"
    - "滥用 plumb_prerequisite_request 查常规配置/端口致 prereq stale 卡死，或写相对 work/ 造成远端 work/work/ 双重嵌套"
    - "未等上波子 Agent 全部 wait 完就派下波触发 max_children=5 容量报错，或单轴拆分致跨前缀掉缝隙/漏委派子上下文"
    - "反直觉误否 mf02/mf03、多点复用同一请求形态、或跳过 W3-QA 对抗复核与 staged 打包预检"
    - "远端直接传 --taskpack taskpack.json 报错、逐文件调 plumb_artifact_submit 违背批量提交、观测 ID 笔误或自封 achieved"
  contrast_ref:
    - "experts/vuln_route_bypass/methodology/investigation_protocol"
    - "experts/vuln_route_bypass/methodology/method_family_catalog"
    - "experts/vuln_route_bypass/techniques/middleware_uri_semantics"
---

## 概述

交付前核六事：**先用 `docs/scripts/route_surface_recon.py` 扫清磁盘与归档包（路径全用 `$PLUMB_SESSION_WORK/...`）、严守波次 `wait` 栅栏走完“Wave 1 三路建账 → Wave 2 五路按机理跨全上下文深审 → Wave 3 `W3-QA` 复核（最多 1 轮补派）”、杜绝 `mf02`/`mf03` 反直觉误否与单形态复用、对照 `docs/techniques/middleware_uri_semantics.md` 禁翻第三方容器源码、经 staged `package_static_audit.py` + `prepare_static_delivery.py --preflight`（传 `$PLUMB_SESSION_WORK/taskpack_anchor.json`）0 错通过、按 `plumb_artifact_submit_batch` 一次批量提交并交紧凑 `delivery/v3` JSON。**

## 正文

### 通用踩坑与修正表（跨语言 / 跨框架 / 跨产品）

| # | 踩坑类型 | 典型表现 | 根因与危害 | 通用修正动作 |
|---|---|---|---|---|
| **1** | **归档盲区（漏扫 JAR/WAR/ZIP 内部配置）** | 仅用 `plumb_lab_process`/`plumb_lab_read` 扫磁盘，看不到归档内 Filter/Spring/OSGi 配置，误报 0 洞 | 托管/插件平台把拦截器与白名单封装在归档内，漏扫即失明 | **Wave 0 必跑 `docs/scripts/route_surface_recon.py`**（同步索引接口、磁盘+归档配置、原始 URI 门卫与容器版本）；Web 应用抄出 0 过滤器必复查归档，未补齐禁进 Wave 2 |
| **2** | **工具误用与路径双嵌套（`work/work/`）** | 用 `plumb_prerequisite_request` 拆常规配置/查端口、`plumb_lab_process` 污染 `out/`，或在 `plumb_lab_run` 里写相对 `work/`（默认 `cwd` 已是 `$PLUMB_SESSION_WORK`） | 触发 `prereq stale -> blocked`、路径落成 `work/work/`、或远端用 `plumb_session_read` 读不到文件 | 常规探查全用 `plumb_lab_run`；远端暂存统一用绝对路径 **`$PLUMB_SESSION_WORK/...`**（用 `plumb_lab_run`/`plumb_lab_read` 读），本地知识/任务包用 `plumb_session_read`（带 `docs/` 前缀） |
| **3** | **单轴拆分失衡与波次栅栏违规** | 只按上下文拆致跨前缀掉缝隙，或未等 Wave 1 全部 `wait` 完就派 5 路 Wave 2 触发 `max_children=5` 容量超限 | 漏检管理子上下文/跨前缀绕过，或并发溢出 | **两波正交拆分 + 严格波次栅栏**：Wave 1 全部 `plumb_subagent_wait` 后再派 Wave 2（5 路），Wave 2 全部 `wait` 后再派 `W3-QA` |
| **4** | **预算过紧或翻第三方源码** | 深审强压 `<= 30` 调用草草收口，或耗 40+ 调用翻 Jetty/Tomcat/Nginx 第三方源码 | 预算过紧致漏检，翻第三方致超时 | Wave 1 `<= 45`、Wave 2 `<= 50`、W3-QA `<= 25`（总时长严控 `<= 90 min`）；容器只查版本对照 `docs/techniques/middleware_uri_semantics.md` |
| **5** | **反直觉误否 `mf02`（“前缀锚定”错觉）** | 见 `/pub/**`、`prefix/*` 便称“前缀锚定边界，追加 `..` 落前缀外”判 `refuted` | 因果说反：Access 读**未规范化原始 URI** 配前缀/通配免验时，前缀**后**追 `..`/`%2e%2e` 在原始视图下**仍命中放行**，派发规范化后落受保护路由 | 原始视图 + 前缀/通配免验 + 受保护路由 + 已确认容器身份即立项 `candidate`（`med`）；仅门前先规范化或容器拒点段才 `refuted` |
| **6** | **反直觉误否 `mf03`（“门不剥 `;`”错觉）** | 见过滤链不剥 `;` 参数便直接判 `mf03=refuted`，或只查单方向 | `mf03` 属**双向**视图分裂：① 门截断+派发保留；② **门保留参数+派发剥离参数**（受保护路径+参数+免验后缀） | 双向核查 `mf03`；严禁以“门卫不剥 `;`”否证，仅门前拒 `;`/`%3b` 或两侧剥离语义一致才 `refuted` |
| **7** | **单点早停或单形态复用多族** | 把同一条带 `;` 的 `candidate_request_shape` 反复贴给 `mf02`/`mf03`/`mf09`，跳过纯前缀通配与独立子上下文 | 制造假覆盖，漏不依赖 `;` 的纯前缀穿越与独立管理面 | **禁多点复用同一 `candidate_request_shape`**；纯前缀通配 `mf02`、双向 `mf03` 与各独立上下文门禁分别立项 |
| **8** | **共享父门禁漏查跨前缀跳板** | 审子路由只看局部拦截器，忘同一父门卫上其他公开/委派前缀可经相对段回穿父面受保护路由 | 跨前缀逃逸落入分工缝隙 | `W2-1` 专职以共享父门禁全量公开/委派前缀作跳板，覆盖跨前缀穿越 |
| **9** | **缺准出前对抗自检** | 汇总草稿后直接打包提交，未对照全量账本做独立质询 | 漏子上下文、反直觉误否或笔误 ID 直接带入交付 | 打包前**必派 `W3-QA`（`<= 25` 调用）**核对账本与草稿；有明确漏项且 `< 65 min` 执行最多 1 轮定点补派（`<= 2` 路） |
| **10** | **跳过 staged 脚本或远端错传本地 `taskpack.json`** | 手拼多文件，或在远端直接传 `--taskpack taskpack.json`（该文件只在本地 `session_dir`）导致报 file not found | 漏 `route_bypass_method_catalog`/错 `group` 或脚本退出码 2 | **禁手拼！** 将本地 `taskpack.json` 锚点写入 `$PLUMB_SESSION_WORK/taskpack_anchor.json`，用 `plumb_lab_stage_capability` 下发 `package_static_audit.py` + `prepare_static_delivery.py` + `static_audit_check.py` 跑 `--preflight` 0 错并核 `breadth.*` |
| **11** | **同域归一化 / 猜未挂载包** | 两路径在 Access 同属受保护域，或凭 `"likely"` 对磁盘未挂载可选包立项 | 触发 `scope_crossing` 拒收或产出假阳性 | 须同一请求无凭据跨界（变体过门 vs 直连被拒）；立项必证运行态已挂载 |
| **12** | **缺双平面补采或躺平移交** | 只看残缺源码不采配置，或将 `mf05/09/11/12` 推给他人 | 违 g9 自采义务，大面积 `unresolved` | 留 `unresolved` 前穷尽源码、配置与只读运行观测，登记 `source_inventory` |
| **13** | **观测 ID 笔误、逐个提交违背批量规范或重复暂存** | 手抄前导零 `host-observation-0484`、多文件逐个调 `plumb_artifact_submit` 或同路径重复暂存 | 触发不存在证据 ID 拒收或 `staging_path_conflict` | 核对引用 ID 无笔误；清 `$PLUMB_SESSION_OUT` 杂文件，已注册 `plumb_artifact_submit_batch` 时用 `artifact_batch_plan.json` 一次批量提交并交 `delivery/v3` |
| **14** | **越权发包或局部否证当 0 洞** | 静态发包、写 `confirmed=true`、未核全上下文宣称 0 洞或自封 `achieved` | 违职责隔离或掩盖盲区 | 只交静态推导与三态 `.burp`；0 命中须 12 族闭合+全上下文+阳性对照；`status="complete"` 禁自封 `achieved` |
