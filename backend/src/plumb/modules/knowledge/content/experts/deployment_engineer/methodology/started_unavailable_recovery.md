---
title: "已启动但不可用目标恢复"
doc_class: "methodology"
owner: "deployment_engineer"
must_read: false
source: {kind: "incident", ref: "started but unavailable", at: "2026-11-05"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:deployment_engineer"}
  prerequisites:
    - "隔离载体可观测，产品入口或核心能力不可用"
  evidence_required: ["observed_state", "first_failure", "repair", "rerun_result"]
validity: {as_of: "2026-11-05", review_by: "2027-05-01"}
---

## 判定

`started_unavailable` 指容器/VM、launcher、反代或安装器已运行，但产品入口或能力不可用。目标能作为服务使用才进入部署收口。

## 快速归因

从最接近真实使用面的一处开始，不要求全栈扫描：

1. 请求授权入口，记录状态码/错误页/协议错误。
2. 读取当前失败点对应的产品或反代日志。
3. 若入口可达但应用出现 401/重定向/认证失败/首启流程，转访问契约、身份验证与初始化。
4. 若反代返回 `502/503/504` 或 upstream 错误，直接检查对应后端启动日志。
5. 若宿主不可达而载体内可达，再检查本实例端口映射或 Host/Base URL。

## 常见修复

| 现象 | 最小处置 |
|---|---|
| 初始化未完成 | 执行产品官方初始化、首启或向导流程 |
| 账号不存在/口令失效 | 使用产品建号或重置流程，复测登录 |
| upstream 失败 | 修复对应进程或等待初始化完成后重启 |
| host/base URL 失配 | 修正本实例配置或宿主映射 |
| license 阻断 | 按 `license_gate_recovery` 本地解锁并复测被阻断能力 |
| stale lock/半迁移 | 官方工具恢复目标状态 |
| PID 1/supervisor 不管理目标 | 使用官方 launcher，不用 detached shell 保活 |

## 修复循环

有一个失败信号后只做一个最小修复，再复测实际能力。除工具/目标实例外，不修改宿主全局服务、防火墙或 sysctl。修复成功与否以当前失败的实际入口/访问契约能力为准；未失败的额外功能不做默认巡检。
