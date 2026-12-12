---
title: "运行时版本与制品兼容对齐"
doc_class: "methodology"
owner: "deployment_engineer"
must_read: false
source: {kind: "incident", ref: "legacy runtime deployment incidents", at: "2026-11-05"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:deployment_engineer"}
    - {kind: "stage", match: "eq:S3"}
    - {kind: "stage", match: "eq:S4"}
  prerequisites:
    - "目标制品形态或官方运行时要求可从材料、launcher、安装器、元数据或官方文档中获得"
  stop_conditions:
    - "制品声明的主流运行时不可获得，且兼容容器/QEMU 载体也无官方或可替代基础镜像 -> blocked/partial"
  neighbor_boundary: "deployment_engineer=运行时选择、依赖隔离与启动验证；不改换其他专家"
evidence_required:
  - "runtime_signal"
  - "required_runtime"
  - "selected_runtime_image"
  - "failure_trigger"
  - "rebuild_receipt"
validity: {as_of: "2026-11-05", review_by: "2027-05-01"}
---

## 正文

## 1. 判定

先从制品内 launcher、安装器、包元数据、官方文档或源码发行信息取得实际要求的语言、版本、OS、arch 和服务身份。日志触发也是证据：语法变更、被移除特性、ABI/extension 错误、entrypoint 找不到、glibc/JRE/Python 版本错误，都必须先对账目标制品时代与官方运行时。

不得用默认最新镜像或最易安装的镜像替代官方声明版本。候选镜像必须满足制品要求；数据库、缓存、Web server 等外部组件优先使用独立 sidecar/服务镜像。

## 2. 选择

- 完整产品镜像：直接使用制品或官方镜像，记录 tag 与 image ID。
- 只带源码/包的制品：选择兼容的基础镜像运行，外部依赖用独立容器服务。
- 存在多个历史运行时：优先制品当时的官方 Major.Minor 线；禁止单凭 `apt` 可得性改选新 Major。
- 既有产品名镜像只有在其创建来源、tag/ID、当前制品哈希和使用记录可对账时才可复用；来源不明的 cached image 不作为官方 runtime 证据，应从原始制品和官方基础镜像重建。

## 3. 失败处理

当兼容镜像的软件源过期、依赖安装失败时：

1. 换用当时官方支持的其他镜像来源/tag，或使用官方静态 runtime/制品内嵌 runtime。
2. 外部数据库/中间件使用独立 sidecar；启动前读取 `resource_hygiene` 的内存预算，不得用大内存预检反复触发宿主 OOM。
3. 修正基础环境、extension 初始化、配置、权限和数据目录；这些属于部署配置修复。
4. 若仍失败，重建一个干净的隔离实例并复验；不要在污染态上继续叠加修改。
5. 两次证据化矩阵候选后仍不可用，输出 blocked，并说明缺少的具体运行时映像或组件。

## 4. 红线

启动失败不能通过修补产品源码的语言兼容性、函数签名、语法或业务逻辑来实现“可启动”。实例中产品代码必须保持制品原语义；只允许修改配置文件、首启配置、权限、命令行环境和数据。license 例外按 `license_gate_recovery` 处理。

## 5. 记录

`selected_runtime_image` 必须写明镜像 tag/ID、来源与判断依据；`failure_trigger` 写第一条产品原始 fatal/error；重建时保留原始制品收据。首次回满足运行要求的安装页/CLI/协议回包即可继续验收，不预先扩散功能巡检。
