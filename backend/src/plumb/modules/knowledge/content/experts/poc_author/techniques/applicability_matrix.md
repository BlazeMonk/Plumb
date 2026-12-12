---
title: "RCE 链固化路径矩阵"
doc_class: "technique"
owner: "poc_author"
must_read: true
source: {kind: "manual", ref: "operator 2026-10-26", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:poc_author"}
  prerequisites:
    - "上游已验 RCE 链与运行证据齐备"
    - "授权 lab 可跑脚本，且恢复点可用"
    - "脚本无需新增任务外目标或第三类入参"
  falsify_by: "任一跳只能手工完成、结果无法回读、3 次重跑不一致、需要入参之外状态或无法证明后端执行，即该链不入 poc/"
  failure_modes:
    - "把请求成功、回显或前端提示包装成 RCE"
    - "把认证后链误标为未认证链"
    - "需要额外 token、cookie 或配置文件"
    - "脚本内部新增手工步骤或未知前置"
    - "同一脚本混装多个链或多类身份"
    - "依赖一次性安装态或人工改库"
evidence_required:
  - "上游链 ID 与 verified 引用"
  - "脚本内部步骤与上游 hop 一致"
  - "RCE 判定 marker 及其回读通道"
  - "command 执行结果与 3/3 evidence"
validity: {as_of: "2026-10-26", review_by: "2027-04-26"}
---

## 正文

### 1. 固化顺序

对每条已验 RCE 链依次确认：初始身份是 `unauth_rce` 还是 `auth_rce`；命令 sink 与上游链一致；`command` 如何落到目标后端；结果从哪个服务端可见通道回读；固定入参是否能完成全部前置；相同运行态是否可重复。任何一项不成立则不入 `poc/`，只登记缺口。

### 2. 固化路径矩阵

| 链形态 | 必要输入证据 | 固化方式 | 成功与失败判定 |
|---|---|---|---|
| 直接未认证执行 | 匿名入口、已验 source→sink、稳定回读 | 一次性请求或一次状态处理；脚本自动探测入口与执行结果 | command 输出或目标侧 marker；状态码、前端提示、本地 echo 不算 |
| 认证后执行 | auth_rce_expert 闭环、登录路径、会话有效期 | `poc.py` 入参带 username/password，脚本先登录，再复用已验 RCE 跳 | 登录成功且后端执行 command；只证明登录或原始漏洞不算 |
| 身份收割后执行 | unauth harvester 的服务端接受证据 + auth RCE 链 | 上游链必须完整；脚本自动完成身份收割、存储、登录或带外登录，再执行 command | 接受身份 + command 执行；本地拼接 token 或只自证身份不算 |
| 二次跳或上传路径 | 每跳已验、会话或文件标识稳定 | 脚本固定顺序执行上传、引用和触发，保留中间文件供代码复用 | 最终 sink 输出 command 结果；中间跳成功不算 |
| 带外或异步执行 | 回调、日志、轮询通道已验 | 标准库启动本地监听或轮询；有 timeout 和仅属于目标实例的判别字段 | 回调包含目标环境关联字段和命令结果；不可外联时 exit 2 或 4 |
| 竞态或窗口 | 窗口条件、失败原因、恢复方式已验 | 有重试上限和阶段定位，先无害对照并退出标准库子进程 | 命中窗口且后端执行；修改环境时序、无限重试不算 |
| native/ROP 类 | 目标 build 指纹、偏移来源、原语和 sink 已机器验证 | 固定目标版本整形字段、发送步骤与回读；不移植外部链 | 服务端命令执行或执行痕迹；崩溃、反连、mock 输出不算 |

“脚本自行处理”不等于可以新增漏洞步骤或修改配置；不足则回 `chain_analyst` 或对应专家。

### 3. 输出控制

每个 `poc.py` 必须包含：

```text
normalize_target()
build_command_payload()
execute_verified_chain()
read_execution_result()
cleanup()
```

函数名应适配目标语言，但功能必须逐项追溯至上游链：

1. `build_command_payload()` 只从 argv command 生成目标专属输入，不带跨目标默认利用代码；
2. `execute_verified_chain()` 按上游 hop 逐层执行，不新增人工提示；
3. `read_execution_result()` 只登记服务端结果或目标日志，不把 I/O 报错当执行成功；
4. `cleanup()` 移除脚本引入的状态，不清除产品原有数据。

### 4. 不合格形态

- 只抓接口、上传文件、读 password 或伪造身份，未见 command 执行；
- 依赖调用方本次提供 cookie、token 或先手工登录；
- 在无 command 时用固定 payload 代替执行；
- 把网络失败、未授权失败和漏洞未触发混在一个退出码语义。
