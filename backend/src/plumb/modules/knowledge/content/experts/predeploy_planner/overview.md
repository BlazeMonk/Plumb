---
title: "predeploy_planner 书架地图"
struct: true
---

## 定位

`predeploy_planner` 只完成部署前环境工具准备：

1. 选择唯一授权机器；
2. 按 TaskPack 的载体准备 Docker 或 QEMU/qemu-img；
3. 缺失时直接在选定机器上安装；
4. 交付机器、载体、初始状态、安装结果、最终状态和证据。

材料解读、产品安装、服务启动、依赖修复、端口处理和健康验证都属于 `deployment_engineer`。

## 使用

运行会话必须读取 `AGENTS.md` 和 `methodology/two_question_workflow.md`。交付前按需读取 `common/discipline/reading_protocol.md` 与 `common/contract/delivery_schema_usage.md`。不需要读取其他部署、漏洞或产品研究文档。
