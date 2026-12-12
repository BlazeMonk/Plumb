---
title: "真实入口与探针对齐"
doc_class: "methodology"
owner: "deployment_engineer"
must_read: false
source: {kind: "incident", ref: "container probe limitations", at: "2026-11-05"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:deployment_engineer"}
  prerequisites:
    - "隔离载体可执行或可观测"
evidence_required: ["actual_entry", "product_response", "probe_limitation"]
validity: {as_of: "2026-11-05", review_by: "2027-05-01"}
---

## 原则

入口验收只看目标真实语义，不关心验证工具的限制。一次成功的产品 API、登录页面、console 请求或 WebSocket 建连即可证明一个链路可用。反代占位页、Docker proxy 端口、无关容器或宿主 SSH 不能替代产品语义。

固定探针如果无法通过 bridge/NAT/namespace 直返回收证据，记录 `probe_path_unsupported` 后可用实际请求补齐链路。固定探针回执不能阻止实际入口验收继续推进。

## 实用校准

1. 请求实际授权地址，记录状态码、响应体关键字或二进制协议返回。
2. 需要身份时完成一次真实身份验证即可；无账号概念或匿名协议服务用一条协议级真实操作证明可用。错误密码或错误 token 对照只在证据可疑时执行。
3. 登录/握手后的额外功能接口巡检只用于排障，不作为默认准出。
4. 如果入口不可用，再进入 `isolated_networking_and_port_publishing` 或 `started_unavailable_recovery`，逐项检查真正阻断点。
5. 无需默认补交 public/internal/upstream 进程端口表或完整多轮稳定窗口。

## 记录

写明入口地址、请求方式、产品响应、身份验证或协议操作证据和证据引用即可。
