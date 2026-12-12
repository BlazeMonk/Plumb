---
title: "部署失败分支与最小交付记录"
doc_class: "fact"
owner: "deployment_engineer"
must_read: false
source: {kind: "incident", ref: "generalized deployment failure branches", at: "2026-11-05"}
evidence_required: ["ev:", "key_action:", "verify:"]
validity: {as_of: "2026-11-05", review_by: "2027-05-01"}
---

## 正文

## 失败分支

1. **载体或架构不匹配**：优先切换另一类已授权隔离载体一次；仍不可用才登记 blocked。
2. **工具/依赖缺失**：在授权实验内补齐 Docker/QEMU、包管理器、基础镜像或目标实例内依赖；复测入口路径。
3. **初始化、建库或迁移失败**：读取相关 fatal 或迁移日志，执行产品要求的初始化/迁移，不通过则继续修复唯一栈。
4. **启动成功但入口不可用**：采集真实请求和首个 fatal；区分服务未启动、初始化未完成、内部后端不健康、反代 upstream 失配、host 过滤与端口映射。修复后复测入口。
5. **端口占用**：不需要全局盘点；只确认当前目标公开入口。发现非目标占用时改选本实例宿主空闲端口，不动无关服务。
6. **身份验收失败**：优先确认产品的访问契约、凭据来源、协议认证方式和实际错误响应；排查空账号/空 key/token 失效、初始化未完成、需要管理员解锁等常见分支。修复后完成一次真实身份验证；错误密码或错误 token 对照只在证据可疑时执行。
7. **License 阻断**：进入 [license_gate_recovery](../methodology/license_gate_recovery.md)，依次尝试官方输入、本地状态恢复、hook 或制品副本补丁；外部专有材料本身不是放弃理由。被阻断核心能力再次通过才可 ready。
8. **服务安装态未进入可用业务态**：继续产品初始化/首启/建号或协议初始化，不能静态容器状态或安装器 exit 0 判成功。

## 交付记录

失败时保留一条最小有效记录，不要扩展成完整审计报告：

- `fail_stage`
- `command_or_probe`
- `first_fatal_or_evidence`
- `repair`
- `rerun`
- `remaining_condition`

复用健康旧栈、小修复、license 解锁或映射改端口有变更时，在本会话过程 observation 中保留实例/制品引用、可恢复方式和复验结果；这些信息不进入任何部署交付文件。失败时 `deployment_result.json` 仍只保留固定 8 个结论字段，并把真实端态写成 false/partial/blocked 语义。
