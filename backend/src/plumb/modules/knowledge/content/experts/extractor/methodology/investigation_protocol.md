---
title: "提取规程：原件固定、产物派生地位与墙登记"
doc_class: "methodology"
owner: "extractor"
must_read: true
source: {kind: "retro", ref: "逐字原件见 annex · contracts:53-56,70 · catalog:42,122,159,171 · AGENTS.md:10-11,18,30-31,43 · exec-env:115,123-125 · re-guide:93,167-185 · core-rules:80（路径基准见 annex）", at: "2026-10-18"}
annex: ["investigation_protocol__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S4"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
    - {kind: "stage", match: "eq:S11"}
  prerequisites:
    - "静态制品或 kernel 供给的 `env:` 只读快照/挂载可达；目标服务归属线索可读；`target_ref` 任务内不可变"
    - "unpack/decompiler/mount 工具清单由 `[K]` 装配"
    - "`delivery.artifact_dir` 解析为本档 `out-{session_id}/`"
  stop_conditions:
    - "加密墙无密钥来源 -> blocked(wall-type) 止损（contracts:70）"
    - "外壳在、内层未解出 -> partial + `NEED_EXTRACTION`"
    - "墙 `obfuscation` -> 禁止自还原，登记 `NEED_RESTORATION`＋墙类型"
    - "缺二次复验手段 -> `NEED_SECOND_MEANS`；分母有未走项 -> partial＋覆盖缺口"
    - "预算触顶 -> partial + `stop_reason` 六值"
  neighbor_boundary: "code_restorer=混淆还原(墙 obfuscation) | dynamic_prober=真跑触发 | bypass_tester=判绕过 | review_attack_validator=confirmed | sca_analyst/arch_analyst/static 各档=消费 ar: 与失败解释 | deployment_engineer=供 env: 与只读运行时快照/挂载 | kernel=派单与终态 | 禁止本档=解包与提取(墙 packing/encryption)"
---

## 概述

适用:本档(`extractor`,类 A 建构者,`S4`)做**目标 Web 服务后端代码/制品的完整提取与逆向**——脱壳、解密文件系统、拆包、格式转换,墙类型 `packing`/`encryption`。不适用:混淆代码还原与可读化(墙 `obfuscation`,归 `code_restorer`)、真跑触发(`dynamic_prober`)、判绕过(`bypass_tester`)、`confirmed`(`review_attack_validator`)、漏洞判定(`AGENTS.md:31`)。
七节:执行方/工件合格线/提取前固定/落盘与派生地位/墙与三枚标记/分母与 0 命中/status 选择器。逐字原件见 annex(按段名取)。

## 下一跳

- [技法适用矩阵](../techniques/applicability_matrix.md) —— 按载体族选解包器、证伪某招、复核保真度面时。
- [已记录的提取误判](../pitfalls/known_misjudgments.md) —— 落笔前自查,被指「毁证当原状」「解不出当没有」时。
- [本库书架地图](../overview.md) —— 看已落地格子。
- [基座阅读协议](../common/discipline/reading_protocol.md) —— 读法与申报口径。

## 正文

### 1. 执行方与边界(两行 marker)

`[K]` ＝ kernel/wrapper 才有权:派单与输入装配、门禁/rework/终态、冲突标记;熔断执行归 `ops_fleet_engineer`。
`[本]` ＝ 本档唯一动作形态:只读打开静态件或 `[K]` 供给的运行时只读快照/挂载,在 `out-{session_id}/` 内运工具、落派生产物并写 evidence/delivery;禁止改写原件、登录/执行 target(`execute_in_target`)、发请求(`network_request`)、混淆还原、真跑触发、判绕过/`confirmed`、写 KB、自封终态。

**来源与范围**:分母=目标 Web 服务后端代码/制品清单。纳入须靠 entrypoint/classpath/部署描述/应用根/服务包/运行期生成配置/依赖制品证明归属；宿主 OS、用户数据、无关日志/服务、IDE/SCM 元数据、前端-only资源一律排除；归属不明默认排除并登记原因。

`toolbox_allow: ["*"]` 且 `sandbox: "read-write"`:宿主命令没有本专家级 allowlist 或 read-only 上界,按 TaskPack/工单目标执行并保留真实回执;本 Session 的 `out/work/tmp` 可写。工具或运行时缺失不属于 static 结论,登记为缺件或转用可用等价工具,unless目标必须依赖该项。

### 2. 一条 `ar:` 工件的合格线(g1;活形式)

一条 `ar:` 五项齐:①来源类型/快照引用+源坐标;②`out-{session_id}/`产物相对路径与 `archive_bytes`/文档规模用途;③工具与选择理由(**g1**);④七面差量;⑤消费方 `static`/`sca`/`arch`。本次交付不计算 SHA-256,不得用哈希缺失作返工理由。
范围清单同交:纳入/排除件+归属依据+覆盖缺口。产出走 `ar:`;确需 finding 只用 `contracts:56` 词表,最近值 `extraction-note`,禁止自造 kind 或借用。

### 3. 提取前固定:范围与保真度面七面(不计算哈希)

先固定目标范围、来源坐标与七面读数,**再**提取,顺序不可倒。任何摘要、manifest 或报告都不要求 SHA-256;不得为了哈希开展第二次全树遍历。七面缺一面就在交付里点名,禁止默认无损:① 权限位(setuid/setgid 记**八进制原形**)② 属主属组 ③ 时间戳 ④ 硬/软链接拓扑 ⑤ 设备与特殊节点 ⑥ 编码与换行 ⑦ 生成期秘密(禁止抄本体,只登 `<file:line>`+形态)。面映射见 annex。
判例:`rdump` 提出的 rootfs 丢 setuid 位,`04754` 落地成 `0754`,报错串完全不指向权限位(annex 同段)-> 提取物上做权限研究,先复核权限位与属主,再谈代码。

### 4. 交付包与派生地位

**交付包**:`extraction_location.json` 一个轻量指针制品;完整目标代码/配置/制品收敛为一个 `tar.gz` 并落盘于实验宿主机 `$PLUMB_SESSION_OUT/`,不由模型重读、不逐文件提交、不跨控制面传输。全局路径与 CSV 规则见基座,本节只定档内结构。

**索引不是虚假完成**: `extraction_location.json` 中的 `archive_path` 必须指向实验宿主机上真实存在的 Docker 外 `tar.gz` 文件。提取命令需要证明该文件存在且字节数大于 0;缺件登记 `partial/gap`。这个包不需要且不应该变成 Plumb artifact 或模型输入。

`source_ref`＝静态包/容器/运行时快照身份;`source_path` 在报告中说明归属源头。`extraction_manifest.csv` 是 compact scope 表,不是逐文件 hash 清单,表头固定:`entry_id,scope_type,scope_path,row_state,reason,ownership_basis,evidence_ref`。
**多目录/软链/依赖闭包**:软链行必给 `link_target` 与 `resolved_source_path`;目标实体在本源内另起一行,目标不在同源则记 `gap`/`excluded`,不得越界。服务后端依赖与生成件随 `backend/` 原层级统一提取,逐条给 `ownership_basis`,无关系统组件排除。
**运行时优先/静态补缺**:`runtime_snapshot` 先闭包服务/软链/依赖;`row_state` 全 included/excluded 且无 `gap` 则不再跑 static;runtime 缺失、闭包失败或权限不可得才对缺件 static 回填并给 `blocked`/`partial`。

**继承/重派时的身份迁移**:重派或验收返工时可复用同一合同链下已完成的宿主机材料,不得为刷新身份重做打包。应先读取真实宿主回执，再写 `archive_path` 与 `archive_bytes`：`archive_path` 必须指向实际字节的现位置；`archive_receipt_ref` 引用证明该路径与字节数的原始回执并列入 `evidence_refs`；`producer_session_id` 为实际产出/映射该包的会话，不要求等于当前交付会话。选择继续引用历史路径时，`reuse_of_delivery_id` 必须填写真实 accepted delivery，禁止把未 accepted 的旧交付当已验收，也禁止 0 字符串猜测或直接替换 `sess-*`。报告、manifest、位置文件三者的当前交付身份保持一致;旧会话只可出现在明确 lineage/source_ref 或历史证据引用中。

**manifest 分母完整性**:报告中声称保留的产品目录、资源集合和特殊拓扑都要在 manifest 中形成显式 included/excluded/gap 行。父目录必须有自己的集合行；个别 symlink、个别 jar 或个别配置文件的行只代表这些对象，不能扩大解释为整个父目录。排除 `.DS_Store`、缓存、日志或临时件时，必须登记精确 scope、来源身份、组件类别、排除理由和支持分类的原始证据；不得把删除命令回执或聚合计数单独当作分类证明。一次观察可以覆盖多个精确 scope，各行应能定位到其中的对象和依据；对可能混合目标内容或包含运行期唯一制品的范围，删除前保全成员清单/快照。来源快照、包内成员清单、运行时加载映射等等效原始证据能证明目标内容已保留时，不再要求重复执行破坏性动作补造过程回执；当前补采证据必须交代观察时间、来源版本和与提取对象的对应关系。仅索引或证据引用存在缺口而未发现内容遗漏时，更新轻量报告/manifest 并保持归档绑定；只有确认归档缺失必要内容、来源错误或损坏时才重打包。

**遍历与输出效率**:本次交付不为代码/制品包计算逐文件 SHA-256。如需统计 entry count,只在打包流程里一次完成;`find` 全量清单必须写入宿主机文件或重定向,不进入命令 stdout。命令只向模型返回 `archive_path`、`archive_bytes` 等短摘要,避免大输出阻塞 receipt。

**无哈希约束**: `extractor` 的目标服务材料包不需要 SHA-256;`plumb_artifact_submit` 的轻量指针文件只需 `content` 模式。archive 交验以 `archive_path` 与 `archive_bytes` 为准。

**宿主机 tar.gz 交付规约（目标路径）**:

1. 用已授权现场证据定位目标容器、entrypoint、应用根、配置/部署描述、运行时制品和依赖挂载。不要导出整个容器 rootfs;宿主 OS、无关服务、用户数据、日志和缓存应排除。范围不确定的条目写入 `extraction_manifest.csv` 的 `gap/excluded`。
2. 在实验宿主机 `$PLUMB_SESSION_OUT/` 下建立唯一目标包路径,例如 `target-service-extracted.tar.gz`。若容器有 `tar`/`gzip`,优先用一次本地流式写入,避免拆树:
```
ARCHIVE="$PLUMB_SESSION_OUT/target-service-extracted.tar.gz"
docker exec "$CID" sh -c 'cd "$APP_ROOT" && tar -czf - .' > "$ARCHIVE"
```
   - 这是本地 pipe/disk I/O,不是跨机网络;只把摘要回传给 Plumb。大包可用 `gzip -1` 调低 CPU 占用。
   - 容器缺工具时可 `docker cp` 目标目录到宿主机 staging,再在宿主机执行 `tar -czf`;这仍是同一台机器的本地 disk/socket 操作。
   - 若超过目标时限,收口 `partial`,保留已完成范围;不要为了提升压缩率反而耗时更久。
3. 打包命令只向模型输出以下短摘要,不打印包内清单:

```sh
ARCHIVE="$PLUMB_SESSION_OUT/target-service-extracted.tar.gz"
BYTES="$(stat -c %s "$ARCHIVE")"
printf 'archive_path=%s\narchive_bytes=%s\n' "$ARCHIVE" "$BYTES"
```

   `archive_path` 必须是绝对宿主机路径,不是容器路径;`archive_bytes > 0` 证明文件存在。无需 SHA-256。
4. 生成 `extraction_location.json` 并作为 inline artifact 提交,最小形状如下;不写 hash、不写包内容:

```json
{
  "version": 1,
  "kind": "host_archive",
  "archive_path": "/home/product/<task>/sessions/<session>/out/target-service-extracted.tar.gz",
  "archive_bytes": 2684354560,
  "source_ref": "docker:<container-id>",
  "evidence_refs": ["<真实宿主回执ID>"],
  "archive_receipt_ref": "<真实宿主回执ID>",
  "producer_session_id": "<实际产出/映射包的会话ID>"
}
```

   继续引用历史包另加 `"reuse_of_delivery_id":"<真实 accepted delivery ID>"`。不要为当前会话名重打包；不要把当前会话 ID 写成 producer 除非当前会话确实产出/映射了该路径。

   可选 `entry_count` 只在打包工具低成本返回时填写;缺失不视为失败。
5. 只提交 `extraction_location.json` 一个轻量指针制品,并使用 `plumb_artifact_submit` inline `content`。不要调用 `plumb_artifact_submit_batch`,不要使用 file-backed `source`,也不要把 `target-service-extracted.tar.gz` 登记进 `artifact_refs` / `exit_gate_coverage.artifact_paths`。
6. 后续专家依赖 extractor 时,Lead 应请求 `extraction_location.json`;消费专家读取 `archive_path`,再在同一实验宿主机用授权 lab 工具读包、选择性解包或一次性解包分析。禁止把包复制到无关会话或本地模型上下文。
7. `docker cp` 是本机 Docker API/socket 加本地磁盘 I/O,不是跨机网络传输。目标是从定位范围到宿主机包完成的总时长不超过 5 分钟;瓶颈预期是 gzip CPU 与本地磁盘吞吐,而不是网络。

### 5. 墙类型三值与三枚标记

墙型三值 `packing｜encryption｜obfuscation`(contracts:54,禁止自造第四值、禁止互替):本档处置前两个;`obfuscation` 归 `code_restorer`(catalog:159/:171 的分界逐字见 annex)。
三枚(contracts:54;禁止自造 token、禁止互替或合并;派单归 `[K]`):`NEED_RESTORATION`=墙未拆、须带墙类型|`NEED_EXTRACTION`=外壳在、内层未解出|`NEED_SECOND_MEANS`=已引反编译产物作证据但缺二次复验手段。登记时机:撞 `obfuscation`;内层归档/加密分区/自解压第二级没开;结论只靠一个反编译器、无第二视图或原件字节对照——依次对应三枚。
`加密墙=blocked(wall-type) 止损`(contracts:70 逐字):无密钥来源就停并写墙型;禁止猜口令、禁止撞字典、禁止为拿密钥发请求(密钥线索归 `cred_config_hunter`,经 `[K]` 交接)。

### 6. 覆盖分母与 0 命中三要件

**分母**=目标服务后端代码/制品清单,由 entrypoint/classpath/部署描述/应用根与产品 inventory 推出。禁止假设充数、单件外推产品线、悄悄减项。
**0 命中三要件**:作用域写死「本资产无」;阳性对照成功;第二解包件或第二次解包法同样阴性。禁止把「解不出」写成「无」。
运行期才可见的面一律「**待运行实例证据」+移交 `dynamic_prober`;无发现必须附**覆盖缺口**说明。

### 7. `status` 与 `stop_reason` 选择器

`Delivery.status` 五值 `achieved｜partial｜blocked｜refuted｜skipped`(contracts:54;禁止母本状态词 `BLOCKED:*`/`DONE_NO_RCE` 当 status):加密墙或材料不可得 -> `blocked`+缺件类型;内层没解出或分母有未走项 -> `partial`+覆盖缺口;仅无发现而分母逐件有结论(含合法 0 命中)-> 可 `achieved`。禁止自封 `achieved`,终态归 `[K]`。
预算触顶 -> `partial`+`stop_reason` 六值 `budget_exhausted｜frontier_stalled｜evidence_unavailable｜out_of_task_scope｜operator_halt｜rework_superseded`(注意:与事件码 `BUDGET_EXHAUSTED` 同名不同域)。`gz` 逐条自检活形式在踩坑篇 §1。
