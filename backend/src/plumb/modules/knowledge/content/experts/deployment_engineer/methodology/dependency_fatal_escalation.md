---
title: "内部依赖原始致命错误取证"
doc_class: "methodology"
owner: "deployment_engineer"
must_read: false
source: {kind: "manual", ref: "dependency readiness recovery; split for head/body size gate", at: "2026-11-01"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S3"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
  prerequisites:
    - "wrapper 只能给出依赖未就绪或退出码"
    - "launcher/service/config/依赖日志可读取"
  stop_conditions:
    - "无法取得原始 fatal -> 证据不足 partial/block"
  neighbor_boundary: "deployment_engineer=统一内部依赖根因；extractor/env_doctor 不承载部署期依赖修复"
evidence_required:
  - "first_fatal_signal"
  - "effective_identity"
  - "dependency_readiness_probe"
---


## 正文

## 2.1 取证升级

wrapper 只返回“依赖未就绪”或退出码时，还不足以形成根因。必须升级到依赖自身的原始 fatal：

1. 读取 launcher 在重启日志中引用的依赖日志，以及数据目录中的服务日志。
2. 记录依赖二进制、配置、数据路径、实际运行 UID/GID 和目录属主；不得用宿主 root 语义推断。
3. 使用产品自带的 status、ready 或控制命令只读确认依赖当前状态。
4. 对数据库读取 server 端日志；若控制命令只给退出码，在同一隔离实例内用产品要求的服务身份和配置执行一次官方诊断命令，捕获首个 fatal 原文。`server ready` 与 `database exists/authorized/usable` 必须分层验证；端口探针通过而连接报目标库不存在时，根因是产品初始化或建库未完成，不是依赖进程未启动。
5. 发 stale PID/lock/socket 时，先证明无同版本进程占用，再按 `dependency_readiness_recovery.md` 的 stale socket lock 规则归档并做单点清理。
6. 依赖自身 ready 探针通过后，才允许重启目标服务或触发产品健康检查。
7. 目标服务进入首次迁移/引导时，记录起始时间、关键阶段日志和父级监督器重启时间线。若父级在初始化完成前重启目标，先按产品官方模式让初始化完整执行，再验证服务；不得把端口尚未开放直接判为依赖未 ready。
8. 目标 API、管理面或功能探针持续 `5xx` 且可见 supervisor 周期性重启时，分别采集每个子组件的原始 fatal；不得只记录目标 HTTP 状态码。`lock file ... already exists`、stale PID、Unix socket connection refused 属于更深层 fatal，应优先升级取证。

wrapper 重试次数、产品等待超时、父容器状态或端口缺失只是后果；没有原始 fatal 时结论是证据不足，不是 blocked。

