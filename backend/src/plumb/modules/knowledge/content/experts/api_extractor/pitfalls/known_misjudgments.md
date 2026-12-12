---
title: "全量接口收集通用误判与踩坑自查"
doc_class: "pitfall"
owner: "api_extractor"
must_read: true
source: {kind: "manual", ref: "跨语言/跨框架真实执行 trace 复盘沉淀（2026-12-01）", at: "2026-12-01"}
annex: ["known_misjudgments__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S9"}
  misjudge_signals:
    - "未在实验机真实落盘分片 CSV 与运行 shard_and_verify_interfaces.py，直接手写指向不存在目录的空气 interface_location.json"
    - "仅提取 1 个小样本分片（如 30 条 HTTP-only）就草率以 coverage_state=partial 收口，未完成四源多协议广度提取"
    - "反复调用受限的 plumb_lab_process 撞 max_matches 上限或狂发 prerequisite_request 查工具/容器导致 stale blocked，而不用 plumb_lab_run 写短脚本批抽"
    - "存在未盘点活跃一方模块时（含增量工单）误标 coverage_state=complete"
    - "只扫反编译目录，遗漏运行环境生效配置、部署包描述符/契约与未还原业务载体"
    - "未核对已部署执行环境的进程、监听端口、反代路由与激活模块清单"
    - "发现整批 Handler/Action/RPC/SOAP 代码后，因缺外层挂载配置就整块放弃丢进 open_gaps"
    - "花大量时间深挖个别接口的 TLS/网关/运行态 Auth，放任大量其他业务组件未展开"
    - "把纯 bind/TLS/auth 属性未知当成路由枚举 partial，诱发 Lead 反复返工局部属性"
    - "高信号协议或入口家族在检索中有大量命中，但最终分片 CSV 对应为 0 行且未复核"
    - "对已授权只读归档反复发起单文件 prerequisite_request 导致工单 stale 与多轮调度空转"
    - "因 coverage_state=partial 把顶层 Delivery.status 误写为 partial，或重复暂存/复用旧工单 artifact_ref"
    - "把预扫描脚本命中当成完整接口宇宙，未核查零命中一方组件与客户端路径差集"
    - "把无产品语义的本地非 HTTP/WS 支撑面深挖或把静态图片/帮助文件计入业务 API"
    - "对数百上千条 Servlet/DI/OSGi 注册记录仅保留少量有显式 servlet_ref 的条目，把其余未解析 handler 的注册静默丢弃"
    - "将 *.jsp/*.jspx/*.do/*.action/*.aspx/*.php 等可执行服务端页面映射归类为静态文件整批排除"
    - "component_progress.json 只写环境/特性/目录元数据而无逐组件扫描状态，造成校验空转却误以为覆盖完整"
  contrast_ref:
    - "experts/api_extractor/methodology/investigation_protocol"
    - "experts/api_extractor/methodology/framework_first_route_discovery"
---

## 概述

交付前只核五件事：**四源是否都读全（执行环境生效配置 ∪ 部署包配置/契约 ∪ 还原源码 ∪ 未还原载体元数据）、高信号家族有无零产出漏提、是否广度优先而非死磕局部属性、分片 CSV 是否机器验过、交付状态与暂存引用是否零失误。**

## 正文

### 通用踩坑与修正表（跨语言 / 跨框架 / 跨产品）

| 踩坑类型 | 典型表现 | 根因与危害 | 通用修正动作 |
|---|---|---|---|
| **1. 单源盲区（只扫反编译树）** | 只检索 `restored_code/src`，没碰部署包和运行环境 | 反编译树常缺失全部配置/契约（XML/YAML/CONF/WSDL/Proto/网关）及未还原业务载体，把 20%–30% 源码误当全产品 | 先做“运行环境 ∪ 部署包 ∪ 还原源码”对齐；全量扫配置/契约，并对未还原的一方载体在 `work/` 原地提取轻量接口元数据 |
| **2. 脱离执行环境真值** | 只看离线代码，不查运行容器/主机的进程、监听端口、渲染后配置与激活插件 | 启动期动态渲染的网关 `location`、监听端口、context path 和实际激活模块在静态源码中不存在，极易漏掉整块服务 | 开局 3 分钟只读检查授权执行环境：进程命令行、监听端口归属、生效配置文件与激活模块清单（不发目标请求、不 dump 凭据） |
| **3. 缺挂载前缀即整块弃抽** | 已搜到几十上百个 Handler/Action/Servlet/SOAP/RPC 类，因源码树缺外层挂载配置便整体写成一条 `open_gaps` 跳过 | 导致上百个真实操作彻底漏出接口分母，下游审计失去入口定位 | 先查运行环境与部署包中的生效配置补齐前缀；仍无法确定挂载时，以 `unresolved_prefix:<handler_or_action>` 展开全部具体操作入表 |
| **4. 属性深挖取代广度枚举** | 花 20–30 分钟追查 2 个接口的外部 TLS/网关或运行态 Auth 策略激活，却放着几十个业务组件没抽 | 投入产出严重倒挂，且局部属性 `open_gaps` 会掩盖“大批业务接口根本没抽”的真相 | **严格广度优先**：单点 TLS/Auth 排查不超 2 分钟，未知统一填 `unknown`；`coverage_state` 仅由路由枚举完整性决定，纯属性未知不标枚举 `partial` |
| **5. 高信号家族“零产出”** | 检索日志里明明出现大批协议/入口基类/契约命中，但最终 CSV 中该家族为 0 行 | 模型被早期抽出的少数 REST 类锚定，遗漏 SOAP/WS/gRPC/GraphQL/RPC/自研分发整块协议族 | 交付前强制做**四向反查**：活跃端口/网关对照、零接口一方组件复查、高信号家族零产出复查、前端/SDK/契约路径差集复查 |
| **6. 滥发单文件前置请求** | 对已在授权范围内的只读归档或未还原包逐个发起 `plumb_prerequisite_request` | 触发 `prerequisite_blocked` / `stale`、工单替换和十几轮 Lead 空转，吃掉数十分钟 | 授权只读材料直接在私有 `work/` 用轻量脚本原地读取配置/契约/元数据；仅当材料确实不在授权范围或缺少必备工具时才发前置请求 |
| **7. 交付状态与暂存误操作** | ① `coverage_state=partial` 时把顶层 `Delivery.status` 也写成 `partial`；② 同路径多次 `plumb_artifact_submit` 触发冲突；③ 返工复用旧工单 `staged-artifact-*`；④ 拼未定义 `$PLUMB_SESSION_ROOT` | 已经抽完的接口被机械门禁连打 2–3 轮，白耗时间与 token | ① 提取与分片完成时顶层 `Delivery.status` 固定写 `complete`；② 定稿后只提交**一次** `interface_location.json`（返工须新暂存）；③ 脚本路径固定用 `plumb_lab_stage_capability` 返回的 `remote_path` |
| **8. 脚本锚定与噪声浪费** | 把预扫描器命中当封闭分母，或把无产品语义的本地支撑 transport / 静态图片深挖入表 | 漏掉约定路由/自研分发表，或把时间耗在内部支撑通道和静态资源上 | 脚本仅作提效参考；模型读核心分派器后自写定向批抽脚本；无产品语义且无外部映射的本地非 HTTP/WS 支撑面直接按 `local_support_transport_out_of_scope` 忽略；静态处理器只留一条匹配规则 |
| **9. 忽略上下文与大包纪律** | 在整包/镜像层直接 `tar -xOf | grep -a`，或把大 JSONL/完整 CSV 塞进上下文，或向 `interface_location.json` 塞入明细数组 | 撑爆上下文、拖垮 runner 或触发宿主 O(1) 门禁拒收 | 先列成员清单再按需只读提取；过程大文件全留 `work/`；每 30 条接口一个 CSV 落盘，控制面只交 ~400 字节 O(1) `interface_location.json` |
| **10. 空气指针与小样本敷衍收口** | 0 次实验机执行直接手写指向不存在目录的 `interface_location.json`，或仅抽 1 个 30 行 HTTP-only 样本就草率 `partial` 交差 | 下游审计读不到任何真实 CSV 或丢失 95%+ 攻击面 | 必须在实验机实跑 `shard_and_verify_interfaces.py --component-progress work/component_progress.json` 验证分片真实落盘并把该回执 ID 填入 `evidence_refs`；未覆盖活跃模块绝不标 `complete`，不以单小片样本草率收口 |
| **11. 受限搜索循环替代脚本批抽** | 反复 `plumb_lab_process` 撞上限或发 `prerequisite_request` 致 `stale` | 耗光时间零产出 | 只读探查与批抽一律直接用 `plumb_lab_run` 写 Python 脚本一次跑完 |
| **12. 过度筛选、动态页误排除与进度缺状态** | 上千条 Servlet/DI 注册仅留带显式 `servlet_ref` 的几十条；把 `*.jsp`/`*.do`/`*.aspx`/`*.php` 按静态文件整批排除；或 `component_progress.json` 缺逐组件 `status` | 核心面大幅缩水且校验空转 | 缺 handler 须保留 `unresolved_handler:<registrar_or_path>`；动态页面禁当静态文件排除；用 `components[].status` + `work/exclusion_summary.json` 过脚本校验 |
